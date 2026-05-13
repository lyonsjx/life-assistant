from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from sqlmodel import Session, select

from ...core.audit_log import record_audit_log
from ...core.feature_flags import is_feature_enabled
from ...core.review_queue import create_review_item
from ...core.system_log import record_system_log
from ...models import (
    FitnessSettings,
    GarminActivityImport,
    GarminBodyBatteryMetric,
    GarminBodyMetric,
    GarminDailyHealthMetric,
    GarminDailyStepMetric,
    GarminDeviceSummary,
    GarminHRVMetric,
    GarminIntegration,
    GarminRecoveryMetric,
    ReviewItem,
    GarminSleepMetric,
    GarminStressMetric,
    GarminSummary,
    GarminSyncRun,
    GarminVO2MaxMetric,
    LiftingWorkout,
    RunLog,
    RunningWorkout,
    ScheduleConflict,
    ScheduleConflictCreate,
    utc_now,
)
from ...scheduling.conflict_detection import create_or_keep_conflict
from ..metrics import miles_for, recalculate_weekly_metrics, week_start_for
from .auth import encrypt_session_json
from .client import GarminAuthError, GarminClientAdapter, GarminClientError, get_authenticated_client
from .mapping import (
    as_dict,
    as_list,
    date_from_data,
    int_value,
    miles_from_garmin_distance,
    nested_get,
    number_value,
    pace_from_distance_duration,
    parse_date_value,
    parse_datetime_value,
    raw_json,
    step_goal_percent,
    str_value,
)


SYNC_CATEGORIES = [
    "activities",
    "daily_steps",
    "daily_health",
    "sleep",
    "recovery",
    "hrv",
    "body_battery",
    "stress",
    "body",
    "devices",
    "vo2max",
]


def get_or_create_integration(session: Session) -> GarminIntegration:
    integration = session.exec(select(GarminIntegration).order_by(GarminIntegration.id)).first()
    if integration is None:
        integration = GarminIntegration()
        session.add(integration)
        session.commit()
        session.refresh(integration)
    return integration


def get_fitness_settings(session: Session) -> FitnessSettings:
    settings = session.exec(select(FitnessSettings).order_by(FitnessSettings.id)).first()
    if settings is None:
        settings = FitnessSettings()
        session.add(settings)
        session.commit()
        session.refresh(settings)
    return settings


def date_range(start: date, end: date) -> list[date]:
    days = max(0, (end - start).days)
    return [start + timedelta(days=offset) for offset in range(days + 1)]


def create_sync_run(session: Session, sync_type: str) -> GarminSyncRun:
    run = GarminSyncRun(sync_type=sync_type, status="running", started_at=utc_now())
    session.add(run)
    session.commit()
    session.refresh(run)
    record_system_log(session, level="info", module="fitness", message="Garmin sync started", details={"sync_type": sync_type, "sync_run_id": run.id})
    return run


def finish_sync_run(session: Session, run: GarminSyncRun, *, status: str = "completed", error: str | None = None) -> GarminSyncRun:
    run.status = status
    run.error_message = error
    run.finished_at = utc_now()
    run.updated_at = utc_now()
    session.add(run)
    session.commit()
    session.refresh(run)
    record_system_log(
        session,
        level="info" if status == "completed" else "warning",
        module="fitness",
        message=f"Garmin sync {status}",
        details=run.model_dump(),
    )
    return run


def mark_integration_error(session: Session, integration: GarminIntegration, error: str) -> None:
    integration.status = "error"
    integration.last_error = error[:4000]
    integration.updated_at = utc_now()
    session.add(integration)
    session.commit()
    create_review_item(
        session,
        source_module="fitness",
        source_object_type="garmin_integration",
        source_object_id=integration.id,
        title="Garmin Connect needs attention",
        description=error,
        severity="important",
        action_url="/fitness/garmin",
    )
    record_system_log(session, level="error", module="fitness", message="Garmin authentication or sync failed", details={"error": error})


def create_garmin_review_once(
    session: Session,
    *,
    source_object_type: str,
    title: str,
    description: str,
    severity: str = "info",
) -> None:
    existing = session.exec(
        select(ReviewItem).where(
            ReviewItem.source_module == "fitness",
            ReviewItem.source_object_type == source_object_type,
            ReviewItem.status == "open",
        )
    ).first()
    if existing is not None:
        return
    create_review_item(
        session,
        source_module="fitness",
        source_object_type=source_object_type,
        source_object_id=None,
        title=title,
        description=description,
        severity=severity,
        action_url="/fitness/garmin",
    )


def _integration_audit_payload(integration: GarminIntegration) -> dict:
    payload = integration.model_dump()
    payload.pop("encrypted_session_json", None)
    payload.pop("encrypted_password", None)
    payload["has_saved_credentials"] = bool(integration.encrypted_password)
    payload["has_saved_session"] = bool(integration.encrypted_session_json)
    return payload


def connect_garmin(session: Session, *, email: str | None = None, password: str | None = None, store_session: bool = True) -> GarminIntegration:
    integration = get_or_create_integration(session)
    try:
        _, _, session_json = get_authenticated_client(session, email=email, password=password)
    except (GarminAuthError, GarminClientError) as exc:
        mark_integration_error(session, integration, str(exc))
        raise
    before = _integration_audit_payload(integration)
    integration.status = "connected"
    integration.garmin_account_email = email or integration.garmin_account_email
    has_saved_password = bool(password or integration.encrypted_password)
    integration.auth_storage_mode = "encrypted_credentials" if store_session and has_saved_password else ("encrypted_session" if store_session and session_json else ("env" if not email and not password else "manual_prompt"))
    if store_session and password:
        integration.encrypted_password = encrypt_session_json(password)
    if store_session and session_json:
        integration.encrypted_session_json = encrypt_session_json(session_json)
    integration.last_error = None
    integration.updated_at = utc_now()
    session.add(integration)
    session.commit()
    session.refresh(integration)
    record_audit_log(session, actor="user", module="fitness", action="garmin_connected", object_type="garmin_integration", object_id=integration.id, before=before, after=_integration_audit_payload(integration))
    record_system_log(session, level="info", module="fitness", message="Garmin connected", details={"integration_id": integration.id, "email": integration.garmin_account_email})
    return integration


def disconnect_garmin(session: Session, *, clear_session: bool = True) -> GarminIntegration:
    integration = get_or_create_integration(session)
    before = _integration_audit_payload(integration)
    integration.status = "disconnected"
    integration.last_error = None
    if clear_session:
        integration.encrypted_session_json = None
        integration.encrypted_password = None
    integration.updated_at = utc_now()
    session.add(integration)
    session.commit()
    session.refresh(integration)
    record_audit_log(session, actor="user", module="fitness", action="garmin_disconnected", object_type="garmin_integration", object_id=integration.id, before=before, after=_integration_audit_payload(integration))
    return integration


def clear_garmin_session(session: Session) -> GarminIntegration:
    integration = get_or_create_integration(session)
    before = _integration_audit_payload(integration)
    integration.encrypted_session_json = None
    integration.encrypted_password = None
    integration.auth_storage_mode = "manual_prompt"
    integration.updated_at = utc_now()
    session.add(integration)
    session.commit()
    session.refresh(integration)
    record_audit_log(session, actor="user", module="fitness", action="garmin_clear_session", object_type="garmin_integration", object_id=integration.id, before=before, after=_integration_audit_payload(integration))
    return integration


def _similar_run_match(session: Session, *, start_time: datetime | None, distance: float | None, duration_seconds: int | None) -> RunningWorkout | None:
    if start_time is None:
        return None
    target_date = start_time.date()
    candidates = list(session.exec(select(RunningWorkout).where(RunningWorkout.planned_date == target_date, RunningWorkout.status.in_(["planned", "scheduled"]))).all())
    for workout in candidates:
        distance_ok = distance is None or workout.planned_distance is None or abs(miles_for(workout.planned_distance, workout.planned_distance_unit) - distance) <= max(1.0, distance * 0.25)
        duration_ok = duration_seconds is None or workout.planned_duration_minutes is None or abs(workout.planned_duration_minutes - round(duration_seconds / 60)) <= 20
        if distance_ok and duration_ok:
            return workout
    return None


def _activity_id(data: dict) -> str | None:
    value = nested_get(data, "activityId", "activity_id", "id", "activity.activityId")
    return str(value) if value is not None else None


def upsert_activity(session: Session, data: dict) -> tuple[GarminActivityImport | None, bool]:
    activity_id = _activity_id(data)
    if not activity_id:
        return None, False
    existing = session.exec(select(GarminActivityImport).where(GarminActivityImport.garmin_activity_id == activity_id)).first()
    if existing is not None:
        return existing, False
    start_time = parse_datetime_value(nested_get(data, "startTimeLocal", "startTimeGMT", "start_time", "beginTimestamp"))
    duration_seconds = int_value(data, "duration", "durationSeconds", "elapsedDuration", "movingDuration")
    distance, unit = miles_from_garmin_distance(data, "distance", "distanceMeters", "summaryDTO.distance")
    activity_type = str_value(data, "activityType.typeKey", "activityType", "activity_type", "eventType.typeKey")
    activity_name = str_value(data, "activityName", "activity_name", "name")
    average_hr = int_value(data, "averageHR", "averageHeartRate", "avgHr")
    max_hr = int_value(data, "maxHR", "maxHeartRate")
    activity = GarminActivityImport(
        garmin_activity_id=activity_id,
        activity_type=activity_type,
        activity_name=activity_name,
        start_time=start_time,
        duration_seconds=duration_seconds,
        distance=distance,
        distance_unit=unit,
        average_pace=pace_from_distance_duration(distance, duration_seconds),
        average_speed=number_value(data, "averageSpeed", "avgSpeed"),
        average_heart_rate=average_hr,
        max_heart_rate=max_hr,
        calories=int_value(data, "calories", "caloriesConsumed"),
        elevation_gain=number_value(data, "elevationGain", "elevation_gain", "sumElevationGain"),
        cadence=number_value(data, "averageRunningCadenceInStepsPerMinute", "averageCadence", "avgCadence"),
        training_effect=number_value(data, "trainingEffect", "trainingEffectLabel"),
        aerobic_training_effect=number_value(data, "aerobicTrainingEffect", "aerobicTE"),
        anaerobic_training_effect=number_value(data, "anaerobicTrainingEffect", "anaerobicTE"),
        vo2_max=number_value(data, "vO2MaxValue", "vo2MaxValue", "vo2Max"),
        recovery_time_hours=number_value(data, "recoveryTime", "recoveryTimeHours"),
        source_json=raw_json(data),
    )
    if activity_type and activity_type.lower() in {"running", "run", "trail_running", "treadmill_running"}:
        workout = _similar_run_match(session, start_time=start_time, distance=distance, duration_seconds=duration_seconds)
        log = RunLog(
            running_workout_id=workout.id if workout else None,
            date=start_time.date() if start_time else date.today(),
            distance=distance or 0,
            distance_unit=unit,
            duration_minutes=round(duration_seconds / 60) if duration_seconds else None,
            average_pace=activity.average_pace,
            average_heart_rate=average_hr,
            max_heart_rate=max_hr,
            source="garmin",
            garmin_activity_id=activity_id,
            calories=activity.calories,
            cadence=activity.cadence,
            elevation_gain=activity.elevation_gain,
            training_effect=activity.training_effect,
            vo2_max=activity.vo2_max,
            notes="Imported from Garmin Connect.",
        )
        session.add(log)
        session.commit()
        session.refresh(log)
        activity.run_log_id = log.id
        if workout:
            before = workout.model_dump()
            workout.status = "completed"
            workout.updated_at = utc_now()
            session.add(workout)
            session.commit()
            record_audit_log(session, actor="import", module="fitness", action="link_garmin_activity_to_run", object_type="running_workout", object_id=workout.id, before=before, after=workout.model_dump())
    session.add(activity)
    session.commit()
    session.refresh(activity)
    if activity.vo2_max is not None and start_time:
        upsert_vo2max(session, date_value=start_time.date(), value=activity.vo2_max, sport=activity_type, source="activity", garmin_activity_id=activity_id, raw=data, confidence=0.9)
    return activity, True


def upsert_vo2max(session: Session, *, date_value: date, value: float, sport: str | None, source: str, garmin_activity_id: str | None, raw: Any, confidence: float = 0.7) -> tuple[GarminVO2MaxMetric, bool]:
    existing = session.exec(
        select(GarminVO2MaxMetric).where(
            GarminVO2MaxMetric.date == date_value,
            GarminVO2MaxMetric.sport == sport,
            GarminVO2MaxMetric.vo2_max == value,
            GarminVO2MaxMetric.source == source,
        )
    ).first()
    if existing is not None:
        return existing, False
    metric = GarminVO2MaxMetric(date=date_value, vo2_max=value, sport=sport, source=source, garmin_activity_id=garmin_activity_id, confidence_score=confidence, raw_json=raw_json(raw))
    session.add(metric)
    session.commit()
    session.refresh(metric)
    record_audit_log(session, actor="import", module="fitness", action="import_garmin_vo2max", object_type="garmin_vo2max", object_id=metric.id, after=metric.model_dump())
    return metric, True


def upsert_by_date(session: Session, model, date_field: str, date_value: date, values: dict) -> tuple[Any, bool]:
    existing = session.exec(select(model).where(getattr(model, date_field) == date_value)).first()
    created = existing is None
    record = existing or model(**{date_field: date_value})
    for key, value in values.items():
        setattr(record, key, value)
    record.updated_at = utc_now()
    session.add(record)
    session.commit()
    session.refresh(record)
    return record, created


def extract_daily_steps_payload(raw: Any) -> tuple[int | None, dict]:
    data = as_dict(raw)
    direct_steps = int_value(data, "totalSteps", "dailySteps", "stepCount", "totalStepCount")
    if direct_steps is not None:
        return direct_steps, data

    entries = as_list(raw)
    if entries and not (len(entries) == 1 and entries[0] is raw):
        bucket_steps: list[int] = []
        for entry in entries:
            step_count = int_value(as_dict(entry), "steps", "stepCount")
            if step_count is not None:
                bucket_steps.append(step_count)
        if bucket_steps:
            return sum(bucket_steps), data

    fallback = as_dict(entries[0]) if entries else data
    return int_value(fallback, "steps"), fallback


def sync_activities(session: Session, adapter: GarminClientAdapter, start_date: date, end_date: date, run: GarminSyncRun) -> None:
    activities = adapter.get_activities(start_date, end_date)
    run.activities_found += len(activities)
    run.records_found += len(activities)
    imported = 0
    for item in activities:
        activity, created = upsert_activity(session, as_dict(item))
        if created:
            imported += 1
    run.activities_imported += imported
    run.records_imported += imported
    record_system_log(session, level="info", module="fitness", message="Garmin activities sync summary", details={"found": len(activities), "imported": imported})


def sync_daily_steps(session: Session, adapter: GarminClientAdapter, start_date: date, end_date: date, run: GarminSyncRun) -> None:
    imported = 0
    processed = 0
    for target in date_range(start_date, end_date):
        raw = adapter.get_daily_steps(target)
        steps, data = extract_daily_steps_payload(raw)
        if steps is None:
            continue
        processed += 1
        goal = int_value(data, "stepGoal", "dailyStepGoal", "goal", "step_goal")
        _, created = upsert_by_date(
            session,
            GarminDailyStepMetric,
            "date",
            target,
            {
                "steps": steps,
                "step_goal": goal,
                "step_goal_percent": step_goal_percent(steps, goal),
                "distance_walked": number_value(data, "totalDistanceMeters", "distance", "distanceWalked"),
                "distance_unit": "m" if number_value(data, "totalDistanceMeters") is not None else "mi",
                "calories": int_value(data, "totalKilocalories", "calories"),
                "active_calories": int_value(data, "activeKilocalories", "activeCalories"),
                "raw_json": raw_json(raw),
            },
        )
        if created:
            imported += 1
    run.records_found += processed
    run.step_days_imported += imported
    run.records_imported += imported
    if processed == 0:
        record_system_log(session, level="warning", module="fitness", message="Garmin did not return daily steps data", details={"start_date": start_date.isoformat(), "end_date": end_date.isoformat()})
        create_garmin_review_once(session, source_object_type="garmin_daily_steps", title="Garmin did not return daily steps", description="The sync completed, but Garmin Connect did not return daily step data for the selected window.")
    else:
        record_audit_log(session, actor="import", module="fitness", action="import_garmin_daily_steps", object_type="garmin_daily_steps", after={"found": processed, "imported": imported, "updated": processed - imported})


def sync_daily_health(session: Session, adapter: GarminClientAdapter, start_date: date, end_date: date, run: GarminSyncRun) -> None:
    imported = 0
    for target in date_range(start_date, end_date):
        data = adapter.get_daily_health(target)
        if not data:
            continue
        steps = int_value(data, "totalSteps", "steps")
        goal = int_value(data, "stepGoal", "dailyStepGoal")
        _, created = upsert_by_date(
            session,
            GarminDailyHealthMetric,
            "date",
            target,
            {
                "steps": steps,
                "step_goal": goal,
                "step_goal_percent": step_goal_percent(steps, goal),
                "calories": int_value(data, "totalKilocalories", "calories"),
                "active_calories": int_value(data, "activeKilocalories", "activeCalories"),
                "resting_heart_rate": int_value(data, "restingHeartRate", "restingHR"),
                "average_stress": number_value(data, "averageStressLevel", "averageStress"),
                "max_stress": number_value(data, "maxStressLevel", "maxStress"),
                "body_battery_high": int_value(data, "bodyBatteryChargedValue", "bodyBatteryHigh"),
                "body_battery_low": int_value(data, "bodyBatteryDrainedValue", "bodyBatteryLow"),
                "intensity_minutes": int_value(data, "intensityMinutes", "weeklyIntensityMinutes"),
                "floors_climbed": int_value(data, "floorsAscended", "floorsClimbed"),
                "respiration_avg": number_value(data, "avgRespirationValue", "respirationAvg"),
                "spo2_avg": number_value(data, "averageSpo2", "spo2Avg"),
                "raw_json": raw_json(data),
            },
        )
        if created:
            imported += 1
    run.health_days_imported += imported
    run.records_imported += imported


def sync_sleep(session: Session, adapter: GarminClientAdapter, start_date: date, end_date: date, run: GarminSyncRun) -> None:
    imported = 0
    for target in date_range(start_date, end_date):
        data = adapter.get_sleep(target)
        sleep_data = as_dict(nested_get(data, "dailySleepDTO") or data)
        if not sleep_data:
            continue
        _, created = upsert_by_date(
            session,
            GarminSleepMetric,
            "sleep_date",
            target,
            {
                "start_time": parse_datetime_value(nested_get(sleep_data, "sleepStartTimestampLocal", "startTimeLocal", "start_time")),
                "end_time": parse_datetime_value(nested_get(sleep_data, "sleepEndTimestampLocal", "endTimeLocal", "end_time")),
                "duration_seconds": int_value(sleep_data, "sleepTimeSeconds", "durationSeconds", "duration"),
                "sleep_score": int_value(sleep_data, "sleepScores.overall.value", "sleepScore", "overallSleepScore"),
                "deep_sleep_seconds": int_value(sleep_data, "deepSleepSeconds", "deep_sleep_seconds"),
                "light_sleep_seconds": int_value(sleep_data, "lightSleepSeconds", "light_sleep_seconds"),
                "rem_sleep_seconds": int_value(sleep_data, "remSleepSeconds", "rem_sleep_seconds"),
                "awake_seconds": int_value(sleep_data, "awakeSleepSeconds", "awake_seconds"),
                "restlessness": number_value(sleep_data, "restlessness"),
                "overnight_hrv": number_value(sleep_data, "overnightHrv", "hrvAverage"),
                "resting_heart_rate": int_value(sleep_data, "restingHeartRate", "restingHR"),
                "raw_json": raw_json(data),
            },
        )
        if created:
            imported += 1
    run.sleep_days_imported += imported
    run.records_imported += imported


def sync_recovery(session: Session, adapter: GarminClientAdapter, start_date: date, end_date: date, run: GarminSyncRun) -> None:
    imported = 0
    for target in date_range(start_date, end_date):
        data = adapter.get_recovery(target)
        if not data:
            continue
        _, created = upsert_by_date(
            session,
            GarminRecoveryMetric,
            "date",
            target,
            {
                "training_readiness": int_value(data, "score", "trainingReadinessScore", "readiness"),
                "hrv_status": str_value(data, "hrvStatus", "hrv.status", "status"),
                "hrv_average": number_value(data, "lastNightAvg", "hrvAverage", "hrv.avg"),
                "hrv_baseline_low": number_value(data, "baseline.lowUpper", "baselineLow", "hrvBaselineLow"),
                "hrv_baseline_high": number_value(data, "baseline.balancedUpper", "baselineHigh", "hrvBaselineHigh"),
                "recovery_time_hours": number_value(data, "recoveryTime", "recoveryTimeHours"),
                "training_status": str_value(data, "trainingStatus", "trainingStatusFeedbackPhrase"),
                "acute_training_load": number_value(data, "acuteTrainingLoad", "load"),
                "body_battery_morning": int_value(data, "bodyBatteryMorning", "morningBodyBattery"),
                "stress_avg": number_value(data, "averageStress", "stressAvg"),
                "raw_json": raw_json(data),
            },
        )
        if created:
            imported += 1
    run.recovery_days_imported += imported
    run.records_imported += imported


def sync_hrv(session: Session, adapter: GarminClientAdapter, start_date: date, end_date: date, run: GarminSyncRun) -> None:
    imported = 0
    for target in date_range(start_date, end_date):
        data = adapter.get_hrv(target)
        if not data:
            continue
        _, created = upsert_by_date(
            session,
            GarminHRVMetric,
            "date",
            target,
            {
                "hrv_average": number_value(data, "lastNightAvg", "hrvAverage", "avg"),
                "hrv_7_day_average": number_value(data, "weeklyAvg", "sevenDayAvg", "hrv7DayAverage"),
                "hrv_status": str_value(data, "status", "hrvStatus"),
                "baseline_low": number_value(data, "baseline.lowUpper", "baselineLow"),
                "baseline_high": number_value(data, "baseline.balancedUpper", "baselineHigh"),
                "raw_json": raw_json(data),
            },
        )
        if created:
            imported += 1
    run.hrv_records_imported += imported
    run.records_imported += imported


def sync_body_battery(session: Session, adapter: GarminClientAdapter, start_date: date, end_date: date, run: GarminSyncRun) -> None:
    imported = 0
    for target in date_range(start_date, end_date):
        raw = adapter.get_body_battery(target)
        items = as_list(raw)
        values = [int_value(as_dict(item), "bodyBatteryValue", "value", "bodyBattery") for item in items]
        values = [value for value in values if value is not None]
        if not values:
            data = as_dict(raw)
            high = int_value(data, "bodyBatteryHigh", "high")
            low = int_value(data, "bodyBatteryLow", "low")
        else:
            high, low = max(values), min(values)
        if not values and high is None and low is None:
            continue
        _, created = upsert_by_date(
            session,
            GarminBodyBatteryMetric,
            "date",
            target,
            {
                "body_battery_high": high,
                "body_battery_low": low,
                "body_battery_morning": values[0] if values else int_value(as_dict(raw), "bodyBatteryMorning"),
                "body_battery_evening": values[-1] if values else int_value(as_dict(raw), "bodyBatteryEvening"),
                "raw_json": raw_json(raw),
            },
        )
        if created:
            imported += 1
    run.body_battery_records_imported += imported
    run.records_imported += imported


def sync_stress(session: Session, adapter: GarminClientAdapter, start_date: date, end_date: date, run: GarminSyncRun) -> None:
    imported = 0
    for target in date_range(start_date, end_date):
        data = adapter.get_stress(target)
        if not data:
            continue
        _, created = upsert_by_date(
            session,
            GarminStressMetric,
            "date",
            target,
            {
                "average_stress": number_value(data, "avgStressLevel", "averageStress", "averageStressLevel"),
                "max_stress": number_value(data, "maxStressLevel", "maxStress"),
                "rest_stress_duration_seconds": int_value(data, "restStressDuration", "restStressDurationSeconds"),
                "low_stress_duration_seconds": int_value(data, "lowStressDuration", "lowStressDurationSeconds"),
                "medium_stress_duration_seconds": int_value(data, "mediumStressDuration", "mediumStressDurationSeconds"),
                "high_stress_duration_seconds": int_value(data, "highStressDuration", "highStressDurationSeconds"),
                "raw_json": raw_json(data),
            },
        )
        if created:
            imported += 1
    run.records_imported += imported


def sync_body(session: Session, adapter: GarminClientAdapter, start_date: date, end_date: date, run: GarminSyncRun) -> None:
    imported = 0
    for target in date_range(start_date, end_date):
        raw = adapter.get_body(target)
        data = as_dict(as_list(raw)[0] if isinstance(raw, list) and raw else raw)
        if not data:
            continue
        _, created = upsert_by_date(
            session,
            GarminBodyMetric,
            "date",
            date_from_data(data, "date", "calendarDate", "sampleDate", default=target) or target,
            {
                "weight": number_value(data, "weight", "weightInPounds", "weightInGrams"),
                "weight_unit": "g" if number_value(data, "weightInGrams") is not None else "lb",
                "body_fat": number_value(data, "bodyFat", "bodyFatPercentage"),
                "bmi": number_value(data, "bmi"),
                "hydration": number_value(data, "hydration", "water"),
                "raw_json": raw_json(raw),
            },
        )
        if created:
            imported += 1
    run.body_records_imported += imported
    run.records_imported += imported


def sync_devices(session: Session, adapter: GarminClientAdapter, run: GarminSyncRun) -> None:
    devices = adapter.get_devices()
    imported = 0
    for data in devices:
        device_id = str_value(data, "deviceId", "id", "unitId") or str_value(data, "displayName", "deviceName")
        if not device_id:
            continue
        existing = session.exec(select(GarminDeviceSummary).where(GarminDeviceSummary.device_id == device_id)).first()
        record = existing or GarminDeviceSummary(device_id=device_id)
        record.device_name = str_value(data, "displayName", "deviceName", "name")
        record.device_type = str_value(data, "deviceType", "type")
        record.last_sync_time = parse_datetime_value(nested_get(data, "lastSyncTime", "lastUploadTime", "last_sync_time"))
        record.raw_json = raw_json(data)
        record.updated_at = utc_now()
        session.add(record)
        session.commit()
        if existing is None:
            imported += 1
    run.records_imported += imported


def sync_vo2max(session: Session, adapter: GarminClientAdapter, start_date: date, end_date: date, run: GarminSyncRun) -> None:
    raw = adapter.get_vo2max(start_date, end_date)
    imported = 0
    items = as_list(raw)
    for item in items:
        data = as_dict(item)
        value = number_value(data, "vo2Max", "vo2MaxValue", "generic.vo2Max", "vO2MaxValue")
        if value is None:
            continue
        date_value = date_from_data(data, "calendarDate", "date", "timestamp", default=end_date) or end_date
        _, created = upsert_vo2max(
            session,
            date_value=date_value,
            value=value,
            sport=str_value(data, "sport", "activityType", "activityType.typeKey"),
            source="performance_stats",
            garmin_activity_id=str_value(data, "activityId", "garminActivityId"),
            raw=data,
            confidence=0.8,
        )
        if created:
            imported += 1
    run.vo2max_records_imported += imported
    run.records_imported += imported
    if imported == 0:
        # Activity-linked VO2 max may still have been imported during activity sync.
        existing = session.exec(select(GarminVO2MaxMetric).where(GarminVO2MaxMetric.date >= start_date, GarminVO2MaxMetric.date <= end_date)).first()
        if existing is None:
            record_system_log(session, level="warning", module="fitness", message="Garmin did not return VO2 max data", details={"start_date": start_date.isoformat(), "end_date": end_date.isoformat()})
            create_garmin_review_once(session, source_object_type="garmin_vo2max", title="Garmin did not return VO2 max", description="The sync completed, but Garmin Connect did not return VO2 max data for the selected window.")


def sync_category(session: Session, sync_type: str, *, email: str | None = None, password: str | None = None) -> GarminSyncRun:
    settings = get_fitness_settings(session)
    run = create_sync_run(session, sync_type)
    integration = get_or_create_integration(session)
    try:
        adapter, integration, session_json = get_authenticated_client(session, email=email, password=password)
        if email:
            integration.garmin_account_email = email
        if password:
            integration.encrypted_password = encrypt_session_json(password)
            integration.auth_storage_mode = "encrypted_credentials"
        if session_json:
            integration.encrypted_session_json = encrypt_session_json(session_json)
            if integration.auth_storage_mode != "encrypted_credentials":
                integration.auth_storage_mode = "encrypted_session"
        integration.status = "connected"
        integration.last_sync_at = utc_now()
        integration.last_error = None
        session.add(integration)
        session.commit()
    except (GarminAuthError, GarminClientError) as exc:
        mark_integration_error(session, integration, str(exc))
        return finish_sync_run(session, run, status="failed", error=str(exc))

    today = date.today()
    activity_start = today - timedelta(days=settings.garmin_sync_window_activities_days)
    health_start = today - timedelta(days=settings.garmin_sync_window_health_days)
    body_start = today - timedelta(days=settings.garmin_sync_window_body_days)
    vo2_start = today - timedelta(days=settings.garmin_sync_window_vo2max_days)
    errors: list[str] = []

    def run_step(name: str, callback) -> None:
        if sync_type not in {"all", name}:
            return
        flag_name = f"garmin_sync_{name}_enabled"
        if not is_feature_enabled(session, flag_name, default=True):
            return
        try:
            callback()
        except Exception as exc:
            errors.append(f"{name}: {exc}")
            record_system_log(session, level="warning", module="fitness", message=f"Garmin {name} sync unavailable", details={"error": str(exc)})

    run_step("activities", lambda: sync_activities(session, adapter, activity_start, today, run))
    run_step("daily_steps", lambda: sync_daily_steps(session, adapter, health_start, today, run))
    run_step("daily_health", lambda: sync_daily_health(session, adapter, health_start, today, run))
    run_step("sleep", lambda: sync_sleep(session, adapter, health_start, today, run))
    run_step("recovery", lambda: sync_recovery(session, adapter, health_start, today, run))
    run_step("hrv", lambda: sync_hrv(session, adapter, health_start, today, run))
    run_step("body_battery", lambda: sync_body_battery(session, adapter, health_start, today, run))
    run_step("stress", lambda: sync_stress(session, adapter, health_start, today, run))
    run_step("body", lambda: sync_body(session, adapter, body_start, today, run))
    run_step("devices", lambda: sync_devices(session, adapter, run))
    run_step("vo2max", lambda: sync_vo2max(session, adapter, vo2_start, today, run))

    run.updated_at = utc_now()
    status_value = "completed" if not errors else ("completed" if run.records_imported > 0 else "failed")
    error_message = "; ".join(errors)[:4000] if errors else None
    integration.last_sync_at = utc_now()
    if status_value == "completed":
        integration.last_successful_sync_at = utc_now()
    integration.last_error = error_message
    integration.status = "connected" if status_value == "completed" else "error"
    session.add(integration)
    session.add(run)
    session.commit()
    recalculate_weekly_metrics(session, week_start_for(today))
    record_audit_log(session, actor="import", module="fitness", action="garmin_sync", object_type="garmin_sync_run", object_id=run.id, after=run.model_dump())
    return finish_sync_run(session, run, status=status_value, error=error_message)


def garmin_summary(session: Session, start_date: date, end_date: date) -> GarminSummary:
    steps = list(session.exec(select(GarminDailyStepMetric).where(GarminDailyStepMetric.date >= start_date, GarminDailyStepMetric.date <= end_date).order_by(GarminDailyStepMetric.date)).all())
    latest_steps = session.exec(select(GarminDailyStepMetric).order_by(GarminDailyStepMetric.date.desc(), GarminDailyStepMetric.created_at.desc())).first()
    vo2_history = list(session.exec(select(GarminVO2MaxMetric).order_by(GarminVO2MaxMetric.date.desc(), GarminVO2MaxMetric.created_at.desc()).limit(30)).all())
    latest_vo2 = vo2_history[0] if vo2_history else None
    previous_vo2 = vo2_history[1] if len(vo2_history) > 1 else None
    total_steps = sum(item.steps for item in steps)
    average_steps = round(total_steps / len(steps), 1) if steps else None
    recent_steps = list(session.exec(select(GarminDailyStepMetric).order_by(GarminDailyStepMetric.date.desc()).limit(7)).all())
    seven_day_average = round(sum(item.steps for item in recent_steps) / len(recent_steps), 1) if recent_steps else None
    return GarminSummary(
        start_date=start_date,
        end_date=end_date,
        latest_vo2_max=latest_vo2,
        previous_vo2_max=previous_vo2,
        vo2_max_change=round(latest_vo2.vo2_max - previous_vo2.vo2_max, 1) if latest_vo2 and previous_vo2 else None,
        latest_steps=latest_steps,
        weekly_steps_total=total_steps,
        weekly_steps_average=average_steps,
        seven_day_average_steps=seven_day_average,
        highest_step_day=max(steps, key=lambda item: item.steps) if steps else None,
        lowest_step_day=min(steps, key=lambda item: item.steps) if steps else None,
        step_goal_days_hit=len([item for item in steps if item.step_goal is not None and item.steps >= item.step_goal]),
        latest_sleep=session.exec(select(GarminSleepMetric).order_by(GarminSleepMetric.sleep_date.desc())).first(),
        latest_recovery=session.exec(select(GarminRecoveryMetric).order_by(GarminRecoveryMetric.date.desc())).first(),
        latest_daily_health=session.exec(select(GarminDailyHealthMetric).order_by(GarminDailyHealthMetric.date.desc())).first(),
        latest_hrv=session.exec(select(GarminHRVMetric).order_by(GarminHRVMetric.date.desc())).first(),
        latest_body_battery=session.exec(select(GarminBodyBatteryMetric).order_by(GarminBodyBatteryMetric.date.desc())).first(),
        latest_stress=session.exec(select(GarminStressMetric).order_by(GarminStressMetric.date.desc())).first(),
        latest_body=session.exec(select(GarminBodyMetric).order_by(GarminBodyMetric.date.desc())).first(),
        latest_activity=session.exec(select(GarminActivityImport).order_by(GarminActivityImport.start_time.desc())).first(),
        activities_imported_count=len(list(session.exec(select(GarminActivityImport).where(GarminActivityImport.start_time >= datetime.combine(start_date, datetime.min.time()), GarminActivityImport.start_time <= datetime.combine(end_date, datetime.max.time()))).all())),
        daily_steps=steps,
        vo2_max_history=vo2_history,
    )


def update_weekly_snapshot_with_garmin(session: Session, week_start: date) -> None:
    start = week_start_for(week_start)
    end = start + timedelta(days=6)
    snapshot = recalculate_weekly_metrics(session, start)
    summary = garmin_summary(session, start, end)
    snapshot.vo2_max_latest = summary.latest_vo2_max.vo2_max if summary.latest_vo2_max else None
    snapshot.vo2_max_previous = summary.previous_vo2_max.vo2_max if summary.previous_vo2_max else None
    snapshot.vo2_max_change = summary.vo2_max_change
    snapshot.daily_steps_latest = summary.latest_steps.steps if summary.latest_steps else None
    snapshot.weekly_steps_total = summary.weekly_steps_total
    snapshot.weekly_steps_average = summary.weekly_steps_average
    snapshot.step_goal_days_hit = summary.step_goal_days_hit
    snapshot.average_sleep_seconds = _avg_int([item.duration_seconds for item in session.exec(select(GarminSleepMetric).where(GarminSleepMetric.sleep_date >= start, GarminSleepMetric.sleep_date <= end)).all()])
    snapshot.average_resting_heart_rate = _avg_float([item.resting_heart_rate for item in session.exec(select(GarminDailyHealthMetric).where(GarminDailyHealthMetric.date >= start, GarminDailyHealthMetric.date <= end)).all()])
    snapshot.average_stress = _avg_float([item.average_stress for item in session.exec(select(GarminStressMetric).where(GarminStressMetric.date >= start, GarminStressMetric.date <= end)).all()])
    snapshot.average_body_battery_low = _avg_float([item.body_battery_low for item in session.exec(select(GarminBodyBatteryMetric).where(GarminBodyBatteryMetric.date >= start, GarminBodyBatteryMetric.date <= end)).all()])
    snapshot.average_training_readiness = _avg_float([item.training_readiness for item in session.exec(select(GarminRecoveryMetric).where(GarminRecoveryMetric.date >= start, GarminRecoveryMetric.date <= end)).all()])
    snapshot.activities_imported_count = summary.activities_imported_count
    snapshot.updated_at = utc_now()
    session.add(snapshot)
    session.commit()


def _avg_float(values: list[float | int | None]) -> float | None:
    clean = [float(value) for value in values if value is not None]
    return round(sum(clean) / len(clean), 1) if clean else None


def _avg_int(values: list[int | None]) -> int | None:
    result = _avg_float(values)
    return int(round(result)) if result is not None else None


def detect_garmin_recovery_conflicts(session: Session, *, start_date: date, end_date: date) -> list[ScheduleConflict]:
    settings = get_fitness_settings(session)
    if not settings.garmin_use_recovery_metrics_in_scheduling_conflicts:
        return []
    hard_runs = list(
        session.exec(
            select(RunningWorkout).where(
                RunningWorkout.planned_date >= start_date,
                RunningWorkout.planned_date <= end_date,
                RunningWorkout.status.in_(["planned", "scheduled"]),
            )
        ).all()
    )
    candidates: list[ScheduleConflictCreate] = []
    for workout in hard_runs:
        hard = workout.planned_intensity == "hard" or workout.workout_type in {"tempo", "intervals", "race", "long_run"}
        if not hard:
            continue
        recovery = session.exec(select(GarminRecoveryMetric).where(GarminRecoveryMetric.date == workout.planned_date)).first()
        sleep = session.exec(select(GarminSleepMetric).where(GarminSleepMetric.sleep_date == workout.planned_date)).first()
        battery = session.exec(select(GarminBodyBatteryMetric).where(GarminBodyBatteryMetric.date == workout.planned_date)).first()
        stress = session.exec(select(GarminStressMetric).where(GarminStressMetric.date == workout.planned_date)).first()
        reasons: list[str] = []
        if recovery and recovery.training_readiness is not None and recovery.training_readiness < settings.garmin_low_readiness_threshold:
            reasons.append(f"training readiness is {recovery.training_readiness}")
        if sleep and sleep.duration_seconds is not None and sleep.duration_seconds < settings.garmin_low_sleep_threshold_hours * 3600:
            reasons.append("sleep duration is below the configured threshold")
        if battery and battery.body_battery_morning is not None and battery.body_battery_morning < settings.garmin_low_body_battery_threshold:
            reasons.append(f"morning Body Battery is {battery.body_battery_morning}")
        if stress and stress.average_stress is not None and stress.average_stress >= 60:
            reasons.append("average stress is elevated")
        if reasons:
            candidates.append(
                ScheduleConflictCreate(
                    date=workout.planned_date,
                    conflict_type="category_limit_exceeded",
                    severity="warning",
                    title="Recovery metrics suggest reviewing intense training",
                    description="Recovery metrics suggest this may be a harder day for intense training: " + "; ".join(reasons) + ".",
                    source_module="fitness",
                    source_object_type="running_workout",
                    source_object_id=workout.id,
                )
            )
        steps = session.exec(select(GarminDailyStepMetric).where(GarminDailyStepMetric.date == workout.planned_date)).first()
        if steps and steps.steps >= settings.garmin_high_steps_hard_workout_warning_threshold:
            candidates.append(
                ScheduleConflictCreate(
                    date=workout.planned_date,
                    conflict_type="overbooked_day",
                    severity="info",
                    title="High step day with intense workout",
                    description="Garmin steps are already high for a day with an intense planned workout.",
                    source_module="fitness",
                    source_object_type="running_workout",
                    source_object_id=workout.id,
                )
            )
    low_step_days = [
        item
        for item in session.exec(select(GarminDailyStepMetric).where(GarminDailyStepMetric.date >= start_date, GarminDailyStepMetric.date <= end_date)).all()
        if item.steps < settings.garmin_low_steps_warning_threshold
    ]
    if len(low_step_days) >= 3:
        candidates.append(
            ScheduleConflictCreate(
                date=end_date,
                conflict_type="other",
                severity="info",
                title="Several low-step days this week",
                description="Several Garmin step days are below the configured low-step threshold. Use this only as planning context.",
                source_module="fitness",
                source_object_type="garmin_daily_steps",
            )
        )
    return [create_or_keep_conflict(session, payload) for payload in candidates]
