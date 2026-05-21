from __future__ import annotations

from sqlmodel import Session, select

from ..models import FeatureFlag, FeatureFlagCreate, FeatureFlagUpdate, utc_now
from .audit_log import record_audit_log


DEFAULT_FEATURE_FLAGS: list[FeatureFlagCreate] = [
    FeatureFlagCreate(key="finance.imports", enabled=True, description="Enable local finance file import workflows."),
    FeatureFlagCreate(key="finance_enabled", enabled=True, description="Enable the Finance module."),
    FeatureFlagCreate(key="finance_imports_enabled", enabled=True, description="Enable local finance file import workflows."),
    FeatureFlagCreate(key="amex_pdf_import_enabled", enabled=True, description="Enable American Express PDF import review workflows."),
    FeatureFlagCreate(key="finance_file_watcher_enabled", enabled=True, description="Enable the local finance import folder watcher."),
    FeatureFlagCreate(key="meals.recipe_imports", enabled=True, description="Enable one-URL recipe imports."),
    FeatureFlagCreate(key="meals_enabled", enabled=True, description="Enable the Meals module."),
    FeatureFlagCreate(key="recipe_url_import_enabled", enabled=True, description="Enable one-URL recipe imports."),
    FeatureFlagCreate(key="recipe_site_import_enabled", enabled=True, description="Enable conservative site-wide recipe discovery from user-provided sites."),
    FeatureFlagCreate(key="recipe_bulk_import_enabled", enabled=True, description="Enable preview/select/import workflows for discovered recipe pages."),
    FeatureFlagCreate(key="recipe_sitemap_discovery_enabled", enabled=True, description="Prefer robots.txt and sitemap recipe discovery over shallow link crawling."),
    FeatureFlagCreate(key="recipe_recommendations_enabled", enabled=True, description="Enable deterministic recipe recommendation scoring."),
    FeatureFlagCreate(key="recipe_feedback_enabled", enabled=True, description="Enable recipe feedback and make-again tracking."),
    FeatureFlagCreate(key="recipe_meal_type_reclassification_enabled", enabled=False, description="Enable admin-triggered deterministic recipe meal-type reclassification."),
    FeatureFlagCreate(key="meal_plan_generation_enabled", enabled=True, description="Enable deterministic meal plan generation."),
    FeatureFlagCreate(key="housework_enabled", enabled=True, description="Enable the Housework module."),
    FeatureFlagCreate(key="housework_photo_upload_enabled", enabled=True, description="Enable local housework photo uploads."),
    FeatureFlagCreate(key="housework_photo_analysis_enabled", enabled=False, description="Enable external housework photo analysis providers when configured."),
    FeatureFlagCreate(key="housework.photo_analysis", enabled=False, description="Enable external photo analysis providers when configured."),
    FeatureFlagCreate(key="fitness_enabled", enabled=True, description="Enable the Fitness module."),
    FeatureFlagCreate(key="running_enabled", enabled=True, description="Enable running workouts and logs."),
    FeatureFlagCreate(key="lifting_enabled", enabled=True, description="Enable lifting workouts, templates, and logs."),
    FeatureFlagCreate(key="fitness_plan_generation_enabled", enabled=True, description="Enable deterministic fitness plan generation."),
    FeatureFlagCreate(key="garmin_import_enabled", enabled=False, description="Legacy Garmin import hook; disabled by default."),
    FeatureFlagCreate(key="garmin_connect_import_enabled", enabled=False, description="Enable optional Garmin Connect imports through python-garminconnect."),
    FeatureFlagCreate(key="garmin_sync_activities_enabled", enabled=True, description="Allow Garmin activity sync when Garmin imports are enabled."),
    FeatureFlagCreate(key="garmin_sync_daily_steps_enabled", enabled=True, description="Allow Garmin daily step sync when Garmin imports are enabled."),
    FeatureFlagCreate(key="garmin_sync_sleep_enabled", enabled=True, description="Allow Garmin sleep sync when Garmin imports are enabled."),
    FeatureFlagCreate(key="garmin_sync_daily_health_enabled", enabled=True, description="Allow Garmin daily health sync when Garmin imports are enabled."),
    FeatureFlagCreate(key="garmin_sync_recovery_enabled", enabled=True, description="Allow Garmin recovery/readiness sync when Garmin imports are enabled."),
    FeatureFlagCreate(key="garmin_sync_hrv_enabled", enabled=True, description="Allow Garmin HRV sync when Garmin imports are enabled."),
    FeatureFlagCreate(key="garmin_sync_body_battery_enabled", enabled=True, description="Allow Garmin Body Battery sync when Garmin imports are enabled."),
    FeatureFlagCreate(key="garmin_sync_stress_enabled", enabled=True, description="Allow Garmin stress sync when Garmin imports are enabled."),
    FeatureFlagCreate(key="garmin_sync_body_enabled", enabled=True, description="Allow Garmin body metric sync when Garmin imports are enabled."),
    FeatureFlagCreate(key="garmin_sync_vo2max_enabled", enabled=True, description="Allow Garmin VO2 max sync when Garmin imports are enabled."),
    FeatureFlagCreate(key="reminders_enabled", enabled=True, description="Enable local in-app reminders."),
    FeatureFlagCreate(key="daily_digest_enabled", enabled=True, description="Enable deterministic daily reminder digests."),
    FeatureFlagCreate(key="weekly_digest_enabled", enabled=True, description="Enable deterministic weekly reminder digests."),
    FeatureFlagCreate(key="external_notifications_enabled", enabled=False, description="Future push/email/SMS notification providers; disabled by default."),
    FeatureFlagCreate(key="calendar.google_sync", enabled=True, description="Enable one-way Google Calendar sync."),
    FeatureFlagCreate(key="google_calendar_sync_enabled", enabled=True, description="Enable one-way Google Calendar sync."),
    FeatureFlagCreate(key="google_busy_import_enabled", enabled=True, description="Enable read-only Google busy event import for conflict detection."),
    FeatureFlagCreate(key="insights_enabled", enabled=True, description="Enable deterministic rule-based insights."),
    FeatureFlagCreate(key="fitness_insights_enabled", enabled=True, description="Enable fitness insights."),
    FeatureFlagCreate(key="garmin_insights_enabled", enabled=True, description="Enable Garmin-based insights."),
    FeatureFlagCreate(key="meals_insights_enabled", enabled=True, description="Enable meal planning insights."),
    FeatureFlagCreate(key="finance_insights_enabled", enabled=True, description="Enable finance insights."),
    FeatureFlagCreate(key="housework_insights_enabled", enabled=True, description="Enable housework insights."),
    FeatureFlagCreate(key="planner_insights_enabled", enabled=True, description="Enable planner load insights."),
    FeatureFlagCreate(key="system_insights_enabled", enabled=True, description="Enable system health insights."),
    FeatureFlagCreate(key="ai_insights_enabled", enabled=False, description="Enable optional OpenAI-backed cross-module insights."),
    FeatureFlagCreate(key="command_palette_enabled", enabled=True, description="Enable the local deterministic command palette."),
    FeatureFlagCreate(key="assistant_console_enabled", enabled=True, description="Enable the guarded Assistant Console."),
    FeatureFlagCreate(key="ai_assistant_enabled", enabled=True, description="Enable optional OpenAI-backed assistant responses."),
    FeatureFlagCreate(key="assistant_write_actions_enabled", enabled=False, description="Allow assistant proposals to be approved and applied."),
    FeatureFlagCreate(key="assistant_debug_mode_enabled", enabled=False, description="Show assistant context preview and extra debug details."),
    FeatureFlagCreate(key="pwa_enabled", enabled=True, description="Enable installable PWA metadata and app shell behavior."),
    FeatureFlagCreate(key="mobile_layout_enabled", enabled=True, description="Enable mobile-first navigation and layout polish."),
    FeatureFlagCreate(key="offline_shell_enabled", enabled=True, description="Enable the frontend offline shell service worker."),
    FeatureFlagCreate(key="install_prompt_enabled", enabled=True, description="Show install prompt UI when the browser supports it."),
    FeatureFlagCreate(key="auth_enabled", enabled=True, description="Enable single-user authentication when a password is configured."),
    FeatureFlagCreate(key="local_network_access_enabled", enabled=False, description="Allow explicit trusted local-network access after authentication is configured."),
    FeatureFlagCreate(key="trusted_device_sessions_enabled", enabled=True, description="Allow longer refresh sessions for trusted devices."),
    FeatureFlagCreate(key="security_hardening_enabled", enabled=True, description="Enable local security headers, route protection, and CORS hardening."),
]


def seed_default_feature_flags(session: Session) -> None:
    for flag in DEFAULT_FEATURE_FLAGS:
        existing_flags = list(session.exec(select(FeatureFlag).where(FeatureFlag.key == flag.key).order_by(FeatureFlag.id)).all())
        if not existing_flags:
            session.add(FeatureFlag.model_validate(flag))
            continue
        existing = existing_flags[0]
        if existing.description is None:
            existing.description = flag.description
            session.add(existing)
        for duplicate in existing_flags[1:]:
            session.delete(duplicate)
    session.commit()


def is_feature_enabled(session: Session, key: str, *, default: bool = True) -> bool:
    flag = session.exec(select(FeatureFlag).where(FeatureFlag.key == key)).first()
    return flag.enabled if flag is not None else default


def update_feature_flag(session: Session, flag: FeatureFlag, update: FeatureFlagUpdate) -> FeatureFlag:
    before = flag.model_dump()
    for key, value in update.model_dump(exclude_unset=True).items():
        setattr(flag, key, value)
    flag.updated_at = utc_now()
    session.add(flag)
    session.commit()
    session.refresh(flag)
    record_audit_log(
        session,
        actor="user",
        module="core",
        action="update_feature_flag",
        object_type="feature_flag",
        object_id=flag.id,
        before=before,
        after=flag.model_dump(),
    )
    return flag
