from __future__ import annotations

from sqlalchemy import text
from sqlmodel import Session, select

from ..auth.sessions import auth_is_enabled
from ..config import (
    app_env,
    backend_public_url,
    cors_allowed_origins,
    data_dir,
    database_type,
    env,
    folder_is_writable,
    frontend_public_url,
    garmin_configured,
    google_calendar_configured,
    is_production,
    scheduler_enabled,
    storage_paths,
)
from ..models import BackupSettings, FinanceImportSettings, ProductionHealthSummary, ReviewItem
from .review_queue import create_review_item
from .system_log import record_system_log


def _review_once(session: Session, *, object_type: str, title: str, description: str, severity: str = "critical") -> None:
    existing = session.exec(
        select(ReviewItem).where(
            ReviewItem.source_module == "deployment",
            ReviewItem.source_object_type == object_type,
            ReviewItem.status == "open",
        )
    ).first()
    if existing is None:
        create_review_item(
            session,
            source_module="deployment",
            source_object_type=object_type,
            source_object_id=0,
            title=title,
            description=description,
            severity=severity,
            action_url="/system",
        )


def production_warnings(session: Session) -> list[str]:
    warnings: list[str] = []
    if not is_production():
        return warnings

    if not env("DATABASE_URL"):
        warnings.append("DATABASE_URL is missing; production should use Railway Postgres.")
        _review_once(
            session,
            object_type="database_url",
            title="Production DATABASE_URL is missing",
            description="Railway production should use the Postgres DATABASE_URL instead of SQLite fallback.",
        )

    origins = cors_allowed_origins()
    if "*" in origins:
        warnings.append("Wildcard CORS is not allowed in production.")
        _review_once(
            session,
            object_type="wildcard_cors",
            title="Wildcard CORS configured in production",
            description="Set CORS_ALLOWED_ORIGINS to your deployed frontend URL, not '*'.",
        )

    if not auth_is_enabled(session):
        warnings.append("Authentication is not enabled. Complete first password setup before using production.")
        _review_once(
            session,
            object_type="production_auth",
            title="Production authentication is not configured",
            description="Create the first admin password before using the deployed app.",
        )

    for secret_key in ["AUTH_TOKEN_SECRET", "ENCRYPTION_KEY", "CALENDAR_TOKEN_ENCRYPTION_KEY"]:
        if not env(secret_key):
            warnings.append(f"{secret_key} is missing.")
            _review_once(
                session,
                object_type=f"missing_{secret_key.lower()}",
                title=f"{secret_key} is missing",
                description=f"Set {secret_key} to a long random value in Railway environment variables.",
                severity="important",
            )

    paths = storage_paths()
    if str(paths.data_dir) == "/data/life-assistant" and not paths.data_dir.exists():
        warnings.append("Railway volume path is not created yet.")
    if not folder_is_writable(paths.data_dir):
        warnings.append("Configured data directory is not writable.")
        _review_once(
            session,
            object_type="storage_writable",
            title="Production storage is not writable",
            description=f"The configured data directory is not writable: {paths.data_dir}",
        )

    finance_settings = session.exec(select(FinanceImportSettings).order_by(FinanceImportSettings.id)).first()
    if finance_settings and finance_settings.watcher_enabled:
        warnings.append("Finance file watcher is enabled in production, but Railway should use upload imports.")
        _review_once(
            session,
            object_type="finance_watcher",
            title="Disable finance watcher in production",
            description="Railway cannot watch local Mac folders. Use finance file uploads instead.",
            severity="important",
        )

    backup_settings = session.exec(select(BackupSettings).order_by(BackupSettings.id)).first()
    if backup_settings and not folder_is_writable(storage_paths().backups):
        warnings.append("Backup folder is not writable.")
        _review_once(
            session,
            object_type="backup_writable",
            title="Backup folder is not writable",
            description=f"Backups should be written under the Railway volume, currently: {backup_settings.backup_folder}",
            severity="important",
        )

    replica_count = env("RAILWAY_REPLICA_COUNT") or env("RAILWAY_NUM_REPLICAS")
    if scheduler_enabled() and replica_count and replica_count not in {"1", "01"}:
        warnings.append("Scheduler is enabled while multiple Railway replicas may be running.")
        _review_once(
            session,
            object_type="scheduler_replicas",
            title="Scheduler should run on only one Railway replica",
            description="Set SCHEDULER_ENABLED=false on extra replicas or move jobs to a single worker service.",
            severity="important",
        )
    return warnings


def validate_production_configuration(session: Session) -> list[str]:
    warnings = production_warnings(session)
    if warnings:
        record_system_log(
            session,
            level="warning",
            module="deployment",
            message="Production deployment warnings detected",
            details={"warnings": warnings},
        )
    return warnings


def build_production_health(session: Session) -> ProductionHealthSummary:
    database_status = "ok"
    try:
        session.exec(text("SELECT 1")).all()
    except Exception:
        database_status = "error"

    paths = storage_paths()
    storage_writable = folder_is_writable(paths.data_dir)
    backup_writable = folder_is_writable(paths.backups)
    warnings = production_warnings(session)
    return ProductionHealthSummary(
        app_status="ok" if database_status == "ok" and storage_writable else "degraded",
        app_env=app_env(),
        production_mode=is_production(),
        database_status=database_status,
        database_type=database_type(),
        storage_writable=storage_writable,
        auth_enabled=auth_is_enabled(session),
        scheduler_enabled=scheduler_enabled(),
        google_calendar_configured=google_calendar_configured(),
        garmin_configured=garmin_configured(),
        backup_folder_writable=backup_writable,
        frontend_public_url=frontend_public_url(),
        backend_public_url=backend_public_url(),
        data_dir=str(data_dir()),
        warnings=warnings,
    )
