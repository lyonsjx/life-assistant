from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import text
from sqlmodel import Session, select

from ..models import BackupRun, CalendarIntegration, FinanceImportRun, ReminderSettings, RestoreRun, ReviewItem, SystemHealthDetail
from .backups import backup_folder_for, get_backup_settings
from .file_manifest import safe_storage_folders
from .review_queue import create_review_item


def comparable_datetime(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def create_health_review_once(session: Session, *, object_type: str, title: str, description: str, severity: str = "warning") -> None:
    existing = session.exec(
        select(ReviewItem).where(
            ReviewItem.source_module == "core",
            ReviewItem.source_object_type == object_type,
            ReviewItem.status == "open",
        )
    ).first()
    if existing is None:
        create_review_item(
            session,
            source_module="core",
            source_object_type=object_type,
            source_object_id=0,
            title=title,
            description=description,
            severity=severity,
            action_url="/system",
        )


def get_core_health(session: Session) -> SystemHealthDetail:
    warnings: list[str] = []
    database_reachable = True
    try:
        session.exec(text("SELECT 1")).all()
    except Exception:
        database_reachable = False
        warnings.append("Database is not reachable")

    settings = get_backup_settings(session)
    backup_folder = backup_folder_for(session=session)
    last_successful = session.exec(select(BackupRun).where(BackupRun.status == "completed").order_by(BackupRun.finished_at.desc())).first()
    failed_backups = list(session.exec(select(BackupRun).where(BackupRun.status == "failed")).all())
    latest_restore = session.exec(select(RestoreRun).order_by(RestoreRun.started_at.desc())).first()
    latest_calendar = session.exec(select(CalendarIntegration).where(CalendarIntegration.provider == "google")).first()
    failed_imports = len(list(session.exec(select(FinanceImportRun).where(FinanceImportRun.status == "failed")).all()))
    critical_reviews = len(list(session.exec(select(ReviewItem).where(ReviewItem.status == "open", ReviewItem.severity.in_(["important", "critical"]))).all()))
    reminder_settings = session.exec(select(ReminderSettings)).first()
    storage_folders = []
    missing_storage_folders: list[str] = []
    for folder in safe_storage_folders():
        exists = folder.exists()
        storage_folders.append({"path": str(folder), "exists": exists, "is_dir": folder.is_dir() if exists else False})
        if not exists:
            missing_storage_folders.append(str(folder))
            warnings.append(f"Storage folder missing: {folder}")
    if missing_storage_folders:
        create_health_review_once(
            session,
            object_type="storage_health",
            title="Storage folder missing",
            description="Missing local storage folders: " + ", ".join(missing_storage_folders[:5]),
        )
    if last_successful is None:
        warnings.append("No successful backup has been recorded")
        create_health_review_once(
            session,
            object_type="backup_health",
            title="No successful backup recorded",
            description="Run a full or database backup from the System page.",
            severity="important",
        )
    elif last_successful.finished_at and comparable_datetime(last_successful.finished_at) < datetime.now(timezone.utc) - timedelta(days=7):
        warnings.append("No successful backup in more than 7 days")
        create_health_review_once(
            session,
            object_type="backup_health",
            title="No recent successful backup",
            description="The last successful backup is more than 7 days old.",
            severity="warning",
        )
    disk = shutil.disk_usage(str(backup_folder)) if backup_folder.exists() else None
    return SystemHealthDetail(
        database_reachable=database_reachable,
        backup_folder_exists=backup_folder.exists(),
        backup_folder=str(backup_folder),
        last_successful_backup=last_successful,
        failed_backup_count=len(failed_backups),
        restore_status=latest_restore.status if latest_restore else None,
        migration_status="configured" if Path("alembic.ini").exists() else "lightweight_migrations",
        finance_watcher_status={"available": True},
        reminder_scheduler_status={"in_app_enabled": reminder_settings.in_app_enabled if reminder_settings else True},
        google_calendar_status={"status": latest_calendar.status if latest_calendar else "disconnected"},
        open_critical_review_items=critical_reviews,
        failed_imports=failed_imports,
        storage_folders=storage_folders,
        disk_free_bytes=disk.free if disk else None,
        warnings=warnings,
    )
