from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from sqlmodel import Session, select

from ..fitness.metrics import miles_for, week_start_for
from ..models import (
    CleaningJobChunk,
    GarminBodyBatteryMetric,
    GarminDailyHealthMetric,
    GarminDailyStepMetric,
    GarminRecoveryMetric,
    GarminSleepMetric,
    GarminVO2MaxMetric,
    ImportedTransactionRaw,
    LiftingWorkout,
    MealPlanEntry,
    RunLog,
    RunningWorkout,
    StatementTransactionRaw,
    TimeBlock,
    TrendMetric,
    utc_now,
)
from ..core.system_log import record_system_log


def _json(value: Any) -> str:
    return json.dumps(value, default=str, sort_keys=True)


def upsert_trend_metric(
    session: Session,
    *,
    metric_key: str,
    source_module: str,
    date_value: date,
    value: float,
    unit: str | None = None,
    window: str = "daily",
    context: Any = None,
) -> tuple[TrendMetric, bool]:
    existing = session.exec(
        select(TrendMetric).where(
            TrendMetric.metric_key == metric_key,
            TrendMetric.source_module == source_module,
            TrendMetric.date == date_value,
            TrendMetric.window == window,
        )
    ).first()
    created = existing is None
    metric = existing or TrendMetric(metric_key=metric_key, source_module=source_module, date=date_value, value=value, window=window)
    metric.value = value
    metric.unit = unit
    metric.raw_context_json = _json(context) if context is not None else None
    metric.updated_at = utc_now()
    session.add(metric)
    session.commit()
    session.refresh(metric)
    return metric, created


def recalculate_trend_metrics(session: Session, *, start_date: date | None = None, end_date: date | None = None) -> list[TrendMetric]:
    today = date.today()
    start = start_date or today - timedelta(days=90)
    end = end_date or today
    saved: list[TrendMetric] = []

    for item in session.exec(select(GarminDailyStepMetric).where(GarminDailyStepMetric.date >= start, GarminDailyStepMetric.date <= end)).all():
        saved.append(upsert_trend_metric(session, metric_key="daily_steps", source_module="garmin", date_value=item.date, value=float(item.steps), unit="steps", context={"step_goal": item.step_goal})[0])

    for item in session.exec(select(GarminVO2MaxMetric).where(GarminVO2MaxMetric.date >= start, GarminVO2MaxMetric.date <= end)).all():
        saved.append(upsert_trend_metric(session, metric_key="vo2_max", source_module="garmin", date_value=item.date, value=float(item.vo2_max), unit="ml/kg/min", context={"sport": item.sport, "source": item.source})[0])

    for item in session.exec(select(GarminSleepMetric).where(GarminSleepMetric.sleep_date >= start, GarminSleepMetric.sleep_date <= end)).all():
        if item.duration_seconds is not None:
            saved.append(upsert_trend_metric(session, metric_key="sleep_duration", source_module="garmin", date_value=item.sleep_date, value=round(item.duration_seconds / 3600, 2), unit="hours", context={"sleep_score": item.sleep_score})[0])

    for item in session.exec(select(GarminDailyHealthMetric).where(GarminDailyHealthMetric.date >= start, GarminDailyHealthMetric.date <= end)).all():
        if item.resting_heart_rate is not None:
            saved.append(upsert_trend_metric(session, metric_key="resting_heart_rate", source_module="garmin", date_value=item.date, value=float(item.resting_heart_rate), unit="bpm")[0])
        if item.average_stress is not None:
            saved.append(upsert_trend_metric(session, metric_key="stress_average", source_module="garmin", date_value=item.date, value=float(item.average_stress), unit="score")[0])

    for item in session.exec(select(GarminBodyBatteryMetric).where(GarminBodyBatteryMetric.date >= start, GarminBodyBatteryMetric.date <= end)).all():
        if item.body_battery_low is not None:
            saved.append(upsert_trend_metric(session, metric_key="body_battery_low", source_module="garmin", date_value=item.date, value=float(item.body_battery_low), unit="score")[0])
        if item.body_battery_high is not None:
            saved.append(upsert_trend_metric(session, metric_key="body_battery_high", source_module="garmin", date_value=item.date, value=float(item.body_battery_high), unit="score")[0])

    for item in session.exec(select(GarminRecoveryMetric).where(GarminRecoveryMetric.date >= start, GarminRecoveryMetric.date <= end)).all():
        if item.training_readiness is not None:
            saved.append(upsert_trend_metric(session, metric_key="training_readiness", source_module="garmin", date_value=item.date, value=float(item.training_readiness), unit="score")[0])

    weekly_mileage: dict[date, float] = defaultdict(float)
    for log in session.exec(select(RunLog).where(RunLog.date >= start, RunLog.date <= end)).all():
        weekly_mileage[week_start_for(log.date)] += miles_for(log.distance, log.distance_unit)
    for week, value in weekly_mileage.items():
        saved.append(upsert_trend_metric(session, metric_key="weekly_running_mileage", source_module="fitness", date_value=week, value=round(value, 2), unit="mi", window="weekly")[0])

    for week in sorted({week_start_for(start + timedelta(days=offset)) for offset in range((end - start).days + 1)}):
        week_end = week + timedelta(days=6)
        runs = list(session.exec(select(RunningWorkout).where(RunningWorkout.planned_date >= week, RunningWorkout.planned_date <= week_end)).all())
        lifts = list(session.exec(select(LiftingWorkout).where(LiftingWorkout.planned_date >= week, LiftingWorkout.planned_date <= week_end)).all())
        workouts = runs + lifts
        if workouts:
            saved.append(upsert_trend_metric(session, metric_key="workouts_planned", source_module="fitness", date_value=week, value=float(len(workouts)), unit="count", window="weekly")[0])
            saved.append(upsert_trend_metric(session, metric_key="workouts_completed", source_module="fitness", date_value=week, value=float(len([item for item in workouts if item.status == "completed"])), unit="count", window="weekly")[0])
            saved.append(upsert_trend_metric(session, metric_key="workouts_skipped", source_module="fitness", date_value=week, value=float(len([item for item in workouts if item.status == "skipped"])), unit="count", window="weekly")[0])

        blocks = list(session.exec(select(TimeBlock).where(TimeBlock.date >= week, TimeBlock.date <= week_end)).all())
        if blocks:
            saved.append(upsert_trend_metric(session, metric_key="schedule_load_minutes", source_module="planner", date_value=week, value=float(sum(block.estimated_minutes for block in blocks)), unit="minutes", window="weekly")[0])

        housework = list(session.exec(select(CleaningJobChunk).where(CleaningJobChunk.scheduled_date >= week, CleaningJobChunk.scheduled_date <= week_end)).all())
        if housework:
            saved.append(upsert_trend_metric(session, metric_key="housework_completed_minutes", source_module="housework", date_value=week, value=float(sum(chunk.estimated_minutes for chunk in housework if chunk.status == "completed")), unit="minutes", window="weekly")[0])

        meal_entries = list(session.exec(select(MealPlanEntry).where(MealPlanEntry.date >= week, MealPlanEntry.date <= week_end)).all())
        if meal_entries:
            completion = len([entry for entry in meal_entries if entry.status in {"cooked", "completed"}]) / len(meal_entries)
            saved.append(upsert_trend_metric(session, metric_key="meal_plan_completion", source_module="meals", date_value=week, value=round(completion * 100, 1), unit="percent", window="weekly")[0])

    finance_review_count = len(list(session.exec(select(ImportedTransactionRaw).where(ImportedTransactionRaw.status == "needs_review")).all())) + len(list(session.exec(select(StatementTransactionRaw).where(StatementTransactionRaw.status == "needs_review")).all()))
    saved.append(upsert_trend_metric(session, metric_key="finance_transactions_needing_review", source_module="finance", date_value=today, value=float(finance_review_count), unit="count")[0])

    record_system_log(session, level="info", module="insights", message="Trend metrics recalculated", details={"metrics_saved": len(saved), "start_date": start.isoformat(), "end_date": end.isoformat()})
    return saved
