from __future__ import annotations

from pathlib import Path

from sqlmodel import Session, select

from ..core.backups import backup_folder_for, get_backup_settings
from ..core.review_queue import create_review_item
from ..core.system_log import record_system_log
from ..finance_imports.file_utils import ensure_import_folders
from ..finance_imports.import_service import get_import_settings
from ..models import (
    BackupRun,
    CalendarIntegration,
    FitnessSettings,
    HomeRoom,
    LiftingWorkoutTemplate,
    ModuleSetting,
    Recipe,
    RecipeTag,
    ReminderRule,
    ReviewItem,
    SetupCheckItem,
    SetupStatusSummary,
)
from .modules import list_modules, module_enabled
from .onboarding import get_or_create_onboarding_state, list_steps
from .user_profile import get_or_create_profile


def review_once(session: Session, item: SetupCheckItem) -> None:
    existing = session.exec(
        select(ReviewItem).where(
            ReviewItem.source_module == "settings",
            ReviewItem.source_object_type == "setup_check",
            ReviewItem.title == item.title,
            ReviewItem.status == "open",
        )
    ).first()
    if existing is None:
        create_review_item(
            session,
            source_module="settings",
            source_object_type="setup_check",
            source_object_id=0,
            title=item.title,
            description=item.details or "Complete this item in Settings.",
            severity=item.severity,
            action_url=item.action_url or "/settings",
        )


def set_module_status(session: Session, module_key: str, status: str) -> None:
    module = session.exec(select(ModuleSetting).where(ModuleSetting.module_key == module_key)).first()
    if module is None or not module.enabled:
        return
    if module.setup_status != status:
        module.setup_status = status
        session.add(module)
        session.commit()


def add_item(items: list[SetupCheckItem], *, key: str, title: str, status: str, severity: str = "info", module_key: str | None = None, required: bool = False, action_url: str | None = None, details: str | None = None) -> None:
    items.append(SetupCheckItem(key=key, title=title, status=status, severity=severity, module_key=module_key, required=required, action_url=action_url, details=details))


def run_setup_checks(session: Session, *, create_reviews: bool = True) -> SetupStatusSummary:
    profile = get_or_create_profile(session)
    modules = list_modules(session)
    state = get_or_create_onboarding_state(session)
    steps = list_steps(session)
    missing: list[SetupCheckItem] = []
    recommended: list[SetupCheckItem] = []

    if not profile.timezone:
        add_item(missing, key="profile_timezone", title="Profile timezone is missing", status="missing", severity="important", required=True, action_url="/settings/profile")

    required_steps = [step for step in steps if step.required]
    completed_required = [step for step in required_steps if step.status == "completed"]
    if len(completed_required) < len(required_steps):
        add_item(missing, key="required_onboarding", title="Required onboarding steps are incomplete", status="missing", severity="important", required=True, action_url="/settings/onboarding")

    settings = get_backup_settings(session)
    backup_folder = backup_folder_for(session=session)
    backup_folder_exists = backup_folder.exists()
    last_backup = session.exec(select(BackupRun).where(BackupRun.status == "completed").order_by(BackupRun.finished_at.desc())).first()
    if not backup_folder_exists:
        add_item(missing, key="backup_folder", title="Backup folder is missing", status="missing", severity="important", module_key="backups", required=True, action_url="/system", details=f"Expected backup folder: {settings.backup_folder}")
    if last_backup is None:
        add_item(missing, key="backup_missing", title="No successful backup after setup", status="missing", severity="important", module_key="backups", required=True, action_url="/system")
        set_module_status(session, "backups", "partial")
    else:
        set_module_status(session, "backups", "complete")

    if module_enabled(session, "calendar"):
        integration = session.exec(select(CalendarIntegration).where(CalendarIntegration.provider == "google")).first()
        if integration is None or integration.status != "connected":
            add_item(recommended, key="calendar_not_connected", title="Google Calendar enabled but not connected", status="recommended", severity="warning", module_key="calendar", action_url="/calendar")
            set_module_status(session, "calendar", "partial")
        else:
            set_module_status(session, "calendar", "complete")

    if module_enabled(session, "finance"):
        import_settings = get_import_settings(session)
        folders = ensure_import_folders(import_settings.default_watch_folder)
        if not folders.inbox.exists():
            add_item(missing, key="finance_inbox_missing", title="Finance inbox folder is missing", status="missing", severity="important", module_key="finance", action_url="/finances", details=str(folders.inbox))
            set_module_status(session, "finance", "partial")
        else:
            set_module_status(session, "finance", "complete")

    if module_enabled(session, "meals"):
        recipes = session.exec(select(Recipe)).first()
        tags = session.exec(select(RecipeTag)).first()
        if recipes is None or tags is None:
            add_item(recommended, key="meals_seed_missing", title="Meals needs recipes or categories", status="recommended", severity="warning", module_key="meals", action_url="/meals")
            set_module_status(session, "meals", "partial")
        else:
            set_module_status(session, "meals", "complete")

    if module_enabled(session, "housework"):
        room = session.exec(select(HomeRoom)).first()
        if room is None:
            add_item(recommended, key="housework_rooms_missing", title="Housework rooms are not set up", status="recommended", severity="warning", module_key="housework", action_url="/housework")
            set_module_status(session, "housework", "partial")
        else:
            set_module_status(session, "housework", "complete")

    if module_enabled(session, "fitness"):
        settings_row = session.exec(select(FitnessSettings)).first()
        template = session.exec(select(LiftingWorkoutTemplate)).first()
        if settings_row is None or template is None:
            add_item(recommended, key="fitness_defaults_missing", title="Fitness defaults are not set up", status="recommended", severity="warning", module_key="fitness", action_url="/fitness")
            set_module_status(session, "fitness", "partial")
        else:
            set_module_status(session, "fitness", "complete")

    if module_enabled(session, "reminders"):
        rule = session.exec(select(ReminderRule)).first()
        if rule is None:
            add_item(recommended, key="reminder_rules_missing", title="Reminder rules are not seeded", status="recommended", severity="warning", module_key="reminders", action_url="/reminders")
            set_module_status(session, "reminders", "partial")
        else:
            set_module_status(session, "reminders", "complete")

    all_issues = missing + recommended
    if create_reviews:
        for item in all_issues:
            if item.severity in {"important", "warning"}:
                review_once(session, item)
    completed_steps = len([step for step in steps if step.status == "completed"])
    completion_percentage = int((completed_steps / max(len(steps), 1)) * 100)
    record_system_log(session, level="info", module="settings", message="Setup checks run", details={"missing": len(missing), "recommended": len(recommended)})
    return SetupStatusSummary(
        onboarding=state,
        profile=profile,
        modules=modules,
        completion_percentage=completion_percentage,
        required_steps_completed=not any(item.required for item in missing),
        missing_items=missing,
        recommended_actions=recommended,
    )
