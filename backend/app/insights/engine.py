from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
import json
from typing import Any, Callable

from sqlmodel import Session, select

from ..core.action_items import create_action_item_from_module
from ..core.audit_log import record_audit_log
from ..core.feature_flags import is_feature_enabled
from ..core.review_queue import create_review_item, resolve_review_item
from ..core.system_log import record_system_log
from ..fitness.metrics import miles_for, week_start_for
from ..models import (
    ActionItem,
    BackupRun,
    Bill,
    CalendarIntegration,
    CleaningJob,
    CleaningJobChunk,
    FeatureFlag,
    FinanceImportRun,
    FinancialAccount,
    GarminBodyBatteryMetric,
    GarminDailyHealthMetric,
    GarminDailyStepMetric,
    GarminIntegration,
    GarminRecoveryMetric,
    GarminSleepMetric,
    GarminStressMetric,
    GarminVO2MaxMetric,
    GroceryList,
    GroceryListItem,
    HouseworkSupply,
    ImportedTransactionRaw,
    Insight,
    InsightRead,
    InsightRule,
    InsightRun,
    LiftingWorkout,
    MealPlanEntry,
    MealPlan,
    PantryItem,
    Recipe,
    RecipeIngredient,
    RecipeSiteImportRun,
    ReviewItem,
    RunLog,
    RunningWorkout,
    ScheduleConflict,
    ScheduleConflictCreate,
    ScheduleRequest,
    StatementTransactionRaw,
    TimeBlock,
    utc_now,
)
from ..scheduling.conflict_detection import create_or_keep_conflict
from .rules import seed_default_insight_rules


SEVERITY_WEIGHT = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
MODULE_FLAG_BY_SOURCE = {
    "fitness": "fitness_insights_enabled",
    "garmin": "garmin_insights_enabled",
    "meals": "meals_insights_enabled",
    "finance": "finance_insights_enabled",
    "housework": "housework_insights_enabled",
    "planner": "planner_insights_enabled",
    "system": "system_insights_enabled",
    "cross_module": "insights_enabled",
}


@dataclass
class InsightPayload:
    rule_key: str
    title: str
    description: str
    insight_type: str
    source_module: str
    severity: str = "info"
    related_object_id: int | None = None
    action_label: str | None = None
    action_url: str | None = None
    confidence_score: float = 0.8
    data_start_date: date | None = None
    data_end_date: date | None = None
    context: dict[str, Any] = field(default_factory=dict)
    create_review: bool = False
    create_conflict: bool = False
    conflict_type: str = "other"
    conflict_date: date | None = None

    @property
    def identity(self) -> tuple[str, str, int | None]:
        return self.source_module, self.rule_key, self.related_object_id


RuleFunction = Callable[[Session, date, date], list[InsightPayload]]


def _json(value: Any) -> str:
    return json.dumps(value, default=str, sort_keys=True)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _active_rules(session: Session) -> list[InsightRule]:
    seed_default_insight_rules(session)
    rules = list(session.exec(select(InsightRule).where(InsightRule.enabled == True)).all())  # noqa: E712
    return [
        rule
        for rule in rules
        if is_feature_enabled(session, "insights_enabled", default=True)
        and is_feature_enabled(session, MODULE_FLAG_BY_SOURCE.get(rule.source_module, "insights_enabled"), default=True)
    ]


def _rule_map(session: Session) -> dict[str, InsightRule]:
    return {rule.key: rule for rule in _active_rules(session)}


def _hard_runs(session: Session, start: date, end: date) -> list[RunningWorkout]:
    return [
        workout
        for workout in session.exec(select(RunningWorkout).where(RunningWorkout.planned_date >= start, RunningWorkout.planned_date <= end)).all()
        if workout.status in {"planned", "scheduled", "moved"} and (workout.planned_intensity == "hard" or workout.workout_type in {"tempo", "intervals", "race", "long_run"})
    ]


def _fitness_thresholds(session: Session) -> dict[str, float]:
    from ..fitness.garmin.sync import get_fitness_settings

    settings = get_fitness_settings(session)
    return {
        "low_sleep_hours": settings.garmin_low_sleep_threshold_hours,
        "low_readiness": float(settings.garmin_low_readiness_threshold),
        "low_body_battery": float(settings.garmin_low_body_battery_threshold),
        "low_steps": float(settings.garmin_low_steps_warning_threshold),
        "high_steps": float(settings.garmin_high_steps_hard_workout_warning_threshold),
    }


def rule_low_sleep_hard_workout(session: Session, start: date, end: date) -> list[InsightPayload]:
    thresholds = _fitness_thresholds(session)
    payloads: list[InsightPayload] = []
    for workout in _hard_runs(session, start, end):
        sleep = session.exec(select(GarminSleepMetric).where(GarminSleepMetric.sleep_date == workout.planned_date)).first()
        if sleep and sleep.duration_seconds is not None and sleep.duration_seconds < thresholds["low_sleep_hours"] * 3600:
            hours = round(sleep.duration_seconds / 3600, 1)
            payloads.append(
                InsightPayload(
                    rule_key="low_sleep_hard_workout",
                    title=f"Review hard workout after {hours}h sleep",
                    description=f"{workout.title} is planned after a short sleep window. Consider making it easier or moving it if that fits the day.",
                    insight_type="warning",
                    source_module="garmin",
                    severity="high",
                    related_object_id=workout.id,
                    action_label="Open Fitness",
                    action_url="/fitness",
                    data_start_date=workout.planned_date,
                    data_end_date=workout.planned_date,
                    context={"workout": workout.title, "sleep_hours": hours, "threshold_hours": thresholds["low_sleep_hours"]},
                    create_review=True,
                    create_conflict=True,
                    conflict_type="category_limit_exceeded",
                    conflict_date=workout.planned_date,
                )
            )
    return payloads


def rule_low_readiness_hard_workout(session: Session, start: date, end: date) -> list[InsightPayload]:
    thresholds = _fitness_thresholds(session)
    payloads: list[InsightPayload] = []
    for workout in _hard_runs(session, start, end):
        recovery = session.exec(select(GarminRecoveryMetric).where(GarminRecoveryMetric.date == workout.planned_date)).first()
        if recovery and recovery.training_readiness is not None and recovery.training_readiness < thresholds["low_readiness"]:
            payloads.append(
                InsightPayload(
                    rule_key="low_readiness_hard_workout",
                    title="Readiness is low for an intense workout",
                    description=f"Garmin readiness is {recovery.training_readiness} for the day {workout.title} is planned. This is a planning signal, not medical advice.",
                    insight_type="warning",
                    source_module="garmin",
                    severity="medium",
                    related_object_id=workout.id,
                    action_label="Open Fitness",
                    action_url="/fitness",
                    data_start_date=workout.planned_date,
                    data_end_date=workout.planned_date,
                    context={"training_readiness": recovery.training_readiness, "workout": workout.title},
                    create_conflict=True,
                    conflict_type="category_limit_exceeded",
                    conflict_date=workout.planned_date,
                )
            )
    return payloads


def rule_low_body_battery_high_load(session: Session, start: date, end: date) -> list[InsightPayload]:
    thresholds = _fitness_thresholds(session)
    payloads: list[InsightPayload] = []
    current = start
    while current <= end:
        battery = session.exec(select(GarminBodyBatteryMetric).where(GarminBodyBatteryMetric.date == current)).first()
        blocks = list(session.exec(select(TimeBlock).where(TimeBlock.date == current, TimeBlock.status.in_(["scheduled", "planned"]))).all())
        minutes = sum(block.estimated_minutes for block in blocks)
        low_value = battery.body_battery_morning if battery and battery.body_battery_morning is not None else (battery.body_battery_low if battery else None)
        if low_value is not None and low_value < thresholds["low_body_battery"] and minutes >= 480:
            payloads.append(
                InsightPayload(
                    rule_key="low_body_battery_high_load",
                    title="Low Body Battery with a full schedule",
                    description=f"Body Battery is {low_value} and {minutes} minutes are scheduled. Consider protecting buffers around the hardest blocks.",
                    insight_type="warning",
                    source_module="cross_module",
                    severity="medium",
                    related_object_id=None,
                    action_label="Open Planner",
                    action_url="/planner",
                    data_start_date=current,
                    data_end_date=current,
                    context={"body_battery": low_value, "scheduled_minutes": minutes},
                )
            )
        current += timedelta(days=1)
    return payloads


def rule_high_stress_hard_workout(session: Session, start: date, end: date) -> list[InsightPayload]:
    payloads: list[InsightPayload] = []
    for workout in _hard_runs(session, start, end):
        stress = session.exec(select(GarminStressMetric).where(GarminStressMetric.date == workout.planned_date)).first()
        if stress and stress.average_stress is not None and stress.average_stress >= 60:
            payloads.append(
                InsightPayload(
                    rule_key="high_stress_hard_workout",
                    title="Stress is elevated before a hard workout",
                    description=f"Average stress is {round(stress.average_stress, 1)} on a day with {workout.title}. Treat this as context for planning intensity.",
                    insight_type="warning",
                    source_module="garmin",
                    severity="medium",
                    related_object_id=workout.id,
                    action_url="/fitness",
                    data_start_date=workout.planned_date,
                    data_end_date=workout.planned_date,
                    context={"stress": stress.average_stress, "workout": workout.title},
                )
            )
    return payloads


def rule_vo2_max_trend(session: Session, start: date, end: date) -> list[InsightPayload]:
    values = list(session.exec(select(GarminVO2MaxMetric).order_by(GarminVO2MaxMetric.date.desc(), GarminVO2MaxMetric.created_at.desc()).limit(4)).all())
    if len(values) < 2:
        return []
    latest, previous = values[0], values[1]
    change = round(latest.vo2_max - previous.vo2_max, 1)
    if change >= 0.5:
        return [
            InsightPayload(
                rule_key="vo2_max_trend",
                title="VO2 max is trending up",
                description=f"Latest VO2 max is {latest.vo2_max}, up {change} from the previous recorded value.",
                insight_type="achievement",
                source_module="garmin",
                severity="info",
                action_url="/fitness",
                data_start_date=previous.date,
                data_end_date=latest.date,
                context={"latest": latest.vo2_max, "previous": previous.vo2_max, "change": change},
            )
        ]
    if change <= -0.8:
        return [
            InsightPayload(
                rule_key="vo2_max_trend",
                title="VO2 max has dipped recently",
                description=f"Latest VO2 max is {latest.vo2_max}, down {abs(change)} from the previous recorded value. Use this as a prompt to review training load and recovery context.",
                insight_type="trend",
                source_module="garmin",
                severity="medium",
                action_url="/fitness",
                data_start_date=previous.date,
                data_end_date=latest.date,
                context={"latest": latest.vo2_max, "previous": previous.vo2_max, "change": change},
            )
        ]
    return []


def rule_daily_steps_low_trend(session: Session, start: date, end: date) -> list[InsightPayload]:
    threshold = int(_fitness_thresholds(session)["low_steps"])
    rows = list(session.exec(select(GarminDailyStepMetric).order_by(GarminDailyStepMetric.date.desc()).limit(3)).all())
    if len(rows) == 3 and all(row.steps < threshold for row in rows):
        return [
            InsightPayload(
                rule_key="daily_steps_low_trend",
                title="Steps have been low for several days",
                description=f"The last three Garmin step days are below {threshold} steps. A small walk or easier movement block may help keep momentum.",
                insight_type="pattern",
                source_module="garmin",
                severity="low",
                action_label="Create action",
                action_url="/today",
                data_start_date=min(row.date for row in rows),
                data_end_date=max(row.date for row in rows),
                context={"steps": [row.steps for row in rows], "threshold": threshold},
            )
        ]
    return []


def rule_weekly_steps_achievement(session: Session, start: date, end: date) -> list[InsightPayload]:
    rows = list(session.exec(select(GarminDailyStepMetric).where(GarminDailyStepMetric.date >= start, GarminDailyStepMetric.date <= end)).all())
    total = sum(row.steps for row in rows)
    if total >= 70_000:
        return [
            InsightPayload(
                rule_key="weekly_steps_achievement",
                title="Strong walking volume this week",
                description=f"Garmin has {total:,} steps recorded for this week.",
                insight_type="achievement",
                source_module="garmin",
                severity="info",
                data_start_date=start,
                data_end_date=end,
                context={"weekly_steps": total},
            )
        ]
    return []


def rule_workout_skips(session: Session, start: date, end: date) -> list[InsightPayload]:
    skipped_runs = list(session.exec(select(RunningWorkout).where(RunningWorkout.planned_date >= start, RunningWorkout.planned_date <= end, RunningWorkout.status == "skipped")).all())
    skipped_lifts = list(session.exec(select(LiftingWorkout).where(LiftingWorkout.planned_date >= start, LiftingWorkout.planned_date <= end, LiftingWorkout.status == "skipped")).all())
    count = len(skipped_runs) + len(skipped_lifts)
    if count >= 2:
        return [
            InsightPayload(
                rule_key="workout_skips",
                title="Several workouts were skipped",
                description=f"{count} fitness sessions are marked skipped this week. Consider trimming next week's plan slightly before adding more.",
                insight_type="suggestion",
                source_module="fitness",
                severity="medium",
                action_label="Open Fitness",
                action_url="/fitness",
                data_start_date=start,
                data_end_date=end,
                context={"skipped_workouts": count},
            )
        ]
    return []


def rule_mileage_ramp(session: Session, start: date, end: date) -> list[InsightPayload]:
    previous_start = start - timedelta(days=7)
    previous_end = start - timedelta(days=1)
    completed = sum(miles_for(log.distance, log.distance_unit) for log in session.exec(select(RunLog).where(RunLog.date >= previous_start, RunLog.date <= previous_end)).all())
    planned = sum(miles_for(workout.planned_distance or 0, workout.planned_distance_unit) for workout in session.exec(select(RunningWorkout).where(RunningWorkout.planned_date >= start, RunningWorkout.planned_date <= end)).all())
    if completed > 0 and planned > completed * 1.3 and planned - completed >= 5:
        return [
            InsightPayload(
                rule_key="mileage_ramp",
                title="Planned mileage is a big jump",
                description=f"Planned mileage is {round(planned, 1)} mi versus {round(completed, 1)} mi completed last week. Review the ramp before committing.",
                insight_type="warning",
                source_module="fitness",
                severity="medium",
                action_url="/fitness",
                data_start_date=previous_start,
                data_end_date=end,
                context={"previous_completed_miles": completed, "planned_miles": planned},
            )
        ]
    return []


def rule_missing_next_meal_plan(session: Session, start: date, end: date) -> list[InsightPayload]:
    next_start = week_start_for(start) + timedelta(days=7)
    plan = session.exec(select(MealPlan).where(MealPlan.week_start_date == next_start, MealPlan.status.in_(["draft", "active"]))).first()
    if plan is None:
        return [
            InsightPayload(
                rule_key="missing_next_meal_plan",
                title="Next week's meal plan is not set",
                description="A meal plan for next week has not been created yet.",
                insight_type="missing_data",
                source_module="meals",
                severity="medium",
                action_label="Open Meals",
                action_url="/meals",
                data_start_date=next_start,
                data_end_date=next_start + timedelta(days=6),
                create_review=True,
            )
        ]
    return []


def rule_meal_plan_without_grocery_list(session: Session, start: date, end: date) -> list[InsightPayload]:
    payloads: list[InsightPayload] = []
    for plan in session.exec(select(MealPlan).where(MealPlan.status.in_(["draft", "active"]))).all():
        if plan.id is None:
            continue
        grocery = session.exec(select(GroceryList).where(GroceryList.meal_plan_id == plan.id, GroceryList.status.in_(["draft", "active"]))).first()
        entries = list(session.exec(select(MealPlanEntry).where(MealPlanEntry.meal_plan_id == plan.id)).all())
        if grocery is None and entries:
            payloads.append(
                InsightPayload(
                    rule_key="meal_plan_without_grocery_list",
                    title=f"Grocery list missing for {plan.name}",
                    description="A meal plan exists, but no active grocery list is linked to it.",
                    insight_type="missing_data",
                    source_module="meals",
                    severity="medium",
                    related_object_id=plan.id,
                    action_url="/meals",
                    data_start_date=plan.week_start_date,
                    data_end_date=plan.week_start_date + timedelta(days=6),
                    create_review=True,
                )
            )
    return payloads


def rule_grocery_list_without_trip(session: Session, start: date, end: date) -> list[InsightPayload]:
    payloads: list[InsightPayload] = []
    for grocery in session.exec(select(GroceryList).where(GroceryList.status.in_(["draft", "active"]))).all():
        if grocery.id is None:
            continue
        item_count = len(list(session.exec(select(GroceryListItem).where(GroceryListItem.grocery_list_id == grocery.id)).all()))
        if item_count == 0:
            payloads.append(
                InsightPayload(
                    rule_key="grocery_list_without_trip",
                    title="Grocery list is empty",
                    description=f"{grocery.name} exists but has no grocery items yet.",
                    insight_type="reminder",
                    source_module="meals",
                    severity="low",
                    related_object_id=grocery.id,
                    action_url="/meals",
                    context={"grocery_list": grocery.name},
                )
            )
    return payloads


def rule_low_pantry_staples(session: Session, start: date, end: date) -> list[InsightPayload]:
    low = [
        item
        for item in session.exec(select(PantryItem).where(PantryItem.active == True, PantryItem.staple == True)).all()  # noqa: E712
        if item.low_stock_threshold is not None and (item.quantity or 0) <= item.low_stock_threshold
    ]
    if low:
        return [
            InsightPayload(
                rule_key="low_pantry_staples",
                title="Pantry staples are low",
                description=f"{len(low)} pantry staple{'s are' if len(low) != 1 else ' is'} at or below the low-stock threshold.",
                insight_type="reminder",
                source_module="meals",
                severity="low",
                action_url="/meals",
                context={"items": [item.name for item in low[:10]]},
            )
        ]
    return []


def rule_recipe_site_import_failed(session: Session, start: date, end: date) -> list[InsightPayload]:
    failed_runs = list(session.exec(select(RecipeSiteImportRun).where(RecipeSiteImportRun.status.in_(["failed", "needs_review"])).order_by(RecipeSiteImportRun.created_at.desc()).limit(5)).all())
    return [
        InsightPayload(
            rule_key="recipe_site_import_failed",
            title=f"Recipe site import needs review: {run.normalized_domain}",
            description=run.error_message or "A site-wide recipe import could not complete cleanly.",
            insight_type="warning",
            source_module="meals",
            severity="medium",
            related_object_id=run.id,
            action_url="/meals/imports",
            context={"status": run.status, "source_url": run.source_url},
            create_review=True,
        )
        for run in failed_runs
        if run.id is not None
    ]


def rule_imported_recipe_missing_ingredients(session: Session, start: date, end: date) -> list[InsightPayload]:
    payloads: list[InsightPayload] = []
    imported = list(session.exec(select(Recipe).where(Recipe.source_type.in_(["url_import", "site_import"]), Recipe.active == True).order_by(Recipe.created_at.desc()).limit(50)).all())  # noqa: E712
    for recipe in imported:
        if recipe.id is None:
            continue
        ingredients = list(session.exec(select(RecipeIngredient).where(RecipeIngredient.recipe_id == recipe.id).limit(1)).all())
        if not ingredients:
            payloads.append(
                InsightPayload(
                    rule_key="imported_recipe_missing_ingredients",
                    title=f"Imported recipe needs ingredients: {recipe.title}",
                    description="This imported recipe has no ingredient rows, so grocery lists will miss it until it is reviewed.",
                    insight_type="missing_data",
                    source_module="meals",
                    severity="low",
                    related_object_id=recipe.id,
                    action_url="/meals",
                    context={"recipe": recipe.title, "source_url": recipe.source_url},
                )
            )
    return payloads


def rule_stale_finance_import(session: Session, start: date, end: date) -> list[InsightPayload]:
    cutoff = utc_now() - timedelta(days=7)
    expected = ["TD Chequing", "TD Infinite Visa", "TD USD Visa", "American Express"]
    payloads: list[InsightPayload] = []
    accounts = list(session.exec(select(FinancialAccount).where(FinancialAccount.active == True, FinancialAccount.source == "file_import", FinancialAccount.name.in_(expected))).all())  # noqa: E712
    for account in accounts:
        imports = list(session.exec(
            select(FinanceImportRun)
            .where(FinanceImportRun.status.in_(["imported", "imported_with_review"]))
            .order_by(FinanceImportRun.finished_at.desc())
        ).all())
        latest = next((run for run in imports if run.final_account_id == account.id or run.detected_account_id == account.id), None)
        if latest is None or latest.finished_at is None or _aware(latest.finished_at) < cutoff:
            payloads.append(
                InsightPayload(
                    rule_key="stale_finance_import",
                    title=f"{account.name} import is stale",
                    description="No successful import for this account was found in the last 7 days.",
                    insight_type="missing_data",
                    source_module="finance",
                    severity="high",
                    related_object_id=account.id,
                    action_label="Open Finance Inbox",
                    action_url="/finances",
                    create_review=True,
                    context={"account": account.name, "latest_import": latest.finished_at if latest else None},
                )
            )
    return payloads


def rule_failed_finance_imports(session: Session, start: date, end: date) -> list[InsightPayload]:
    failed = list(session.exec(select(FinanceImportRun).where(FinanceImportRun.status == "failed").order_by(FinanceImportRun.started_at.desc())).all())
    if failed:
        return [
            InsightPayload(
                rule_key="failed_finance_imports",
                title="Finance imports need attention",
                description=f"{len(failed)} finance import{'s have' if len(failed) != 1 else ' has'} failed and remain unresolved.",
                insight_type="warning",
                source_module="finance",
                severity="high",
                action_url="/finances",
                create_review=True,
                context={"failed_import_ids": [item.id for item in failed[:10]]},
            )
        ]
    return []


def rule_old_transactions_needing_review(session: Session, start: date, end: date) -> list[InsightPayload]:
    cutoff = utc_now() - timedelta(days=7)
    raws = [row for row in session.exec(select(ImportedTransactionRaw).where(ImportedTransactionRaw.status == "needs_review")).all() if _aware(row.created_at) < cutoff]
    statements = [row for row in session.exec(select(StatementTransactionRaw).where(StatementTransactionRaw.status == "needs_review")).all() if _aware(row.created_at) < cutoff]
    count = len(raws) + len(statements)
    if count:
        return [
            InsightPayload(
                rule_key="old_transactions_needing_review",
                title="Finance review queue is aging",
                description=f"{count} imported transaction row{'s are' if count != 1 else ' is'} older than 7 days and still need review.",
                insight_type="reminder",
                source_module="finance",
                severity="medium",
                action_url="/finances",
                create_review=True,
                context={"old_review_rows": count},
            )
        ]
    return []


def rule_housework_overdue(session: Session, start: date, end: date) -> list[InsightPayload]:
    today = date.today()
    jobs = list(session.exec(select(CleaningJob).where(CleaningJob.due_date != None, CleaningJob.due_date < today, CleaningJob.status.in_(["approved", "scheduled", "suggested"]))).all())  # noqa: E711
    if jobs:
        return [
            InsightPayload(
                rule_key="housework_overdue",
                title="Housework jobs are overdue",
                description=f"{len(jobs)} housework job{'s are' if len(jobs) != 1 else ' is'} past due. Keep this as small chunks rather than one big reset.",
                insight_type="reminder",
                source_module="housework",
                severity="medium",
                action_url="/housework",
                create_review=True,
                context={"jobs": [job.title for job in jobs[:10]]},
            )
        ]
    return []


def rule_housework_skipped_chunks(session: Session, start: date, end: date) -> list[InsightPayload]:
    chunks = list(session.exec(select(CleaningJobChunk).where(CleaningJobChunk.status == "skipped")).all())
    if len(chunks) >= 3:
        return [
            InsightPayload(
                rule_key="housework_skipped_chunks",
                title="Skipped housework chunks are building up",
                description=f"{len(chunks)} housework chunks are currently skipped. Reschedule only a few manageable chunks.",
                insight_type="pattern",
                source_module="housework",
                severity="low",
                action_url="/housework",
                context={"skipped_chunks": len(chunks)},
            )
        ]
    return []


def rule_schedule_overload(session: Session, start: date, end: date) -> list[InsightPayload]:
    payloads: list[InsightPayload] = []
    current = start
    while current <= end:
        blocks = list(session.exec(select(TimeBlock).where(TimeBlock.date == current, TimeBlock.status.in_(["scheduled", "planned"]))).all())
        minutes = sum(block.estimated_minutes for block in blocks)
        if minutes >= 600:
            payloads.append(
                InsightPayload(
                    rule_key="schedule_overload",
                    title=f"{current.isoformat()} looks overpacked",
                    description=f"{minutes} scheduled minutes are planned. Consider moving flexible blocks or protecting recovery buffers.",
                    insight_type="warning",
                    source_module="planner",
                    severity="high",
                    action_url="/planner",
                    data_start_date=current,
                    data_end_date=current,
                    create_review=True,
                    create_conflict=True,
                    conflict_type="overbooked_day",
                    conflict_date=current,
                    context={"scheduled_minutes": minutes},
                )
            )
        current += timedelta(days=1)
    return payloads


def rule_pending_requests_due_soon(session: Session, start: date, end: date) -> list[InsightPayload]:
    due = list(session.exec(select(ScheduleRequest).where(ScheduleRequest.status == "pending", ScheduleRequest.latest_date != None, ScheduleRequest.latest_date <= date.today() + timedelta(days=3))).all())  # noqa: E711
    if due:
        return [
            InsightPayload(
                rule_key="pending_requests_due_soon",
                title="Schedule requests are nearing their date",
                description=f"{len(due)} pending schedule request{'s are' if len(due) != 1 else ' is'} due soon.",
                insight_type="reminder",
                source_module="planner",
                severity="medium",
                action_url="/planner",
                context={"request_ids": [item.id for item in due[:10]]},
            )
        ]
    return []


def rule_critical_conflicts_open(session: Session, start: date, end: date) -> list[InsightPayload]:
    conflicts = list(session.exec(select(ScheduleConflict).where(ScheduleConflict.status == "open", ScheduleConflict.severity == "critical")).all())
    if conflicts:
        return [
            InsightPayload(
                rule_key="critical_conflicts_open",
                title="Critical schedule conflicts are open",
                description=f"{len(conflicts)} critical schedule conflict{'s need' if len(conflicts) != 1 else ' needs'} attention.",
                insight_type="conflict",
                source_module="planner",
                severity="critical",
                action_url="/planner",
                create_review=True,
                context={"conflict_ids": [item.id for item in conflicts[:10]]},
            )
        ]
    return []


def rule_backup_stale(session: Session, start: date, end: date) -> list[InsightPayload]:
    cutoff = utc_now() - timedelta(days=7)
    latest = session.exec(select(BackupRun).where(BackupRun.status == "completed").order_by(BackupRun.finished_at.desc())).first()
    if latest is None or latest.finished_at is None or _aware(latest.finished_at) < cutoff:
        return [
            InsightPayload(
                rule_key="backup_stale",
                title="No recent successful backup",
                description="No successful backup was found in the last 7 days.",
                insight_type="warning",
                source_module="system",
                severity="high",
                action_url="/system",
                create_review=True,
                context={"latest_backup": latest.finished_at if latest else None},
            )
        ]
    return []


def rule_calendar_sync_stale(session: Session, start: date, end: date) -> list[InsightPayload]:
    integration = session.exec(select(CalendarIntegration).where(CalendarIntegration.provider == "google")).first()
    if not integration or integration.status != "connected":
        return []
    cutoff = utc_now() - timedelta(days=3)
    if integration.last_sync_at is None or _aware(integration.last_sync_at) < cutoff or integration.last_sync_status == "error":
        return [
            InsightPayload(
                rule_key="calendar_sync_stale",
                title="Google Calendar sync may be stale",
                description="The connected Google Calendar integration has not synced recently or has a sync error.",
                insight_type="warning",
                source_module="system",
                severity="medium",
                action_url="/calendar",
                context={"last_sync_at": integration.last_sync_at, "last_sync_status": integration.last_sync_status},
            )
        ]
    return []


def rule_garmin_sync_stale(session: Session, start: date, end: date) -> list[InsightPayload]:
    integration = session.exec(select(GarminIntegration).order_by(GarminIntegration.id)).first()
    if not integration or integration.status != "connected":
        return []
    cutoff = utc_now() - timedelta(days=3)
    if integration.last_successful_sync_at is None or _aware(integration.last_successful_sync_at) < cutoff:
        return [
            InsightPayload(
                rule_key="garmin_sync_stale",
                title="Garmin sync is stale",
                description="Garmin has not synced successfully in the last few days.",
                insight_type="missing_data",
                source_module="system",
                severity="low",
                action_url="/fitness",
                context={"last_successful_sync_at": integration.last_successful_sync_at},
            )
        ]
    return []


def rule_weekly_reset_readiness(session: Session, start: date, end: date) -> list[InsightPayload]:
    next_start = week_start_for(start) + timedelta(days=7)
    missing: list[str] = []
    if session.exec(select(MealPlan).where(MealPlan.week_start_date == next_start, MealPlan.status.in_(["draft", "active"]))).first() is None:
        missing.append("meal plan")
    if not session.exec(select(ScheduleRequest).where(ScheduleRequest.source_module == "finance", ScheduleRequest.title.contains("Finance"), ScheduleRequest.status.in_(["pending", "scheduled"]))).first():
        missing.append("finance review request")
    if not session.exec(select(ScheduleRequest).where(ScheduleRequest.source_module == "housework", ScheduleRequest.status.in_(["pending", "scheduled"]))).first():
        missing.append("housework schedule request")
    if missing:
        return [
            InsightPayload(
                rule_key="weekly_reset_readiness",
                title="Next week setup has open pieces",
                description="Before next week starts, consider checking: " + ", ".join(missing) + ".",
                insight_type="suggestion",
                source_module="cross_module",
                severity="medium",
                action_url="/review",
                data_start_date=next_start,
                data_end_date=next_start + timedelta(days=6),
                context={"missing": missing},
            )
        ]
    return []


RULE_FUNCTIONS: dict[str, RuleFunction] = {
    "low_sleep_hard_workout": rule_low_sleep_hard_workout,
    "low_readiness_hard_workout": rule_low_readiness_hard_workout,
    "low_body_battery_high_load": rule_low_body_battery_high_load,
    "high_stress_hard_workout": rule_high_stress_hard_workout,
    "vo2_max_trend": rule_vo2_max_trend,
    "daily_steps_low_trend": rule_daily_steps_low_trend,
    "weekly_steps_achievement": rule_weekly_steps_achievement,
    "workout_skips": rule_workout_skips,
    "mileage_ramp": rule_mileage_ramp,
    "missing_next_meal_plan": rule_missing_next_meal_plan,
    "meal_plan_without_grocery_list": rule_meal_plan_without_grocery_list,
    "grocery_list_without_trip": rule_grocery_list_without_trip,
    "low_pantry_staples": rule_low_pantry_staples,
    "recipe_site_import_failed": rule_recipe_site_import_failed,
    "imported_recipe_missing_ingredients": rule_imported_recipe_missing_ingredients,
    "stale_finance_import": rule_stale_finance_import,
    "failed_finance_imports": rule_failed_finance_imports,
    "old_transactions_needing_review": rule_old_transactions_needing_review,
    "housework_overdue": rule_housework_overdue,
    "housework_skipped_chunks": rule_housework_skipped_chunks,
    "schedule_overload": rule_schedule_overload,
    "pending_requests_due_soon": rule_pending_requests_due_soon,
    "critical_conflicts_open": rule_critical_conflicts_open,
    "backup_stale": rule_backup_stale,
    "calendar_sync_stale": rule_calendar_sync_stale,
    "garmin_sync_stale": rule_garmin_sync_stale,
    "weekly_reset_readiness": rule_weekly_reset_readiness,
}


def _existing_insight(session: Session, payload: InsightPayload) -> Insight | None:
    return session.exec(
        select(Insight).where(
            Insight.source_module == payload.source_module,
            Insight.related_object_type == payload.rule_key,
            Insight.related_object_id == payload.related_object_id,
            Insight.status == "active",
        )
    ).first()


def _recent_in_cooldown(session: Session, payload: InsightPayload, rule: InsightRule) -> bool:
    if rule.cooldown_days <= 0:
        return False
    cutoff = utc_now() - timedelta(days=rule.cooldown_days)
    recent = session.exec(
        select(Insight).where(
            Insight.source_module == payload.source_module,
            Insight.related_object_type == payload.rule_key,
            Insight.related_object_id == payload.related_object_id,
            Insight.created_at >= cutoff,
            Insight.status.in_(["dismissed", "resolved"]),
        )
    ).first()
    return recent is not None


def _create_or_update_insight(session: Session, payload: InsightPayload, rule: InsightRule) -> tuple[Insight | None, str]:
    existing = _existing_insight(session, payload)
    if existing is None and _recent_in_cooldown(session, payload, rule):
        return None, "cooldown"
    insight = existing or Insight(title=payload.title, source_module=payload.source_module, related_object_type=payload.rule_key, related_object_id=payload.related_object_id)
    created = existing is None
    before = insight.model_dump() if not created else None
    insight.title = payload.title
    insight.description = payload.description
    insight.insight_type = payload.insight_type
    insight.source_module = payload.source_module
    insight.severity = payload.severity or rule.severity
    insight.status = "active"
    insight.action_label = payload.action_label
    insight.action_url = payload.action_url
    insight.confidence_score = payload.confidence_score
    insight.data_start_date = payload.data_start_date
    insight.data_end_date = payload.data_end_date
    insight.raw_context_json = _json(payload.context)
    insight.updated_at = utc_now()
    session.add(insight)
    session.commit()
    session.refresh(insight)

    if payload.create_conflict and insight.created_schedule_conflict_id is None:
        conflict = create_or_keep_conflict(
            session,
            ScheduleConflictCreate(
                date=payload.conflict_date or payload.data_end_date,
                conflict_type=payload.conflict_type,
                severity="critical" if payload.severity == "critical" else "warning",
                title=payload.title,
                description=payload.description,
                source_module=payload.source_module,
                source_object_type="insight",
                source_object_id=insight.id,
            ),
        )
        insight.created_schedule_conflict_id = conflict.id
        session.add(insight)
        session.commit()
        session.refresh(insight)

    if (payload.create_review or insight.severity in {"high", "critical"}) and insight.created_review_item_id is None:
        review = create_review_item(
            session,
            source_module="insights",
            source_object_type="insight",
            source_object_id=insight.id,
            title=insight.title,
            description=insight.description,
            severity="important" if insight.severity in {"high", "critical"} else "warning",
            action_url=insight.action_url or "/insights",
        )
        insight.created_review_item_id = review.id
        session.add(insight)
        session.commit()
        session.refresh(insight)

    record_audit_log(session, actor="system", module="insights", action="create_insight" if created else "update_insight", object_type="insight", object_id=insight.id, before=before, after=insight.model_dump())
    return insight, "created" if created else "updated"


def _resolve_stale_insights(session: Session, active_rule_keys: set[str], active_identities: set[tuple[str, str, int | None]]) -> int:
    resolved = 0
    for insight in session.exec(select(Insight).where(Insight.status == "active", Insight.related_object_type.in_(active_rule_keys))).all():
        if (insight.source_module, insight.related_object_type or "", insight.related_object_id) in active_identities:
            continue
        insight.status = "resolved"
        insight.resolved_at = utc_now()
        insight.updated_at = utc_now()
        session.add(insight)
        resolved += 1
        if insight.created_review_item_id:
            review = session.get(ReviewItem, insight.created_review_item_id)
            if review and review.status == "open":
                resolve_review_item(session, review)
    session.commit()
    return resolved


def run_insights(session: Session, *, run_type: str = "full", start_date: date | None = None, end_date: date | None = None) -> InsightRun:
    today = date.today()
    if run_type == "today":
        start, end = start_date or today, end_date or today
    elif run_type == "weekly":
        start = week_start_for(start_date or today)
        end = end_date or start + timedelta(days=6)
    else:
        start = start_date or week_start_for(today)
        end = end_date or start + timedelta(days=13)

    run = InsightRun(run_type=run_type, status="running", started_at=utc_now())
    session.add(run)
    session.commit()
    session.refresh(run)
    record_system_log(session, level="info", module="insights", message="Insight run started", details={"run_id": run.id, "run_type": run_type, "start_date": start.isoformat(), "end_date": end.isoformat()})

    created = updated = 0
    active_identities: set[tuple[str, str, int | None]] = set()
    try:
        rules = _rule_map(session)
        for key, rule in rules.items():
            callback = RULE_FUNCTIONS.get(key)
            if callback is None:
                continue
            try:
                payloads = callback(session, start, end)
            except Exception as exc:
                record_system_log(session, level="warning", module="insights", message=f"Insight rule failed: {key}", details={"error": str(exc)})
                continue
            for payload in payloads:
                active_identities.add(payload.identity)
                insight, state = _create_or_update_insight(session, payload, rule)
                if insight is None:
                    continue
                if state == "created":
                    created += 1
                elif state == "updated":
                    updated += 1
        resolved = _resolve_stale_insights(session, set(rules), active_identities)
        run.status = "completed"
        run.insights_created = created
        run.insights_updated = updated
        run.insights_resolved = resolved
        run.finished_at = utc_now()
        run.updated_at = utc_now()
        session.add(run)
        session.commit()
        session.refresh(run)
        record_system_log(session, level="info", module="insights", message="Insight run completed", details=run.model_dump())
        return run
    except Exception as exc:
        run.status = "failed"
        run.error_message = str(exc)
        run.finished_at = utc_now()
        run.updated_at = utc_now()
        session.add(run)
        session.commit()
        session.refresh(run)
        record_system_log(session, level="error", module="insights", message="Insight run failed", details={"run_id": run.id, "error": str(exc)})
        create_review_item(session, source_module="insights", source_object_type="insight_run", source_object_id=run.id, title="Insight run failed", description=str(exc), severity="important", action_url="/insights")
        return run


def active_insights(session: Session, *, source_module: str | None = None, exclude_source_module: str | None = None, limit: int | None = None) -> list[Insight]:
    statement = select(Insight).where(Insight.status == "active")
    if source_module:
        statement = statement.where(Insight.source_module == source_module)
    if exclude_source_module:
        statement = statement.where(Insight.source_module != exclude_source_module)
    rows = list(session.exec(statement.order_by(Insight.created_at.desc())).all())
    rows = sorted(rows, key=lambda item: (SEVERITY_WEIGHT.get(item.severity, 4), item.created_at), reverse=False)
    return rows[:limit] if limit else rows


def dismiss_insight(session: Session, insight: Insight) -> Insight:
    before = insight.model_dump()
    insight.status = "dismissed"
    insight.dismissed_at = utc_now()
    insight.updated_at = utc_now()
    session.add(insight)
    session.commit()
    session.refresh(insight)
    record_audit_log(session, actor="user", module="insights", action="dismiss_insight", object_type="insight", object_id=insight.id, before=before, after=insight.model_dump())
    return insight


def resolve_insight(session: Session, insight: Insight) -> Insight:
    before = insight.model_dump()
    insight.status = "resolved"
    insight.resolved_at = utc_now()
    insight.updated_at = utc_now()
    session.add(insight)
    session.commit()
    session.refresh(insight)
    if insight.created_review_item_id:
        review = session.get(ReviewItem, insight.created_review_item_id)
        if review and review.status == "open":
            resolve_review_item(session, review)
    record_audit_log(session, actor="user", module="insights", action="resolve_insight", object_type="insight", object_id=insight.id, before=before, after=insight.model_dump())
    return insight


def create_action_from_insight(session: Session, insight: Insight) -> ActionItem:
    action = create_action_item_from_module(
        session,
        title=insight.action_label or insight.title,
        description=insight.description,
        source_module="insights",
        source_object_type="Insight",
        source_object_id=insight.id,
        priority="high" if insight.severity in {"high", "critical"} else "medium",
        estimated_minutes=20,
    )
    insight.created_action_item_id = action.id
    insight.updated_at = utc_now()
    session.add(insight)
    session.commit()
    session.refresh(insight)
    record_audit_log(session, actor="user", module="insights", action="create_action_from_insight", object_type="insight", object_id=insight.id, after={"action_item_id": action.id})
    return action


def create_review_from_insight(session: Session, insight: Insight) -> ReviewItem:
    review = create_review_item(
        session,
        source_module="insights",
        source_object_type="insight",
        source_object_id=insight.id,
        title=insight.title,
        description=insight.description,
        severity="important" if insight.severity in {"high", "critical"} else "warning",
        action_url=insight.action_url or "/insights",
    )
    insight.created_review_item_id = review.id
    insight.updated_at = utc_now()
    session.add(insight)
    session.commit()
    session.refresh(insight)
    return review
