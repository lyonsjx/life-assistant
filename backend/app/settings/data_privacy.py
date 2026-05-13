from __future__ import annotations

import json
from pathlib import Path

from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..core.backups import backup_folder_for, database_path_for_session
from ..core.file_manifest import APP_STORAGE_ROOT, safe_storage_folders, sha256_file
from ..finance_imports.import_service import get_import_settings
from ..models import (
    AppSetting,
    BackupSettings,
    CalendarIntegration,
    DataSummary,
    ModuleSetting,
    OnboardingState,
    OnboardingStepStatus,
    SettingsExportResult,
    UserProfile,
    utc_now,
)


def get_data_summary(session: Session) -> DataSummary:
    database_path = database_path_for_session(session)
    backup_folder = backup_folder_for(session=session)
    finance_settings = get_import_settings(session)
    calendar = session.exec(select(CalendarIntegration).where(CalendarIntegration.provider == "google")).first()
    module_counts = {
        "settings": len(list(session.exec(select(AppSetting)).all())),
        "modules": len(list(session.exec(select(ModuleSetting)).all())),
        "onboarding_steps": len(list(session.exec(select(OnboardingStepStatus)).all())),
    }
    return DataSummary(
        database_path=str(database_path) if database_path else None,
        backup_folder=str(backup_folder),
        finance_import_folder=finance_settings.default_watch_folder,
        housework_photo_folder=str(APP_STORAGE_ROOT / "housework" / "photos"),
        local_storage_folders=[{"path": str(folder), "exists": folder.exists()} for folder in safe_storage_folders()],
        external_integrations={"google_calendar": calendar.status if calendar else "disconnected"},
        module_counts=module_counts,
    )


def export_settings(session: Session) -> SettingsExportResult:
    backup_folder = backup_folder_for(session=session)
    backup_folder.mkdir(parents=True, exist_ok=True)
    target = backup_folder / f"life-assistant-settings-{utc_now().strftime('%Y-%m-%d-%H%M%S')}.json"
    payload = {
        "exported_at": utc_now().isoformat(),
        "profile": [row.model_dump(mode="json") for row in session.exec(select(UserProfile)).all()],
        "app_settings": [row.model_dump(mode="json") for row in session.exec(select(AppSetting)).all()],
        "module_settings": [row.model_dump(mode="json") for row in session.exec(select(ModuleSetting)).all()],
        "onboarding": [row.model_dump(mode="json") for row in session.exec(select(OnboardingState)).all()],
        "onboarding_steps": [row.model_dump(mode="json") for row in session.exec(select(OnboardingStepStatus)).all()],
        "backup_settings": [row.model_dump(mode="json") for row in session.exec(select(BackupSettings)).all()],
    }
    target.write_text(json.dumps(payload, indent=2, sort_keys=True, default=str))
    checksum = sha256_file(target)
    record_audit_log(session, actor="user", module="settings", action="export_settings", object_type="settings_export", object_id=0, after={"file_path": str(target), "checksum_sha256": checksum})
    return SettingsExportResult(file_path=str(target), checksum_sha256=checksum, exported_keys=list(payload.keys()))


def safe_reset_module(session: Session, module_key: str, confirm: bool) -> dict:
    if not confirm:
        return {"status": "cancelled", "message": "Module reset requires explicit confirmation."}
    module = session.exec(select(ModuleSetting).where(ModuleSetting.module_key == module_key)).first()
    if module is not None:
        before = module.model_dump()
        module.enabled = False
        module.setup_status = "disabled"
        session.add(module)
        session.commit()
        record_audit_log(session, actor="user", module="settings", action="reset_module_requested", object_type="module_setting", object_id=module.id, before=before, after=module.model_dump())
    return {"status": "disabled", "message": "Module access was disabled. Existing data was not deleted."}


def reset_demo_data(_: Session) -> dict:
    return {"status": "skipped", "message": "No destructive demo-data reset is implemented for this local-first app."}
