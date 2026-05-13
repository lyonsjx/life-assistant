from __future__ import annotations

from sqlalchemy import text
from sqlmodel import Session, select

from ..auth.sessions import auth_is_enabled
from ..config import (
    app_env,
    auth_required,
    backend_public_url,
    cors_allowed_origins,
    data_dir,
    database_type,
    env,
    finance_file_watcher_enabled,
    folder_is_writable,
    frontend_public_url,
    garmin_configured,
    google_calendar_configured,
    google_redirect_uri,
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
    frontend_url = (frontend_public_url() or "").rstrip("/")
    if not frontend_url:
        warnings.append("FRONTEND_PUBLIC_URL is missing.")
        _review_once(
            session,
            object_type="frontend_public_url",
            title="FRONTEND_PUBLIC_URL is missing",
            description="Set FRONTEND_PUBLIC_URL to the deployed Railway frontend URL.",
            severity="important",
        )
    elif frontend_url not in origins:
        warnings.append("CORS_ALLOWED_ORIGINS does not include the frontend public URL.")
        _review_once(
            session,
            object_type="cors_frontend_missing",
            title="CORS does not include frontend URL",
            description="Set CORS_ALLOWED_ORIGINS to the deployed Railway frontend URL.",
            severity="important",
        )

    if auth_required() and not auth_is_enabled(session):
        warnings.append("Authentication is not enabled. Complete first password setup before using production.")
        _review_once(
            session,
            object_type="production_auth",
            title="Production authentication is not configured",
            description="Create the first admin password before using the deployed app.",
        )

    for secret_key in ["AUTH_TOKEN_SECRET", "ENCRYPTION_KEY"]:
        if not env(secret_key):
            warnings.append(f"{secret_key} is missing.")
            _review_once(
                session,
                object_type=f"missing_{secret_key.lower()}",
                title=f"{secret_key} is missing",
                description=f"Set {secret_key} to a long random value in Railway environment variables.",
                severity="important",
            )

    if not env("CALENDAR_TOKEN_ENCRYPTION_KEY") and not env("ENCRYPTION_KEY"):
        warnings.append("Google Calendar token encryption key is missing.")
        _review_once(
            session,
            object_type="missing_calendar_token_encryption_key",
            title="Google Calendar token encryption key is missing",
            description="Set CALENDAR_TOKEN_ENCRYPTION_KEY or ENCRYPTION_KEY to a stable long random value in Railway. Do not rotate it after connecting Google Calendar.",
            severity="important",
        )

    paths = storage_paths()
    if str(paths.data_dir) != "/data/life-assistant":
        warnings.append("Railway volume path is not configured as /data/life-assistant.")
        _review_once(
            session,
            object_type="railway_volume_path",
            title="Railway volume path is not configured",
            description=f"Set LIFE_ASSISTANT_DATA_DIR=/data/life-assistant. Current value: {paths.data_dir}",
            severity="important",
        )
    elif not paths.data_dir.exists():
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
    if finance_file_watcher_enabled() or (finance_settings and finance_settings.watcher_enabled):
        warnings.append("Finance file watcher is enabled in production, but Railway should use upload imports.")
        _review_once(
            session,
            object_type="finance_watcher",
            title="Disable finance watcher in production",
            description="Railway cannot watch local Mac folders. Use finance file uploads instead.",
            severity="important",
        )

    if scheduler_enabled() is False:
        warnings.append("Scheduler is disabled; reminders and scheduled jobs will not run automatically.")

    redirect_uri = google_redirect_uri()
    expected_redirect_uri = f"{backend_public_url().rstrip('/')}/calendar/google/callback" if backend_public_url() else None
    if google_calendar_configured():
        if not redirect_uri:
            warnings.append("GOOGLE_REDIRECT_URI is missing.")
            _review_once(
                session,
                object_type="google_redirect_uri_missing",
                title="Google Calendar redirect URI is missing",
                description="Set GOOGLE_REDIRECT_URI to BACKEND_PUBLIC_URL + /calendar/google/callback.",
                severity="important",
            )
        elif expected_redirect_uri and redirect_uri.rstrip("/") != expected_redirect_uri:
            warnings.append("GOOGLE_REDIRECT_URI does not match the backend public callback URL.")
            _review_once(
                session,
                object_type="google_redirect_uri_mismatch",
                title="Google Calendar redirect URI mismatch",
                description=f"Expected {expected_redirect_uri}, but GOOGLE_REDIRECT_URI is {redirect_uri}.",
                severity="important",
            )

    if garmin_configured() and env("GARMIN_AUTH_STORAGE_MODE") != "encrypted_session":
        warnings.append("Garmin auth storage is not configured for encrypted sessions.")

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
    resolved_database_type = "unknown"
    try:
        session.exec(text("SELECT 1")).all()
        resolved_database_type = database_type()
    except Exception:
        database_status = "error"

    paths = storage_paths()
    storage_writable = folder_is_writable(paths.data_dir)
    backup_writable = folder_is_writable(paths.backups)
    warnings = production_warnings(session)
    origins = cors_allowed_origins()
    finance_settings = session.exec(select(FinanceImportSettings).order_by(FinanceImportSettings.id)).first()
    frontend_url = (frontend_public_url() or "").rstrip("/")
    redirect_uri = google_redirect_uri()
    expected_redirect_uri = f"{backend_public_url().rstrip('/')}/calendar/google/callback" if backend_public_url() else None
    google_redirect_matches_backend = None
    if redirect_uri or expected_redirect_uri:
        google_redirect_matches_backend = bool(redirect_uri and expected_redirect_uri and redirect_uri.rstrip("/") == expected_redirect_uri)
    return ProductionHealthSummary(
        app_status="ok" if database_status == "ok" and storage_writable else "degraded",
        app_env=app_env(),
        production_mode=is_production(),
        database_status=database_status,
        database_type=resolved_database_type,
        storage_base_path=str(paths.data_dir),
        storage_writable=storage_writable,
        auth_enabled=auth_is_enabled(session),
        auth_required=auth_required(),
        cors_configured=bool(frontend_url and frontend_url in origins and "*" not in origins),
        scheduler_enabled=scheduler_enabled(),
        finance_watcher_enabled=bool(finance_file_watcher_enabled() or (finance_settings and finance_settings.watcher_enabled)),
        google_calendar_configured=google_calendar_configured(),
        google_redirect_uri=redirect_uri,
        google_redirect_matches_backend=google_redirect_matches_backend,
        garmin_configured=garmin_configured(),
        backup_dir_writable=backup_writable,
        backup_folder_writable=backup_writable,
        frontend_public_url=frontend_public_url(),
        backend_public_url=backend_public_url(),
        data_dir=str(data_dir()),
        warnings=warnings,
    )
