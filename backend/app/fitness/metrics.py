from __future__ import annotations

from datetime import date, timedelta

from sqlmodel import Session, select

from ..core.system_log import record_system_log
from ..models import (
    FitnessMetricSnapshot,
    GarminActivityImport,
    GarminBodyBatteryMetric,
    GarminDailyHealthMetric,
    GarminDailyStepMetric,
    GarminRecoveryMetric,
    GarminSleepMetric,
    GarminStressMetric,
    GarminVO2MaxMetric,
    LiftingSetLog,
    LiftingWorkout,
    RunLog,
    RunningWorkout,
    utc_now,
)
from .log_integrity import canonical_lifting_set_logs


def week_start_for(value: date) -> date:
    return value - timedelta(days=value.weekday())


def miles_for(distance: float, unit: str) -> float:
    return distance * 0.621371 if unit == "km" else distance


def lifting_volume_for_log(log: LiftingSetLog) -> float:
    if not log.completed or log.reps is None or log.weight is None:
        return 0
    return log.reps * log.weight


def recalculate_weekly_metrics(session: Session, week_start: date) -> FitnessMetricSnapshot:
    start = week_start_for(week_start)
    end = start + timedelta(days=6)
    try:
        run_logs = list(session.exec(select(RunLog).where(RunLog.date >= start, RunLog.date <= end)).all())
        lifting_logs = list(session.exec(select(LiftingSetLog)).all())
        lifting_workouts = list(session.exec(select(LiftingWorkout).where(LiftingWorkout.planned_date >= start, LiftingWorkout.planned_date <= end)).all())
        running_workouts = list(session.exec(select(RunningWorkout).where(RunningWorkout.planned_date >= start, RunningWorkout.planned_date <= end)).all())
        week_lifting_ids = {workout.id for workout in lifting_workouts if workout.id is not None}
        week_lifting_logs = canonical_lifting_set_logs(
            log for log in lifting_logs if log.lifting_workout_id in week_lifting_ids
        )
        snapshot = session.exec(select(FitnessMetricSnapshot).where(FitnessMetricSnapshot.week_start_date == start)).first()
        if snapshot is None:
            snapshot = FitnessMetricSnapshot(week_start_date=start)
        snapshot.total_running_distance = round(sum(miles_for(log.distance, log.distance_unit) for log in run_logs), 2)
        snapshot.total_running_distance_unit = "mi"
        snapshot.total_running_duration_minutes = sum(log.duration_minutes or 0 for log in run_logs)
        snapshot.total_lifting_sessions = len({log.lifting_workout_id for log in week_lifting_logs if log.completed and log.lifting_workout_id is not None})
        snapshot.total_lifting_volume = round(sum(lifting_volume_for_log(log) for log in week_lifting_logs), 2)
        planned = len(running_workouts) + len(lifting_workouts)
        completed = len([workout for workout in running_workouts if workout.status == "completed"]) + len([workout for workout in lifting_workouts if workout.status == "completed"])
        skipped = len([workout for workout in running_workouts if workout.status == "skipped"]) + len([workout for workout in lifting_workouts if workout.status == "skipped"])
        snapshot.planned_workouts = planned
        snapshot.completed_workouts = completed
        snapshot.skipped_workouts = skipped
        steps = list(session.exec(select(GarminDailyStepMetric).where(GarminDailyStepMetric.date >= start, GarminDailyStepMetric.date <= end)).all())
        latest_steps = session.exec(select(GarminDailyStepMetric).order_by(GarminDailyStepMetric.date.desc(), GarminDailyStepMetric.created_at.desc())).first()
        vo2_values = list(session.exec(select(GarminVO2MaxMetric).order_by(GarminVO2MaxMetric.date.desc(), GarminVO2MaxMetric.created_at.desc()).limit(2)).all())
        snapshot.vo2_max_latest = vo2_values[0].vo2_max if vo2_values else None
        snapshot.vo2_max_previous = vo2_values[1].vo2_max if len(vo2_values) > 1 else None
        snapshot.vo2_max_change = round(snapshot.vo2_max_latest - snapshot.vo2_max_previous, 1) if snapshot.vo2_max_latest is not None and snapshot.vo2_max_previous is not None else None
        snapshot.daily_steps_latest = latest_steps.steps if latest_steps else None
        snapshot.weekly_steps_total = sum(item.steps for item in steps)
        snapshot.weekly_steps_average = round(snapshot.weekly_steps_total / len(steps), 1) if steps else None
        snapshot.step_goal_days_hit = len([item for item in steps if item.step_goal is not None and item.steps >= item.step_goal])
        snapshot.average_sleep_seconds = average_int([item.duration_seconds for item in session.exec(select(GarminSleepMetric).where(GarminSleepMetric.sleep_date >= start, GarminSleepMetric.sleep_date <= end)).all()])
        snapshot.average_resting_heart_rate = average_float([item.resting_heart_rate for item in session.exec(select(GarminDailyHealthMetric).where(GarminDailyHealthMetric.date >= start, GarminDailyHealthMetric.date <= end)).all()])
        snapshot.average_stress = average_float([item.average_stress for item in session.exec(select(GarminStressMetric).where(GarminStressMetric.date >= start, GarminStressMetric.date <= end)).all()])
        snapshot.average_body_battery_low = average_float([item.body_battery_low for item in session.exec(select(GarminBodyBatteryMetric).where(GarminBodyBatteryMetric.date >= start, GarminBodyBatteryMetric.date <= end)).all()])
        snapshot.average_training_readiness = average_float([item.training_readiness for item in session.exec(select(GarminRecoveryMetric).where(GarminRecoveryMetric.date >= start, GarminRecoveryMetric.date <= end)).all()])
        snapshot.activities_imported_count = len(list(session.exec(select(GarminActivityImport).where(GarminActivityImport.start_time >= datetime_for_date(start, False), GarminActivityImport.start_time <= datetime_for_date(end, True))).all()))
        snapshot.updated_at = utc_now()
        session.add(snapshot)
        session.commit()
        session.refresh(snapshot)
        return snapshot
    except Exception as exc:
        record_system_log(session, level="error", module="fitness", message="Fitness metric recalculation failed", details={"error": str(exc), "week_start": start.isoformat()})
        raise


def average_float(values: list[float | int | None]) -> float | None:
    clean = [float(value) for value in values if value is not None]
    return round(sum(clean) / len(clean), 1) if clean else None


def average_int(values: list[int | None]) -> int | None:
    value = average_float(values)
    return int(round(value)) if value is not None else None


def datetime_for_date(value: date, end_of_day: bool):
    from datetime import datetime, time

    return datetime.combine(value, time.max if end_of_day else time.min)
