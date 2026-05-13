from __future__ import annotations

import json
import shutil
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlmodel import SQLModel, Session, select

from ..config import backup_dir, is_production
from ..models import (
    BackupCleanupRequest,
    BackupCleanupResult,
    BackupRun,
    BackupRunRequest,
    BackupSettings,
    BackupValidationSummary,
    utc_now,
)
from .audit_log import record_audit_log
from .file_manifest import APP_STORAGE_ROOT, copy_tree_safely, ensure_backup_folder, safe_storage_folders, sha256_file, write_manifest
from .review_queue import create_review_item
from .system_log import record_system_log


APP_VERSION = "0.1.0"


def comparable_datetime(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def backup_folder_for(request: BackupRunRequest | None = None, session: Session | None = None) -> Path:
    folder = request.backup_folder if request and request.backup_folder else None
    if folder is None and session is not None:
        settings = get_backup_settings(session)
        folder = settings.backup_folder
    return ensure_backup_folder(folder)


def get_backup_settings(session: Session) -> BackupSettings:
    settings = session.exec(select(BackupSettings).order_by(BackupSettings.id)).first()
    if settings is None:
        settings = BackupSettings(backup_folder=str(backup_dir()))
        session.add(settings)
        session.commit()
        session.refresh(settings)
    elif is_production() and (settings.backup_folder.startswith("~/") or settings.backup_folder.startswith("/Users/")):
        settings.backup_folder = str(backup_dir())
        settings.updated_at = utc_now()
        session.add(settings)
        session.commit()
        session.refresh(settings)
    return settings


def database_path_for_session(session: Session) -> Path | None:
    bind = session.get_bind()
    database = getattr(bind.url, "database", None)
    if not database or database == ":memory:":
        return None
    path = Path(database)
    if not path.is_absolute():
        path = Path.cwd() / path
    return path if path.exists() else None


def table_counts(session: Session) -> dict[str, int | str]:
    counts: dict[str, int | str] = {}
    for table in sorted(SQLModel.metadata.tables.values(), key=lambda item: item.name):
        try:
            result = session.exec(select(table)).all()
            counts[table.name] = len(result)
        except Exception as exc:  # pragma: no cover - defensive for SQLAlchemy table edge cases.
            counts[table.name] = f"unavailable: {exc}"
    return counts


def backup_filename(backup_type: str) -> str:
    prefix = {
        "database": "life-assistant-db",
        "files": "life-assistant-files",
        "full": "life-assistant-full",
        "export_json": "life-assistant-export",
        "pre_migration": "life-assistant-pre-migration",
    }.get(backup_type, f"life-assistant-{backup_type}")
    return f"{prefix}-{utc_now().strftime('%Y-%m-%d-%H%M%S')}.zip"


def add_directory_to_zip(zip_file: zipfile.ZipFile, directory: Path, arc_prefix: str) -> list[str]:
    included: list[str] = []
    if not directory.exists():
        return included
    for file_path in directory.rglob("*"):
        if file_path.is_file():
            arcname = str(Path(arc_prefix) / file_path.relative_to(directory))
            zip_file.write(file_path, arcname)
            included.append(arcname)
    return included


def copy_database_or_metadata(session: Session, destination: Path) -> tuple[str | None, bool]:
    destination.mkdir(parents=True, exist_ok=True)
    db_path = database_path_for_session(session)
    if db_path is not None:
        target = destination / db_path.name
        shutil.copy2(db_path, target)
        return target.name, True
    target = destination / "database-metadata.json"
    target.write_text(
        json.dumps(
            {
                "note": "SQLite database file was not available. This is a metadata-only fallback.",
                "table_counts": table_counts(session),
                "created_at": utc_now().isoformat(),
            },
            indent=2,
            sort_keys=True,
        )
    )
    return target.name, False


def create_backup_archive(
    session: Session,
    *,
    backup_type: str,
    backup_folder: Path,
    include_database: bool,
    include_files: bool,
    include_settings: bool,
    include_logs: bool,
    include_failed_import_files: bool,
    include_housework_photos: bool,
) -> tuple[Path, dict[str, Any]]:
    backup_folder.mkdir(parents=True, exist_ok=True)
    target = backup_folder / backup_filename(backup_type)
    with tempfile.TemporaryDirectory(prefix="life-assistant-backup-") as temp_name:
        staging = Path(temp_name)
        included_paths: list[str] = []
        database_filename = None
        database_file_included = False

        if include_database:
            database_filename, database_file_included = copy_database_or_metadata(session, staging / "database")
            included_paths.extend([f"database/{item.name}" for item in (staging / "database").iterdir()])

        if include_files:
            files_root = staging / "files"
            for folder in safe_storage_folders(include_housework_photos=include_housework_photos, include_failed_import_files=include_failed_import_files):
                try:
                    relative_folder = folder.relative_to(APP_STORAGE_ROOT)
                except ValueError:
                    relative_folder = Path(folder.name)
                copied = copy_tree_safely(folder, files_root / relative_folder)
                included_paths.extend([str(Path("files") / relative_folder / item) for item in copied])

        if include_settings:
            settings_root = staging / "settings"
            settings_root.mkdir(parents=True, exist_ok=True)
            (settings_root / "backup-settings.json").write_text(json.dumps(get_backup_settings(session).model_dump(), indent=2, default=str, sort_keys=True))
            included_paths.append("settings/backup-settings.json")

        if include_logs:
            logs_root = staging / "diagnostics"
            logs_root.mkdir(parents=True, exist_ok=True)
            (logs_root / "table-counts.json").write_text(json.dumps(table_counts(session), indent=2, sort_keys=True))
            included_paths.append("diagnostics/table-counts.json")

        manifest = {
            "backup_type": backup_type,
            "app_version": APP_VERSION,
            "created_at": utc_now().isoformat(),
            "included_database": include_database,
            "included_database_file": database_file_included,
            "included_files": include_files,
            "included_settings": include_settings,
            "database_filename": database_filename,
            "included_paths": sorted(included_paths),
            "file_count": len(included_paths),
            "excludes": [".env", "OAuth client secrets", "raw encryption keys", "node_modules", "Python virtual environments"],
        }
        write_manifest(staging / "manifest.json", manifest)

        with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for file_path in staging.rglob("*"):
                if file_path.is_file():
                    archive.write(file_path, str(file_path.relative_to(staging)))

    checksum = sha256_file(target)
    manifest["archive_sha256"] = checksum
    return target, manifest


def _run_backup(
    session: Session,
    request: BackupRunRequest | None,
    *,
    backup_type: str,
    include_database: bool,
    include_files: bool,
    include_settings: bool = True,
) -> BackupRun:
    settings = get_backup_settings(session)
    run = BackupRun(
        status="running",
        backup_type=backup_type,
        included_database=include_database,
        included_files=include_files,
        included_settings=include_settings,
        started_at=utc_now(),
        created_at=utc_now(),
    )
    session.add(run)
    session.commit()
    session.refresh(run)

    try:
        target, manifest = create_backup_archive(
            session,
            backup_type=backup_type,
            backup_folder=backup_folder_for(request, session),
            include_database=include_database,
            include_files=include_files,
            include_settings=include_settings,
            include_logs=request.include_logs if request and request.include_logs is not None else settings.include_logs_in_full_backup,
            include_failed_import_files=request.include_failed_import_files if request and request.include_failed_import_files is not None else settings.include_failed_import_files,
            include_housework_photos=request.include_housework_photos if request and request.include_housework_photos is not None else settings.include_housework_photos,
        )
        run.status = "completed"
        run.file_path = str(target)
        run.file_size_bytes = target.stat().st_size
        run.checksum_sha256 = manifest["archive_sha256"]
        run.finished_at = utc_now()
        run.updated_at = utc_now()
        session.add(run)
        session.commit()
        session.refresh(run)
        record_audit_log(session, actor="user", module="core", action="run_backup", object_type="backup_run", object_id=run.id, after=run.model_dump())
        record_system_log(session, level="info", module="core", message="Backup completed", details={"backup_run_id": run.id, "backup_type": backup_type, "file_path": run.file_path})
        return run
    except Exception as exc:
        run.status = "failed"
        run.error_message = str(exc)
        run.finished_at = utc_now()
        run.updated_at = utc_now()
        session.add(run)
        session.commit()
        session.refresh(run)
        record_system_log(session, level="error", module="core", message="Backup failed", details={"error": str(exc), "backup_type": backup_type})
        create_review_item(session, source_module="core", source_object_type="backup_run", source_object_id=run.id, title="Backup failed", description=str(exc), severity="important", action_url="/system")
        return run


def create_database_backup(session: Session, request: BackupRunRequest | None = None) -> BackupRun:
    return _run_backup(session, request or BackupRunRequest(backup_type="database"), backup_type="database", include_database=True, include_files=False)


def create_files_backup(session: Session, request: BackupRunRequest | None = None) -> BackupRun:
    return _run_backup(session, request or BackupRunRequest(backup_type="files"), backup_type="files", include_database=False, include_files=True)


def create_full_backup(session: Session, request: BackupRunRequest | None = None) -> BackupRun:
    return _run_backup(session, request or BackupRunRequest(backup_type="full"), backup_type="full", include_database=True, include_files=True)


def create_pre_migration_backup(session: Session, request: BackupRunRequest | None = None) -> BackupRun:
    return _run_backup(session, request or BackupRunRequest(backup_type="pre_migration"), backup_type="pre_migration", include_database=True, include_files=True)


def run_backup(session: Session, request: BackupRunRequest | None = None) -> BackupRun:
    backup_type = request.backup_type if request else "database"
    if backup_type == "files":
        return create_files_backup(session, request)
    if backup_type == "full":
        return create_full_backup(session, request)
    if backup_type == "pre_migration":
        return create_pre_migration_backup(session, request)
    return create_database_backup(session, request)


def validate_backup_archive(path: Path) -> BackupValidationSummary:
    errors: list[str] = []
    warnings: list[str] = []
    manifest: dict[str, Any] = {}
    included_files: list[str] = []
    if not path.exists():
        return BackupValidationSummary(valid=False, file_path=str(path), errors=["Backup file does not exist"])
    if path.suffix.lower() != ".zip":
        return BackupValidationSummary(valid=False, file_path=str(path), errors=["Backup file must be a zip archive"])
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            included_files = names
            if "manifest.json" not in names:
                errors.append("manifest.json is missing")
            else:
                manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
            if manifest.get("included_database") and not any(name.startswith("database/") for name in names):
                errors.append("Manifest says database is included, but database folder is missing")
            if manifest.get("included_files") and not any(name.startswith("files/") for name in names):
                warnings.append("Manifest says files are included, but no local files were present")
    except zipfile.BadZipFile:
        errors.append("Backup is not a valid zip archive")
    except Exception as exc:
        errors.append(str(exc))
    return BackupValidationSummary(valid=not errors, file_path=str(path), backup_type=manifest.get("backup_type"), manifest=manifest, errors=errors, warnings=warnings, included_files=included_files)


def list_backups(session: Session) -> list[BackupRun]:
    return list(session.exec(select(BackupRun).order_by(BackupRun.started_at.desc())).all())


def delete_backup(session: Session, backup: BackupRun) -> None:
    path = Path(backup.file_path).expanduser() if backup.file_path else None
    if path and path.exists() and path.is_file():
        path.unlink()
    record_audit_log(session, actor="user", module="core", action="delete_backup", object_type="backup_run", object_id=backup.id, before=backup.model_dump())
    session.delete(backup)
    session.commit()


def cleanup_old_backups(session: Session, request: BackupCleanupRequest | None = None) -> BackupCleanupResult:
    settings = get_backup_settings(session)
    retention_days = request.retention_days if request and request.retention_days is not None else settings.backup_retention_days
    max_count = request.max_backup_count if request and request.max_backup_count is not None else settings.max_backup_count
    cutoff = utc_now() - timedelta(days=retention_days)
    runs = list_backups(session)
    keep_ids = {run.id for run in runs[:max_count]}
    result = BackupCleanupResult()
    for run in runs:
        if run.id in keep_ids and comparable_datetime(run.started_at) >= cutoff:
            continue
        if not run.file_path:
            continue
        path = Path(run.file_path).expanduser()
        if path.exists() and path.is_file() and path.suffix.lower() == ".zip" and path.name.startswith("life-assistant-"):
            path.unlink()
            result.deleted_count += 1
            result.deleted_files.append(str(path))
        else:
            result.skipped_files.append(str(path))
    record_system_log(session, level="info", module="core", message="Backup cleanup completed", details=result.model_dump())
    return result
