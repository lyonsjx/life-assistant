from __future__ import annotations

from collections.abc import Generator
from datetime import timedelta
import json
from pathlib import Path
import zipfile

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.core import backups as backups_module
from app.core import file_manifest
from app.core import restores as restores_module
from app.core.backups import (
    cleanup_old_backups,
    create_database_backup,
    create_files_backup,
    create_full_backup,
    sha256_file,
    validate_backup_archive,
)
from app.core.exports import create_json_export
from app.core.health_checks import get_core_health
from app.core.migration_safety import create_migration_backup_run
from app.core.restores import restore_from_backup, validate_restore_archive
from app.database import get_session
from app.main import app
from app.models import (
    BackupCleanupRequest,
    BackupRestoreRequest,
    BackupRun,
    BackupRunRequest,
    BackupSettings,
    BackupValidationRequest,
    CalendarIntegration,
    ReviewItem,
    RestoreRun,
    utc_now,
)


@pytest.fixture
def session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[Session, None, None]:
    root = tmp_path / "LifeAssistant"
    backup_folder = root / "backups"
    monkeypatch.setattr(file_manifest, "APP_STORAGE_ROOT", root)
    monkeypatch.setattr(file_manifest, "DEFAULT_BACKUP_FOLDER", backup_folder)
    monkeypatch.setattr(backups_module, "APP_STORAGE_ROOT", root)
    monkeypatch.setattr(restores_module, "APP_STORAGE_ROOT", root)

    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as db_session:
        db_session.add(BackupSettings(backup_folder=str(backup_folder)))
        db_session.commit()
        yield db_session


@pytest.fixture
def client(session: Session) -> Generator[TestClient, None, None]:
    def get_test_session() -> Generator[Session, None, None]:
        yield session

    app.dependency_overrides[get_session] = get_test_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def read_manifest(path: str) -> dict:
    with zipfile.ZipFile(path) as archive:
        return json.loads(archive.read("manifest.json").decode("utf-8"))


def test_creating_database_backup(session: Session, tmp_path: Path) -> None:
    backup = create_database_backup(session, BackupRunRequest(backup_folder=str(tmp_path)))

    assert backup.status == "completed"
    assert backup.included_database is True
    assert backup.file_path is not None
    assert Path(backup.file_path).exists()
    assert read_manifest(backup.file_path)["included_database"] is True


def test_creating_files_backup_with_sample_local_file(session: Session, tmp_path: Path) -> None:
    sample = file_manifest.APP_STORAGE_ROOT / "finance-imports" / "archive" / "2026" / "05" / "sample.csv"
    sample.parent.mkdir(parents=True, exist_ok=True)
    sample.write_text("Date,Description,Amount\n2026-05-01,Sample,-12.34\n")

    backup = create_files_backup(session, BackupRunRequest(backup_folder=str(tmp_path)))

    assert backup.status == "completed"
    with zipfile.ZipFile(backup.file_path or "") as archive:
        assert "files/finance-imports/archive/2026/05/sample.csv" in archive.namelist()


def test_creating_full_backup_with_manifest_and_checksum(session: Session, tmp_path: Path) -> None:
    backup = create_full_backup(session, BackupRunRequest(backup_folder=str(tmp_path)))

    assert backup.status == "completed"
    assert backup.file_path is not None
    assert backup.checksum_sha256 == sha256_file(Path(backup.file_path))
    assert len(backup.checksum_sha256 or "") == 64
    assert read_manifest(backup.file_path)["backup_type"] == "full"


def test_backup_validation_success_and_failure(session: Session, tmp_path: Path) -> None:
    backup = create_database_backup(session, BackupRunRequest(backup_folder=str(tmp_path)))
    valid = validate_backup_archive(Path(backup.file_path or ""))
    bad_file = tmp_path / "bad.zip"
    bad_file.write_text("not a zip")
    invalid = validate_backup_archive(bad_file)

    assert valid.valid is True
    assert invalid.valid is False


def test_json_export_excludes_secrets(session: Session) -> None:
    session.add(
        CalendarIntegration(
            provider="google",
            status="connected",
            access_token_encrypted="do-not-export",
            refresh_token_encrypted="do-not-export",
        )
    )
    session.commit()

    export = create_json_export(session)

    assert export.status == "completed"
    with zipfile.ZipFile(export.file_path or "") as archive:
        payload = json.loads(archive.read("life-assistant-export.json").decode("utf-8"))
    assert "calendarintegration" in payload
    assert "access_token_encrypted" not in payload["calendarintegration"][0]
    assert "refresh_token_encrypted" not in payload["calendarintegration"][0]


def test_restore_validation_creates_summary(session: Session, tmp_path: Path) -> None:
    backup = create_database_backup(session, BackupRunRequest(backup_folder=str(tmp_path)))
    run = validate_restore_archive(session, BackupValidationRequest(file_path=backup.file_path or ""))

    assert run.status == "completed"
    assert run.validation_summary_json is not None
    assert json.loads(run.validation_summary_json)["valid"] is True


def test_restore_creates_pre_restore_backup(session: Session, tmp_path: Path) -> None:
    backup = create_full_backup(session, BackupRunRequest(backup_folder=str(tmp_path)))
    run = restore_from_backup(
        session,
        BackupRestoreRequest(file_path=backup.file_path or "", dry_run=False, confirm=True, restore_type="full"),
    )

    assert run.status == "completed"
    assert run.pre_restore_backup_path is not None
    assert Path(run.pre_restore_backup_path).exists()


def test_failed_restore_records_restore_run_failure(session: Session, tmp_path: Path) -> None:
    bad_file = tmp_path / "bad.zip"
    bad_file.write_text("not a zip")

    run = restore_from_backup(session, BackupRestoreRequest(file_path=str(bad_file), dry_run=False, confirm=True))

    assert run.status == "failed"
    assert session.exec(select(RestoreRun).where(RestoreRun.status == "failed")).first() is not None


def test_backup_failure_creates_review_item(session: Session, tmp_path: Path) -> None:
    not_a_folder = tmp_path / "not-a-folder"
    not_a_folder.write_text("I block mkdir")

    backup = create_database_backup(session, BackupRunRequest(backup_folder=str(not_a_folder)))

    assert backup.status == "failed"
    assert session.exec(select(ReviewItem).where(ReviewItem.source_object_type == "backup_run")).first() is not None


def test_no_recent_backup_health_warning(session: Session) -> None:
    health = get_core_health(session)

    assert any("No successful backup" in warning for warning in health.warnings)


def test_cleanup_deletes_only_old_backup_files(session: Session, tmp_path: Path) -> None:
    old_zip = tmp_path / "life-assistant-db-old.zip"
    old_zip.write_text("backup")
    old_text = tmp_path / "notes.txt"
    old_text.write_text("not a backup")
    current_zip = tmp_path / "life-assistant-db-current.zip"
    current_zip.write_text("current")
    old_date = utc_now() - timedelta(days=30)
    current_date = utc_now()
    session.add(BackupRun(status="completed", backup_type="database", file_path=str(old_zip), started_at=old_date, finished_at=old_date))
    session.add(BackupRun(status="completed", backup_type="database", file_path=str(old_text), started_at=old_date, finished_at=old_date))
    session.add(BackupRun(status="completed", backup_type="database", file_path=str(current_zip), started_at=current_date, finished_at=current_date))
    session.commit()

    result = cleanup_old_backups(session, BackupCleanupRequest(retention_days=1, max_backup_count=1))

    assert str(old_zip) in result.deleted_files
    assert not old_zip.exists()
    assert old_text.exists()
    assert str(old_text) in result.skipped_files


def test_health_endpoint_returns_expected_fields(client: TestClient) -> None:
    response = client.get("/core/health")

    assert response.status_code == 200
    payload = response.json()
    assert "database_reachable" in payload
    assert "storage_folders" in payload


def test_migration_pre_backup_creates_backup_run(session: Session) -> None:
    run = create_migration_backup_run(session)

    assert run.status == "completed"
    assert run.pre_migration_backup_path is not None
    assert session.exec(select(BackupRun).where(BackupRun.backup_type == "pre_migration")).first() is not None
