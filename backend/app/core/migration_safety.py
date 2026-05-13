from __future__ import annotations

from pathlib import Path

from sqlmodel import Session, select

from ..models import MigrationRun, utc_now
from .audit_log import record_audit_log
from .backups import create_pre_migration_backup
from .review_queue import create_review_item
from .system_log import record_system_log


def migration_status() -> dict:
    return {
        "alembic_configured": Path("alembic.ini").exists() and Path("alembic").exists(),
        "current_revision": None,
        "message": "Use the migration safety endpoint before applying schema migrations.",
    }


def create_migration_backup_run(session: Session, revision_from: str | None = None, revision_to: str | None = None) -> MigrationRun:
    run = MigrationRun(revision_from=revision_from, revision_to=revision_to, status="running", started_at=utc_now(), created_at=utc_now())
    session.add(run)
    session.commit()
    session.refresh(run)
    try:
        backup = create_pre_migration_backup(session)
        if backup.status != "completed":
            raise RuntimeError(backup.error_message or "Pre-migration backup failed")
        run.status = "completed"
        run.pre_migration_backup_path = backup.file_path
        run.finished_at = utc_now()
        run.updated_at = utc_now()
        session.add(run)
        session.commit()
        session.refresh(run)
        record_audit_log(session, actor="user", module="core", action="create_pre_migration_backup", object_type="migration_run", object_id=run.id, after=run.model_dump())
        return run
    except Exception as exc:
        run.status = "failed"
        run.error_message = str(exc)
        run.finished_at = utc_now()
        run.updated_at = utc_now()
        session.add(run)
        session.commit()
        session.refresh(run)
        record_system_log(session, level="error", module="core", message="Migration backup failed", details={"error": str(exc)})
        create_review_item(session, source_module="core", source_object_type="migration_run", source_object_id=run.id, title="Migration backup failed", description=str(exc), severity="important", action_url="/system")
        return run


def list_migration_runs(session: Session) -> list[MigrationRun]:
    return list(session.exec(select(MigrationRun).order_by(MigrationRun.started_at.desc())).all())

