from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from fastapi.responses import FileResponse
from sqlmodel import Session, select

from ..database import get_session
from ..models import (
    ActionItem,
    ActionItemCreate,
    ActionItemRead,
    ActionItemUpdate,
    AuditLog,
    AuditLogRead,
    BackupCleanupRequest,
    BackupCleanupResult,
    BackupRestoreRequest,
    BackupValidationRequest,
    BackupValidationSummary,
    BackupRun,
    BackupRunRead,
    BackupRunRequest,
    BackupSettings,
    BackupSettingsRead,
    BackupSettingsUpdate,
    ExportRun,
    ExportRunRead,
    FeatureFlag,
    FeatureFlagRead,
    FeatureFlagUpdate,
    MigrationRun,
    MigrationRunRead,
    MobileHealthSummary,
    ProductionHealthSummary,
    ReviewItem,
    ReviewItemBulkActionRequest,
    ReviewItemBulkActionSummary,
    ReviewItemBulkRequest,
    ReviewItemCreateActionRequest,
    ReviewItemCreateScheduleRequest,
    ReviewItemCreate,
    ReviewItemReasonRequest,
    ReviewItemRead,
    ReviewItemSnoozeRequest,
    ReviewItemUpdate,
    ReviewQueueGrouped,
    ReviewQueueSummary,
    RestoreRun,
    ScheduleRequest,
    ScheduleRequestRead,
    RestoreRunRead,
    SystemHealthDetail,
    SystemLog,
    SystemLogRead,
    CalendarIntegration,
    FinanceImportRun,
    GarminIntegration,
    Reminder,
    ScheduleConflict,
    SecuritySetting,
    UserAuth,
    utc_now,
)
from .action_items import complete_action_item, create_action_item, skip_action_item, update_action_item
from .audit_log import record_audit_log
from .backups import cleanup_old_backups, create_database_backup, create_files_backup, create_full_backup, delete_backup, get_backup_settings, list_backups, run_backup, validate_backup_archive
from .demo_seed import clear_demo_day_of_life_result, seed_demo_day_of_life_result
from .exports import create_json_export, list_exports
from .feature_flags import seed_default_feature_flags, update_feature_flag
from .health_checks import get_core_health
from .migration_safety import create_migration_backup_run, list_migration_runs, migration_status
from .production import build_production_health
from .review_queue import (
    bulk_dismiss_review_items,
    bulk_dismiss_review_items_with_summary,
    bulk_resolve_review_items,
    bulk_resolve_review_items_with_summary,
    bulk_snooze_review_items,
    bulk_snooze_review_items_with_summary,
    create_action_from_review_item,
    create_review_item_from_payload,
    create_schedule_request_from_review_item,
    dismiss_review_item,
    get_grouped_review_items,
    get_review_summary,
    is_snoozed,
    pin_review_item,
    resolve_review_item,
    snooze_review_item,
    unpin_review_item,
    update_review_item,
)
from .restores import list_restores, restore_from_backup, validate_restore_archive
from .smoke_tests import (
    DemoDataResult,
    SmokeCheckResult,
    run_smoke_checks,
)
from ..config import app_env


router = APIRouter(prefix="/core", tags=["core"])


def require_local_demo_confirmation(x_demo_confirm: str | None) -> None:
    if app_env() == "production":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Demo data tools are disabled in production.")
    if (x_demo_confirm or "").lower() != "yes":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Demo data tools require X-Demo-Confirm: yes.")


def get_action_or_404(session: Session, action_id: int) -> ActionItem:
    action = session.get(ActionItem, action_id)
    if action is None:
        raise HTTPException(status_code=404, detail="Action item not found")
    return action


def get_review_or_404(session: Session, review_id: int) -> ReviewItem:
    item = session.get(ReviewItem, review_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Review item not found")
    return item


@router.get("/actions", response_model=list[ActionItemRead])
def list_actions(
    status_filter: str | None = None,
    source_module: str | None = None,
    session: Session = Depends(get_session),
) -> list[ActionItem]:
    statement = select(ActionItem)
    if status_filter:
        statement = statement.where(ActionItem.status == status_filter)
    if source_module:
        statement = statement.where(ActionItem.source_module == source_module)
    return list(session.exec(statement.order_by(ActionItem.created_at.desc())).all())


@router.post("/actions", response_model=ActionItemRead, status_code=status.HTTP_201_CREATED)
def create_action(action: ActionItemCreate, session: Session = Depends(get_session)) -> ActionItem:
    return create_action_item(session, action)


@router.patch("/actions/{action_id}", response_model=ActionItemRead)
def patch_action(action_id: int, update: ActionItemUpdate, session: Session = Depends(get_session)) -> ActionItem:
    return update_action_item(session, get_action_or_404(session, action_id), update)


@router.post("/actions/{action_id}/complete", response_model=ActionItemRead)
def complete_action(action_id: int, session: Session = Depends(get_session)) -> ActionItem:
    return complete_action_item(session, get_action_or_404(session, action_id))


@router.post("/actions/{action_id}/skip", response_model=ActionItemRead)
def skip_action(action_id: int, session: Session = Depends(get_session)) -> ActionItem:
    return skip_action_item(session, get_action_or_404(session, action_id))


@router.get("/review", response_model=list[ReviewItemRead])
def list_review_items(
    status_filter: str | None = "open",
    source_module: str | None = None,
    include_snoozed: bool = True,
    session: Session = Depends(get_session),
) -> list[ReviewItem]:
    statement = select(ReviewItem)
    if status_filter:
        statement = statement.where(ReviewItem.status == status_filter)
    if source_module:
        statement = statement.where(ReviewItem.source_module == source_module)
    items = list(session.exec(statement.order_by(ReviewItem.priority_score.desc(), ReviewItem.created_at.desc())).all())
    if not include_snoozed:
        items = [item for item in items if not is_snoozed(item)]
    return items


@router.get("/review/summary", response_model=ReviewQueueSummary)
def review_summary(
    preset: str | None = Query(default=None, pattern="^(personal_today|personal_this_week|system_maintenance|all_open|snoozed_parked)$"),
    session: Session = Depends(get_session),
) -> ReviewQueueSummary:
    return get_review_summary(session, preset=preset)


@router.get("/review/grouped", response_model=ReviewQueueGrouped)
def grouped_review_items(
    group_by: str = Query(default="source_module", pattern="^(source_module|severity|date|none)$"),
    preset: str | None = Query(default=None, pattern="^(personal_today|personal_this_week|system_maintenance|all_open|snoozed_parked)$"),
    status_filter: str | None = "open",
    source_module: str | None = None,
    severity: str | None = None,
    pinned: bool | None = None,
    snoozed: bool | None = False,
    has_action_url: bool | None = None,
    q: str | None = None,
    sort_by: str = Query(default="priority_score", pattern="^(priority_score|newest|oldest|severity|source_module)$"),
    session: Session = Depends(get_session),
) -> ReviewQueueGrouped:
    return get_grouped_review_items(
        session,
        group_by=group_by,
        status_filter=status_filter,
        source_module=source_module,
        severity=severity,
        pinned=pinned,
        snoozed=snoozed,
        has_action_url=has_action_url,
        q=q,
        sort_by=sort_by,
        preset=preset,
    )


@router.post("/review", response_model=ReviewItemRead, status_code=status.HTTP_201_CREATED)
def create_review_item(review: ReviewItemCreate, session: Session = Depends(get_session)) -> ReviewItem:
    return create_review_item_from_payload(session, review)


@router.post("/review/bulk/resolve", response_model=ReviewItemBulkActionSummary)
def bulk_resolve_review_summary(payload: ReviewItemBulkActionRequest, session: Session = Depends(get_session)) -> ReviewItemBulkActionSummary:
    return bulk_resolve_review_items_with_summary(session, payload)


@router.post("/review/bulk/dismiss", response_model=ReviewItemBulkActionSummary)
def bulk_dismiss_review_summary(payload: ReviewItemBulkActionRequest, session: Session = Depends(get_session)) -> ReviewItemBulkActionSummary:
    return bulk_dismiss_review_items_with_summary(session, payload)


@router.post("/review/bulk/snooze", response_model=ReviewItemBulkActionSummary)
def bulk_snooze_review_summary(payload: ReviewItemBulkActionRequest, session: Session = Depends(get_session)) -> ReviewItemBulkActionSummary:
    try:
        return bulk_snooze_review_items_with_summary(session, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/review/{review_id}", response_model=ReviewItemRead)
def patch_review(review_id: int, update: ReviewItemUpdate, session: Session = Depends(get_session)) -> ReviewItem:
    return update_review_item(session, get_review_or_404(session, review_id), update)


@router.post("/review/{review_id}/resolve", response_model=ReviewItemRead)
def resolve_review(review_id: int, payload: ReviewItemReasonRequest | None = None, session: Session = Depends(get_session)) -> ReviewItem:
    return resolve_review_item(session, get_review_or_404(session, review_id), reason=payload.reason if payload else None)


@router.post("/review/{review_id}/dismiss", response_model=ReviewItemRead)
def dismiss_review(review_id: int, payload: ReviewItemReasonRequest | None = None, session: Session = Depends(get_session)) -> ReviewItem:
    return dismiss_review_item(session, get_review_or_404(session, review_id), reason=payload.reason if payload else None)


@router.post("/review/bulk-resolve", response_model=list[ReviewItemRead])
def bulk_resolve_review(payload: ReviewItemBulkRequest, session: Session = Depends(get_session)) -> list[ReviewItem]:
    return bulk_resolve_review_items(session, payload)


@router.post("/review/bulk-dismiss", response_model=list[ReviewItemRead])
def bulk_dismiss_review(payload: ReviewItemBulkRequest, session: Session = Depends(get_session)) -> list[ReviewItem]:
    return bulk_dismiss_review_items(session, payload)


@router.post("/review/bulk-snooze", response_model=list[ReviewItemRead])
def bulk_snooze_review(payload: ReviewItemBulkRequest, session: Session = Depends(get_session)) -> list[ReviewItem]:
    try:
        return bulk_snooze_review_items(session, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/review/{review_id}/snooze", response_model=ReviewItemRead)
def snooze_review(review_id: int, payload: ReviewItemSnoozeRequest, session: Session = Depends(get_session)) -> ReviewItem:
    return snooze_review_item(session, get_review_or_404(session, review_id), payload)


@router.post("/review/{review_id}/pin", response_model=ReviewItemRead)
def pin_review(review_id: int, session: Session = Depends(get_session)) -> ReviewItem:
    return pin_review_item(session, get_review_or_404(session, review_id))


@router.post("/review/{review_id}/unpin", response_model=ReviewItemRead)
def unpin_review(review_id: int, session: Session = Depends(get_session)) -> ReviewItem:
    return unpin_review_item(session, get_review_or_404(session, review_id))


@router.post("/review/{review_id}/create-action-item", response_model=ActionItemRead, status_code=status.HTTP_201_CREATED)
def review_create_action_item(
    review_id: int,
    payload: ReviewItemCreateActionRequest | None = None,
    session: Session = Depends(get_session),
) -> ActionItem:
    return create_action_from_review_item(session, get_review_or_404(session, review_id), payload)


@router.post("/review/{review_id}/create-schedule-request", response_model=ScheduleRequestRead, status_code=status.HTTP_201_CREATED)
def review_create_schedule_request(
    review_id: int,
    payload: ReviewItemCreateScheduleRequest | None = None,
    session: Session = Depends(get_session),
) -> ScheduleRequest:
    return create_schedule_request_from_review_item(session, get_review_or_404(session, review_id), payload)


@router.get("/audit-log", response_model=list[AuditLogRead])
def list_audit_log(
    module: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_session),
) -> list[AuditLog]:
    statement = select(AuditLog)
    if module:
        statement = statement.where(AuditLog.module == module)
    return list(session.exec(statement.order_by(AuditLog.created_at.desc()).limit(limit)).all())


@router.get("/system-log", response_model=list[SystemLogRead])
def list_system_log(
    level: str | None = None,
    module: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_session),
) -> list[SystemLog]:
    statement = select(SystemLog)
    if level:
        statement = statement.where(SystemLog.level == level)
    if module:
        statement = statement.where(SystemLog.module == module)
    return list(session.exec(statement.order_by(SystemLog.created_at.desc()).limit(limit)).all())


@router.get("/feature-flags", response_model=list[FeatureFlagRead])
def list_feature_flags(session: Session = Depends(get_session)) -> list[FeatureFlag]:
    seed_default_feature_flags(session)
    return list(session.exec(select(FeatureFlag).order_by(FeatureFlag.key)).all())


@router.patch("/feature-flags/{flag_id}", response_model=FeatureFlagRead)
def patch_feature_flag(flag_id: int, update: FeatureFlagUpdate, session: Session = Depends(get_session)) -> FeatureFlag:
    flag = session.get(FeatureFlag, flag_id)
    if flag is None:
        raise HTTPException(status_code=404, detail="Feature flag not found")
    return update_feature_flag(session, flag, update)


@router.post("/backups/run", response_model=BackupRunRead, status_code=status.HTTP_201_CREATED)
def create_backup(request: BackupRunRequest | None = None, session: Session = Depends(get_session)) -> BackupRun:
    return run_backup(session, request or BackupRunRequest())


@router.post("/backups/run-database", response_model=BackupRunRead, status_code=status.HTTP_201_CREATED)
def run_database_backup(request: BackupRunRequest | None = None, session: Session = Depends(get_session)) -> BackupRun:
    return create_database_backup(session, request or BackupRunRequest(backup_type="database"))


@router.post("/backups/run-files", response_model=BackupRunRead, status_code=status.HTTP_201_CREATED)
def run_files_backup(request: BackupRunRequest | None = None, session: Session = Depends(get_session)) -> BackupRun:
    return create_files_backup(session, request or BackupRunRequest(backup_type="files"))


@router.post("/backups/run-full", response_model=BackupRunRead, status_code=status.HTTP_201_CREATED)
def run_full_backup(request: BackupRunRequest | None = None, session: Session = Depends(get_session)) -> BackupRun:
    return create_full_backup(session, request or BackupRunRequest(backup_type="full"))


@router.get("/backups", response_model=list[BackupRunRead])
def list_backup_runs(session: Session = Depends(get_session)) -> list[BackupRun]:
    return list_backups(session)


@router.get("/backups/settings", response_model=BackupSettingsRead)
def backup_settings(session: Session = Depends(get_session)) -> BackupSettings:
    return get_backup_settings(session)


@router.patch("/backups/settings", response_model=BackupSettingsRead)
def update_backup_settings(update: BackupSettingsUpdate, session: Session = Depends(get_session)) -> BackupSettings:
    settings = get_backup_settings(session)
    before = settings.model_dump()
    data = update.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(settings, key, value)
    session.add(settings)
    session.commit()
    session.refresh(settings)
    record_audit_log(session, actor="user", module="core", action="update_backup_settings", object_type="backup_settings", object_id=settings.id, before=before, after=settings.model_dump())
    return settings


@router.post("/backups/cleanup", response_model=BackupCleanupResult)
def cleanup_backups(request: BackupCleanupRequest | None = None, session: Session = Depends(get_session)) -> BackupCleanupResult:
    return cleanup_old_backups(session, request)


@router.get("/backups/download/{backup_id}")
def download_backup(backup_id: int, session: Session = Depends(get_session)) -> FileResponse:
    backup = session.get(BackupRun, backup_id)
    if backup is None or not backup.file_path:
        raise HTTPException(status_code=404, detail="Backup file not found")
    path = Path(backup.file_path).expanduser()
    if not path.exists():
        raise HTTPException(status_code=404, detail="Backup file missing from disk")
    return FileResponse(path, filename=path.name)


@router.get("/backups/{backup_id}", response_model=BackupRunRead)
def get_backup(backup_id: int, session: Session = Depends(get_session)) -> BackupRun:
    backup = session.get(BackupRun, backup_id)
    if backup is None:
        raise HTTPException(status_code=404, detail="Backup run not found")
    return backup


@router.delete("/backups/{backup_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_backup_endpoint(backup_id: int, session: Session = Depends(get_session)) -> Response:
    backup = session.get(BackupRun, backup_id)
    if backup is None:
        raise HTTPException(status_code=404, detail="Backup run not found")
    delete_backup(session, backup)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/exports", response_model=list[ExportRunRead])
def exports(session: Session = Depends(get_session)) -> list[ExportRun]:
    return list_exports(session)


@router.post("/exports/json", response_model=ExportRunRead, status_code=status.HTTP_201_CREATED)
def create_export_json(session: Session = Depends(get_session)) -> ExportRun:
    return create_json_export(session)


@router.get("/exports/{export_id}", response_model=ExportRunRead)
def get_export(export_id: int, session: Session = Depends(get_session)) -> ExportRun:
    export = session.get(ExportRun, export_id)
    if export is None:
        raise HTTPException(status_code=404, detail="Export run not found")
    return export


@router.get("/exports/download/{export_id}")
def download_export(export_id: int, session: Session = Depends(get_session)) -> FileResponse:
    export = session.get(ExportRun, export_id)
    if export is None or not export.file_path:
        raise HTTPException(status_code=404, detail="Export file not found")
    path = Path(export.file_path).expanduser()
    if not path.exists():
        raise HTTPException(status_code=404, detail="Export file missing from disk")
    return FileResponse(path, filename=path.name)


@router.get("/restores", response_model=list[RestoreRunRead])
def restores(session: Session = Depends(get_session)) -> list[RestoreRun]:
    return list_restores(session)


@router.post("/restores/validate", response_model=RestoreRunRead)
def validate_restore(request: BackupValidationRequest, session: Session = Depends(get_session)) -> RestoreRun:
    return validate_restore_archive(session, request)


@router.post("/restores/restore", response_model=RestoreRunRead)
def restore_endpoint(request: BackupRestoreRequest, session: Session = Depends(get_session)) -> RestoreRun:
    return restore_from_backup(session, request)


@router.get("/restores/{restore_id}", response_model=RestoreRunRead)
def get_restore(restore_id: int, session: Session = Depends(get_session)) -> RestoreRun:
    restore = session.get(RestoreRun, restore_id)
    if restore is None:
        raise HTTPException(status_code=404, detail="Restore run not found")
    return restore


@router.get("/migrations/status")
def migration_status_endpoint() -> dict:
    return migration_status()


@router.post("/migrations/pre-migration-backup", response_model=MigrationRunRead, status_code=status.HTTP_201_CREATED)
def pre_migration_backup(session: Session = Depends(get_session)) -> MigrationRun:
    return create_migration_backup_run(session)


@router.get("/migrations/runs", response_model=list[MigrationRunRead])
def migration_runs(session: Session = Depends(get_session)) -> list[MigrationRun]:
    return list_migration_runs(session)


@router.get("/health", response_model=SystemHealthDetail)
def core_health(session: Session = Depends(get_session)) -> SystemHealthDetail:
    return get_core_health(session)


@router.get("/health/details", response_model=SystemHealthDetail)
def core_health_details(session: Session = Depends(get_session)) -> SystemHealthDetail:
    return get_core_health(session)


@router.get("/health/dev")
def core_dev_health(session: Session = Depends(get_session)) -> dict:
    health = get_core_health(session)
    auth_user = session.exec(select(UserAuth)).first()
    local_network_enabled = False
    setting = session.exec(select(SecuritySetting).where(SecuritySetting.key == "local_network_access_enabled")).first()
    if setting is not None:
        local_network_enabled = setting.value_json.lower() == "true"
    google = session.exec(select(CalendarIntegration).where(CalendarIntegration.provider == "google")).first()
    garmin = session.exec(select(GarminIntegration).order_by(GarminIntegration.id)).first()
    return {
        "app_status": "ok",
        "database_status": "ok" if health.database_reachable else "error",
        "auth_enabled": bool(auth_user and auth_user.auth_enabled),
        "local_network_access_enabled": local_network_enabled,
        "backup_folder_status": "ok" if health.backup_folder_exists else "missing",
        "reminders_scheduler_status": health.reminder_scheduler_status,
        "finance_watcher_status": health.finance_watcher_status,
        "garmin_integration_status": garmin.status if garmin else "disconnected",
        "google_calendar_status": google.status if google else "disconnected",
        "warnings": health.warnings,
    }


@router.get("/health/production", response_model=ProductionHealthSummary)
def core_production_health(session: Session = Depends(get_session)) -> ProductionHealthSummary:
    return build_production_health(session)


@router.get("/health/mobile-summary", response_model=MobileHealthSummary)
def core_mobile_health_summary(session: Session = Depends(get_session)) -> MobileHealthSummary:
    now = utc_now()
    today = now.date()
    open_reviews = list(session.exec(select(ReviewItem).where(ReviewItem.status == "open")).all())
    today_reminders = list(session.exec(select(Reminder).where(Reminder.status.in_(["pending", "triggered", "snoozed"]))).all())

    def is_due(value) -> bool:
        if value is None:
            return False
        comparable = value if value.tzinfo else value.replace(tzinfo=now.tzinfo)
        return comparable <= now

    today_reminder_count = len(
        [
            reminder
            for reminder in today_reminders
            if is_due(reminder.trigger_at) or is_due(reminder.due_at)
        ]
    )
    today_conflicts = list(
        session.exec(select(ScheduleConflict).where(ScheduleConflict.status == "open", ScheduleConflict.date == today)).all()
    )
    latest_backup = session.exec(select(BackupRun).order_by(BackupRun.started_at.desc())).first()
    google = session.exec(select(CalendarIntegration).where(CalendarIntegration.provider == "google")).first()
    garmin = session.exec(select(GarminIntegration).order_by(GarminIntegration.id)).first()
    latest_import = session.exec(select(FinanceImportRun).order_by(FinanceImportRun.started_at.desc())).first()
    return MobileHealthSummary(
        backend_status="ok",
        open_review_count=len(open_reviews),
        critical_review_count=len([item for item in open_reviews if item.severity in {"important", "critical"}]),
        today_reminder_count=today_reminder_count,
        today_conflict_count=len(today_conflicts),
        last_backup_status=latest_backup.status if latest_backup else None,
        google_calendar_status=google.status if google else "disconnected",
        garmin_status=garmin.status if garmin else "disconnected",
        finance_import_status=latest_import.status if latest_import else "unknown",
    )


@router.get("/smoke", response_model=SmokeCheckResult)
def core_smoke(session: Session = Depends(get_session)) -> SmokeCheckResult:
    return run_smoke_checks(session)


@router.post("/smoke/run", response_model=SmokeCheckResult)
def core_smoke_run(session: Session = Depends(get_session)) -> SmokeCheckResult:
    return run_smoke_checks(session)


@router.post("/demo-data/seed", response_model=DemoDataResult)
def core_seed_demo_data(
    x_demo_confirm: str | None = Header(default=None, alias="X-Demo-Confirm"),
    session: Session = Depends(get_session),
) -> DemoDataResult:
    require_local_demo_confirmation(x_demo_confirm)
    return seed_demo_day_of_life_result(session)


@router.post("/demo-data/clear", response_model=DemoDataResult)
def core_clear_demo_data(
    x_demo_confirm: str | None = Header(default=None, alias="X-Demo-Confirm"),
    session: Session = Depends(get_session),
) -> DemoDataResult:
    require_local_demo_confirmation(x_demo_confirm)
    return clear_demo_day_of_life_result(session)


@router.post("/backups/restore", response_model=RestoreRunRead)
def legacy_restore_backup_endpoint(request: BackupRestoreRequest, session: Session = Depends(get_session)) -> RestoreRun:
    return restore_from_backup(session, request)
