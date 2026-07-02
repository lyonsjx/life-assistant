from __future__ import annotations

from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..core.feature_flags import seed_default_feature_flags
from ..models import FeatureFlag, ModuleSetting, ModuleSettingUpdate, utc_now


DEFAULT_MODULES = [
    ("planner", True, "complete", "Planner and schedule generation."),
    ("tasks", True, "complete", "Tasks and action planning used by the Planner."),
    ("reminders", False, "disabled", "Legacy standalone reminders are disabled in the simplified app."),
    ("calendar", False, "disabled", "Legacy Google Calendar integration is disabled; the Planner calendar remains active."),
    ("meals", False, "disabled", "Legacy recipes, meal plans, grocery lists, and pantry are disabled."),
    ("housework", False, "disabled", "Legacy rooms, cleaning jobs, supplies, and local photos are disabled."),
    ("finance", False, "disabled", "Legacy manual finance tracking and file imports are disabled."),
    ("fitness", True, "partial", "Runs, lifts, templates, and activity logs."),
    ("backups", False, "disabled", "Legacy backup/restore UI is disabled in the simplified app."),
]

LEGACY_DISABLED_MODULES = {"reminders", "calendar", "meals", "housework", "finance", "backups"}

MODULE_FLAG_KEYS = {
    "reminders": ["reminders_enabled"],
    "calendar": ["calendar.google_sync", "google_calendar_sync_enabled", "google_busy_import_enabled"],
    "meals": ["meals_enabled", "recipe_url_import_enabled", "meal_plan_generation_enabled"],
    "housework": ["housework_enabled", "housework_photo_upload_enabled"],
    "finance": ["finance_enabled", "finance_imports_enabled", "finance_file_watcher_enabled"],
    "fitness": ["fitness_enabled", "running_enabled", "lifting_enabled", "fitness_plan_generation_enabled"],
}


def seed_default_modules(session: Session) -> list[ModuleSetting]:
    seed_default_feature_flags(session)
    for module_key, enabled, setup_status, notes in DEFAULT_MODULES:
        existing = session.exec(select(ModuleSetting).where(ModuleSetting.module_key == module_key).order_by(ModuleSetting.id)).first()
        if existing is None:
            session.add(ModuleSetting(module_key=module_key, enabled=enabled, setup_status=setup_status, setup_notes=notes))
        elif module_key in LEGACY_DISABLED_MODULES and existing.enabled:
            existing.enabled = False
            existing.setup_status = "disabled"
            existing.setup_notes = notes
            existing.updated_at = utc_now()
            sync_feature_flags_for_module(session, module_key, False)
            session.add(existing)
    session.commit()
    return list_modules(session)


def list_modules(session: Session) -> list[ModuleSetting]:
    seed_default_modules_without_commit_loop(session)
    return list(session.exec(select(ModuleSetting).order_by(ModuleSetting.module_key)).all())


def seed_default_modules_without_commit_loop(session: Session) -> None:
    for module_key, enabled, setup_status, notes in DEFAULT_MODULES:
        existing = session.exec(select(ModuleSetting).where(ModuleSetting.module_key == module_key)).first()
        if existing is None:
            session.add(ModuleSetting(module_key=module_key, enabled=enabled, setup_status=setup_status, setup_notes=notes))
        elif module_key in LEGACY_DISABLED_MODULES and existing.enabled:
            existing.enabled = False
            existing.setup_status = "disabled"
            existing.setup_notes = notes
            existing.updated_at = utc_now()
            sync_feature_flags_for_module(session, module_key, False)
            session.add(existing)
    session.commit()


def module_enabled(session: Session, module_key: str, *, default: bool = True) -> bool:
    module = session.exec(select(ModuleSetting).where(ModuleSetting.module_key == module_key)).first()
    return module.enabled if module is not None else default


def sync_feature_flags_for_module(session: Session, module_key: str, enabled: bool) -> None:
    for flag_key in MODULE_FLAG_KEYS.get(module_key, []):
        flag = session.exec(select(FeatureFlag).where(FeatureFlag.key == flag_key)).first()
        if flag is None:
            flag = FeatureFlag(key=flag_key, enabled=enabled, description=f"Synced from module setting: {module_key}")
        else:
            flag.enabled = enabled
            flag.updated_at = utc_now()
        session.add(flag)


def update_module(session: Session, module: ModuleSetting, update: ModuleSettingUpdate) -> ModuleSetting:
    before = module.model_dump()
    data = update.model_dump(exclude_unset=True)
    if module.module_key in LEGACY_DISABLED_MODULES:
        data["enabled"] = False
        data["setup_status"] = "disabled"
        data["setup_notes"] = next((notes for key, _enabled, _status, notes in DEFAULT_MODULES if key == module.module_key), module.setup_notes)
    for key, value in data.items():
        setattr(module, key, value)
    if "enabled" in data:
        if module.enabled and module.setup_status == "disabled":
            module.setup_status = "partial"
        if not module.enabled:
            module.setup_status = "disabled"
        sync_feature_flags_for_module(session, module.module_key, module.enabled)
    module.updated_at = utc_now()
    session.add(module)
    session.commit()
    session.refresh(module)
    record_audit_log(session, actor="user", module="settings", action="update_module_setting", object_type="module_setting", object_id=module.id, before=before, after=module.model_dump())
    return module
