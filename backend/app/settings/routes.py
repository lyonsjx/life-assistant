from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlmodel import Session, select

from ..calendar_integrations.google_oauth import get_google_oauth_config
from ..core.backups import get_backup_settings
from ..core.feature_flags import seed_default_feature_flags
from ..database import get_session
from ..finance_imports.file_utils import ensure_import_folders
from ..finance_imports.import_service import get_import_settings
from ..fitness.seed import seed_default_fitness_data
from ..housework.seed import seed_default_housework_data
from ..meals.seed import seed_default_meals_data
from ..models import (
    AppSetting,
    AppSettingCreate,
    AppSettingRead,
    AppSettingUpdate,
    BackupSettingsRead,
    CategoryLoadLimit,
    CategoryLoadLimitRead,
    DataSummary,
    EnergyProfile,
    EnergyProfileRead,
    ModuleSetting,
    ModuleSettingRead,
    ModuleSettingUpdate,
    OnboardingState,
    OnboardingStateRead,
    OnboardingStepStatusRead,
    OnboardingStepUpdate,
    ResetModuleRequest,
    ScheduleAnchor,
    ScheduleAnchorCreate,
    ScheduleAnchorRead,
    ScheduleAnchorUpdate,
    ScheduleTemplate,
    SettingsExportResult,
    SetupStatusSummary,
    UserProfile,
    UserProfileRead,
    UserProfileUpdate,
)
from ..reminders.rules import seed_default_reminder_rules
from ..scheduling.energy_profiles import seed_default_energy_profiles
from ..scheduling.load_limits import seed_default_load_limits
from .app_settings import bulk_update_settings, create_or_update_setting, get_setting, list_settings, update_setting
from .data_privacy import export_settings, get_data_summary, reset_demo_data, safe_reset_module
from .modules import list_modules, seed_default_modules, update_module
from .onboarding import complete_onboarding, complete_step, get_or_create_onboarding_state, list_steps, reset_onboarding, skip_step, start_onboarding
from .schedule_anchors import create_anchor, generate_schedule_templates_from_anchors, list_anchors, seed_default_schedule_anchors, update_anchor
from .setup_checks import run_setup_checks
from .user_profile import get_or_create_profile, update_profile


router = APIRouter(prefix="/settings", tags=["settings"])


def module_or_404(session: Session, module_key: str) -> ModuleSetting:
    module = session.exec(select(ModuleSetting).where(ModuleSetting.module_key == module_key)).first()
    if module is None:
        raise HTTPException(status_code=404, detail="Module setting not found")
    return module


def anchor_or_404(session: Session, anchor_id: int) -> ScheduleAnchor:
    anchor = session.get(ScheduleAnchor, anchor_id)
    if anchor is None:
        raise HTTPException(status_code=404, detail="Schedule anchor not found")
    return anchor


@router.get("", response_model=list[AppSettingRead])
def settings(category: str | None = None, session: Session = Depends(get_session)) -> list[AppSetting]:
    return list_settings(session, category)


@router.post("/bulk", response_model=list[AppSettingRead])
def bulk_settings(settings_payload: list[AppSettingCreate], session: Session = Depends(get_session)) -> list[AppSetting]:
    return bulk_update_settings(session, settings_payload)


@router.get("/profile", response_model=UserProfileRead)
def profile(session: Session = Depends(get_session)) -> UserProfile:
    return get_or_create_profile(session)


@router.patch("/profile", response_model=UserProfileRead)
def patch_profile(update: UserProfileUpdate, session: Session = Depends(get_session)) -> UserProfile:
    return update_profile(session, update)


@router.get("/modules", response_model=list[ModuleSettingRead])
def modules(session: Session = Depends(get_session)) -> list[ModuleSetting]:
    return list_modules(session)


@router.post("/modules/seed-defaults", response_model=list[ModuleSettingRead])
def seed_modules(session: Session = Depends(get_session)) -> list[ModuleSetting]:
    return seed_default_modules(session)


@router.patch("/modules/{module_key}", response_model=ModuleSettingRead)
def patch_module(module_key: str, update: ModuleSettingUpdate, session: Session = Depends(get_session)) -> ModuleSetting:
    seed_default_modules(session)
    return update_module(session, module_or_404(session, module_key), update)


@router.get("/onboarding")
def onboarding(session: Session = Depends(get_session)) -> dict:
    return {"state": get_or_create_onboarding_state(session), "steps": list_steps(session)}


@router.post("/onboarding/start", response_model=OnboardingStateRead)
def onboarding_start(session: Session = Depends(get_session)) -> OnboardingState:
    return start_onboarding(session)


@router.post("/onboarding/complete-step", response_model=OnboardingStateRead)
def onboarding_complete_step(payload: OnboardingStepUpdate, session: Session = Depends(get_session)) -> OnboardingState:
    return complete_step(session, payload)


@router.post("/onboarding/skip-step", response_model=OnboardingStateRead)
def onboarding_skip_step(payload: OnboardingStepUpdate, session: Session = Depends(get_session)) -> OnboardingState:
    return skip_step(session, payload)


@router.post("/onboarding/complete", response_model=OnboardingStateRead)
def onboarding_complete(session: Session = Depends(get_session)) -> OnboardingState:
    return complete_onboarding(session)


@router.post("/onboarding/reset", response_model=OnboardingStateRead)
def onboarding_reset(session: Session = Depends(get_session)) -> OnboardingState:
    return reset_onboarding(session)


@router.get("/onboarding/status", response_model=SetupStatusSummary)
def onboarding_status(session: Session = Depends(get_session)) -> SetupStatusSummary:
    return run_setup_checks(session, create_reviews=False)


@router.get("/schedule-anchors", response_model=list[ScheduleAnchorRead])
def schedule_anchors(session: Session = Depends(get_session)) -> list[ScheduleAnchor]:
    return list_anchors(session)


@router.post("/schedule-anchors", response_model=ScheduleAnchorRead, status_code=status.HTTP_201_CREATED)
def create_schedule_anchor(payload: ScheduleAnchorCreate, session: Session = Depends(get_session)) -> ScheduleAnchor:
    return create_anchor(session, payload)


@router.patch("/schedule-anchors/{anchor_id}", response_model=ScheduleAnchorRead)
def patch_schedule_anchor(anchor_id: int, update: ScheduleAnchorUpdate, session: Session = Depends(get_session)) -> ScheduleAnchor:
    return update_anchor(session, anchor_or_404(session, anchor_id), update)


@router.delete("/schedule-anchors/{anchor_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_schedule_anchor(anchor_id: int, session: Session = Depends(get_session)) -> Response:
    anchor = anchor_or_404(session, anchor_id)
    session.delete(anchor)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/schedule-anchors/seed-defaults", response_model=list[ScheduleAnchorRead])
def seed_schedule_anchors(session: Session = Depends(get_session)) -> list[ScheduleAnchor]:
    return seed_default_schedule_anchors(session)


@router.post("/schedule-anchors/generate-time-blocks", response_model=list[dict])
def generate_anchor_templates(session: Session = Depends(get_session)) -> list[dict]:
    templates: list[ScheduleTemplate] = generate_schedule_templates_from_anchors(session)
    return [template.model_dump(mode="json") for template in templates]


@router.get("/setup-checks", response_model=SetupStatusSummary)
def setup_checks(session: Session = Depends(get_session)) -> SetupStatusSummary:
    return run_setup_checks(session, create_reviews=False)


@router.post("/setup-checks/run", response_model=SetupStatusSummary)
def run_checks(session: Session = Depends(get_session)) -> SetupStatusSummary:
    return run_setup_checks(session, create_reviews=True)


@router.get("/data-summary", response_model=DataSummary)
def data_summary(session: Session = Depends(get_session)) -> DataSummary:
    return get_data_summary(session)


@router.post("/export-settings", response_model=SettingsExportResult)
def export_settings_endpoint(session: Session = Depends(get_session)) -> SettingsExportResult:
    return export_settings(session)


@router.post("/reset-module")
def reset_module(payload: ResetModuleRequest, session: Session = Depends(get_session)) -> dict:
    return safe_reset_module(session, payload.module_key, payload.confirm)


@router.post("/reset-demo-data")
def reset_demo_data_endpoint(session: Session = Depends(get_session)) -> dict:
    return reset_demo_data(session)


@router.post("/seed-defaults")
def seed_all_defaults(session: Session = Depends(get_session)) -> dict:
    get_or_create_profile(session)
    seed_default_modules(session)
    seed_default_schedule_anchors(session)
    seed_default_energy_profiles(session)
    seed_default_load_limits(session)
    seed_default_reminder_rules(session)
    get_backup_settings(session)
    finance_settings = get_import_settings(session)
    ensure_import_folders(finance_settings.default_watch_folder)
    seed_default_meals_data(session)
    seed_default_housework_data(session)
    seed_default_fitness_data(session)
    seed_default_feature_flags(session)
    return {"status": "seeded"}


@router.get("/planner")
def planner_settings(session: Session = Depends(get_session)) -> dict:
    return {
        "energy_profiles": [item.model_dump(mode="json") for item in session.exec(select(EnergyProfile)).all()],
        "load_limits": [item.model_dump(mode="json") for item in session.exec(select(CategoryLoadLimit)).all()],
        "schedule_anchors": [item.model_dump(mode="json") for item in list_anchors(session)],
    }


@router.get("/energy-profile", response_model=list[EnergyProfileRead])
def energy_profile_settings(session: Session = Depends(get_session)) -> list[EnergyProfile]:
    return list(session.exec(select(EnergyProfile).order_by(EnergyProfile.day_of_week, EnergyProfile.start_time)).all())


@router.post("/energy-profile/seed-defaults", response_model=list[EnergyProfileRead])
def seed_energy_profile_settings(session: Session = Depends(get_session)) -> list[EnergyProfile]:
    seed_default_energy_profiles(session)
    return list(session.exec(select(EnergyProfile).order_by(EnergyProfile.day_of_week, EnergyProfile.start_time)).all())


@router.get("/category-load-limits", response_model=list[CategoryLoadLimitRead])
def category_load_limit_settings(session: Session = Depends(get_session)) -> list[CategoryLoadLimit]:
    return list(session.exec(select(CategoryLoadLimit).order_by(CategoryLoadLimit.category)).all())


@router.post("/category-load-limits/seed-defaults", response_model=list[CategoryLoadLimitRead])
def seed_category_load_limit_settings(session: Session = Depends(get_session)) -> list[CategoryLoadLimit]:
    seed_default_load_limits(session)
    return list(session.exec(select(CategoryLoadLimit).order_by(CategoryLoadLimit.category)).all())


@router.get("/backups", response_model=BackupSettingsRead)
def backup_setting_summary(session: Session = Depends(get_session)):
    return get_backup_settings(session)


@router.get("/calendar")
def calendar_setting_summary() -> dict:
    return {"configured": get_google_oauth_config().configured}


@router.get("/{key}", response_model=AppSettingRead)
def setting_by_key(key: str, session: Session = Depends(get_session)) -> AppSetting:
    setting = get_setting(session, key)
    if setting is None:
        raise HTTPException(status_code=404, detail="Setting not found")
    return setting


@router.patch("/{key}", response_model=AppSettingRead)
def patch_setting(key: str, update: AppSettingUpdate, session: Session = Depends(get_session)) -> AppSetting:
    setting = get_setting(session, key)
    if setting is None:
        raise HTTPException(status_code=404, detail="Setting not found")
    return update_setting(session, setting, update)


@router.post("", response_model=AppSettingRead, status_code=status.HTTP_201_CREATED)
def create_setting(payload: AppSettingCreate, session: Session = Depends(get_session)) -> AppSetting:
    return create_or_update_setting(session, payload)
