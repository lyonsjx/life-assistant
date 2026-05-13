from __future__ import annotations

from sqlmodel import Session, select

from ..models import InsightRule, InsightRuleCreate, InsightRuleUpdate, utc_now
from ..core.audit_log import record_audit_log


DEFAULT_INSIGHT_RULES: list[InsightRuleCreate] = [
    InsightRuleCreate(key="low_sleep_hard_workout", name="Low sleep with hard workout", source_module="garmin", severity="high", cooldown_days=1, description="Warn when a hard workout is planned after short sleep."),
    InsightRuleCreate(key="low_readiness_hard_workout", name="Low readiness with hard workout", source_module="garmin", severity="medium", cooldown_days=1, description="Warn when Garmin readiness is low and a hard workout is planned."),
    InsightRuleCreate(key="low_body_battery_high_load", name="Low Body Battery with high schedule load", source_module="cross_module", severity="medium", cooldown_days=1),
    InsightRuleCreate(key="high_stress_hard_workout", name="High stress with hard workout", source_module="garmin", severity="medium", cooldown_days=1),
    InsightRuleCreate(key="vo2_max_trend", name="VO2 max trend", source_module="garmin", severity="info", cooldown_days=3),
    InsightRuleCreate(key="daily_steps_low_trend", name="Low daily steps trend", source_module="garmin", severity="low", cooldown_days=2),
    InsightRuleCreate(key="weekly_steps_achievement", name="Weekly steps achievement", source_module="garmin", severity="info", cooldown_days=7),
    InsightRuleCreate(key="workout_skips", name="Repeated skipped workouts", source_module="fitness", severity="medium", cooldown_days=3),
    InsightRuleCreate(key="mileage_ramp", name="Mileage ramp check", source_module="fitness", severity="medium", cooldown_days=7),
    InsightRuleCreate(key="missing_next_meal_plan", name="Missing next meal plan", source_module="meals", severity="medium", cooldown_days=2),
    InsightRuleCreate(key="meal_plan_without_grocery_list", name="Meal plan without grocery list", source_module="meals", severity="medium", cooldown_days=2),
    InsightRuleCreate(key="grocery_list_without_trip", name="Grocery list without shopping trip", source_module="meals", severity="low", cooldown_days=2),
    InsightRuleCreate(key="low_pantry_staples", name="Low pantry staples", source_module="meals", severity="low", cooldown_days=2),
    InsightRuleCreate(key="recipe_site_import_failed", name="Recipe site import failed", source_module="meals", severity="medium", cooldown_days=1),
    InsightRuleCreate(key="imported_recipe_missing_ingredients", name="Imported recipe missing ingredients", source_module="meals", severity="low", cooldown_days=3),
    InsightRuleCreate(key="stale_finance_import", name="Stale finance import", source_module="finance", severity="high", cooldown_days=2),
    InsightRuleCreate(key="failed_finance_imports", name="Failed finance imports", source_module="finance", severity="high", cooldown_days=1),
    InsightRuleCreate(key="old_transactions_needing_review", name="Old finance rows needing review", source_module="finance", severity="medium", cooldown_days=2),
    InsightRuleCreate(key="housework_overdue", name="Overdue housework", source_module="housework", severity="medium", cooldown_days=2),
    InsightRuleCreate(key="housework_skipped_chunks", name="Skipped housework piling up", source_module="housework", severity="low", cooldown_days=2),
    InsightRuleCreate(key="schedule_overload", name="Schedule overload", source_module="planner", severity="high", cooldown_days=1),
    InsightRuleCreate(key="pending_requests_due_soon", name="Pending schedule requests due soon", source_module="planner", severity="medium", cooldown_days=1),
    InsightRuleCreate(key="critical_conflicts_open", name="Critical schedule conflicts open", source_module="planner", severity="critical", cooldown_days=1),
    InsightRuleCreate(key="backup_stale", name="No recent backup", source_module="system", severity="high", cooldown_days=1),
    InsightRuleCreate(key="calendar_sync_stale", name="Google Calendar sync stale", source_module="system", severity="medium", cooldown_days=2),
    InsightRuleCreate(key="garmin_sync_stale", name="Garmin sync stale", source_module="system", severity="low", cooldown_days=2),
    InsightRuleCreate(key="weekly_reset_readiness", name="Weekly reset readiness", source_module="cross_module", severity="medium", cooldown_days=2),
]


def seed_default_insight_rules(session: Session) -> None:
    for rule in DEFAULT_INSIGHT_RULES:
        existing = session.exec(select(InsightRule).where(InsightRule.key == rule.key)).first()
        if existing is None:
            session.add(InsightRule.model_validate(rule))
        elif existing.description is None and rule.description:
            existing.description = rule.description
            session.add(existing)
    session.commit()


def update_insight_rule(session: Session, rule: InsightRule, update: InsightRuleUpdate) -> InsightRule:
    before = rule.model_dump()
    for key, value in update.model_dump(exclude_unset=True).items():
        setattr(rule, key, value)
    rule.updated_at = utc_now()
    session.add(rule)
    session.commit()
    session.refresh(rule)
    record_audit_log(session, actor="user", module="insights", action="update_insight_rule", object_type="insight_rule", object_id=rule.id, before=before, after=rule.model_dump())
    return rule
