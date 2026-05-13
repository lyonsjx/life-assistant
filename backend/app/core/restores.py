from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

from sqlmodel import Session, select

from ..models import BackupRestoreRequest, BackupValidationRequest, BackupValidationSummary, RestoreRun, utc_now
from .audit_log import record_audit_log
from .backups import create_full_backup, database_path_for_session, validate_backup_archive
from .file_manifest import APP_STORAGE_ROOT
from .review_queue import create_review_item
from .system_log import record_system_log


def validate_restore_archive(session: Session, request: BackupValidationRequest) -> RestoreRun:
    path = Path(request.file_path).expanduser()
    summary = validate_backup_archive(path)
    run = RestoreRun(
        backup_file_path=str(path),
        status="validating",
        restore_type=summary.backup_type or "full",
        validation_summary_json=summary.model_dump_json(),
        started_at=utc_now(),
        finished_at=utc_now(),
        created_at=utc_now(),
    )
    if summary.valid:
        run.status = "completed"
    else:
        run.status = "failed"
        run.error_message = "; ".join(summary.errors)
        create_review_item(session, source_module="core", source_object_type="restore_validation", source_object_id=0, title="Invalid backup validation attempt", description=run.error_message, severity="warning", action_url="/system")
    session.add(run)
    session.commit()
    session.refresh(run)
    return run


def restore_from_backup(session: Session, request: BackupRestoreRequest) -> RestoreRun:
    path = Path(request.file_path).expanduser()
    summary = validate_backup_archive(path)
    run = RestoreRun(
        backup_file_path=str(path),
        status="pending",
        restore_type=request.restore_type,
        validation_summary_json=summary.model_dump_json(),
        started_at=utc_now(),
        created_at=utc_now(),
    )
    session.add(run)
    session.commit()
    session.refresh(run)
    try:
        if not summary.valid:
            raise ValueError("; ".join(summary.errors))
        if request.dry_run or not request.confirm:
            run.status = "cancelled" if not request.dry_run else "completed"
            run.error_message = None if request.dry_run else "Restore requires explicit confirmation."
            run.finished_at = utc_now()
            session.add(run)
            session.commit()
            session.refresh(run)
            return run

        record_audit_log(session, actor="user", module="core", action="restore_started", object_type="restore_run", object_id=run.id, after=run.model_dump())
        pre_restore = create_full_backup(session)
        run.pre_restore_backup_path = pre_restore.file_path
        run.status = "restoring"
        session.add(run)
        session.commit()

        db_path = database_path_for_session(session)
        if request.restore_type in {"database", "full"} and db_path is not None:
            with zipfile.ZipFile(path) as archive:
                db_members = [name for name in archive.namelist() if name.startswith("database/") and not name.endswith("/")]
                sqlite_member = next((name for name in db_members if name.endswith((".db", ".sqlite", ".sqlite3"))), None)
                if sqlite_member is None:
                    raise ValueError("Backup does not contain a SQLite database file")
                extracted = Path(archive.extract(sqlite_member, path.parent / ".restore-temp"))
                shutil.copy2(extracted, db_path)
                shutil.rmtree(path.parent / ".restore-temp", ignore_errors=True)
        if request.restore_type in {"files", "full"}:
            with zipfile.ZipFile(path) as archive:
                for member in archive.namelist():
                    if not member.startswith("files/") or member.endswith("/"):
                        continue
                    # Restore local data files back under ~/Documents/LifeAssistant.
                    relative = Path(member).relative_to("files")
                    destination = APP_STORAGE_ROOT / relative
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(member) as source, destination.open("wb") as target:
                        shutil.copyfileobj(source, target)

        run.status = "completed"
        run.finished_at = utc_now()
        run.updated_at = utc_now()
        session.add(run)
        session.commit()
        session.refresh(run)
        record_audit_log(session, actor="user", module="core", action="restore_completed", object_type="restore_run", object_id=run.id, after=run.model_dump())
        record_system_log(session, level="warning", module="core", message="Restore completed; app restart may be required", details={"restore_run_id": run.id})
        return run
    except Exception as exc:
        run.status = "failed"
        run.error_message = str(exc)
        run.finished_at = utc_now()
        run.updated_at = utc_now()
        session.add(run)
        session.commit()
        session.refresh(run)
        record_system_log(session, level="error", module="core", message="Restore failed", details={"restore_run_id": run.id, "error": str(exc)})
        create_review_item(session, source_module="core", source_object_type="restore_run", source_object_id=run.id, title="Restore failed", description=str(exc), severity="important", action_url="/system")
        return run


def list_restores(session: Session) -> list[RestoreRun]:
    return list(session.exec(select(RestoreRun).order_by(RestoreRun.started_at.desc())).all())
