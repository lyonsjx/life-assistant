from __future__ import annotations

import re
from datetime import date, timedelta

from sqlmodel import Session, select

from ..models import (
    DailyPlan,
    LiftingWorkout,
    LiftingWorkoutTemplate,
    RunningWorkout,
    ScheduleRequest,
    ScheduleRequestCreate,
    TimeBlock,
    WeeklyPlan,
    utc_now,
)
from ..scheduling.schedule_requests import create_schedule_request


INACTIVE_BLOCK_STATUSES = {"cancelled", "skipped", "archived"}
ACTIVE_WORKOUT_STATUSES = {"planned", "scheduled", "completed"}
POWERLIFTING_TEMPLATE_WEEKDAYS = {
    "lower_a": 0,
    "upper_a": 1,
    "lower_b": 3,
    "upper_b": 4,
    "push": 0,
    "pull": 1,
    "legs": 3,
    "upper": 4,
}
DAY_PREFIX_PATTERN = re.compile(
    r"^\s*(mon(?:day)?|tue(?:s|sday)?|wed(?:s|nesday)?|thu(?:r|rs|rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)\s*(?:[—\-:]\s+)(.+)$",
    re.IGNORECASE,
)


def _existing_request(session: Session, *, source_object_type: str, source_object_id: int | None) -> ScheduleRequest | None:
    if source_object_id is None:
        return None
    return session.exec(
        select(ScheduleRequest).where(
            ScheduleRequest.source_module == "fitness",
            ScheduleRequest.source_object_type == source_object_type,
            ScheduleRequest.source_object_id == source_object_id,
            ScheduleRequest.status.in_(["pending", "scheduled"]),
        )
    ).first()


def _active_generated_block(session: Session, request: ScheduleRequest) -> TimeBlock | None:
    if request.generated_time_block_id is not None:
        block = session.get(TimeBlock, request.generated_time_block_id)
        if block is not None and block.status not in INACTIVE_BLOCK_STATUSES:
            return block
    if request.id is None:
        return None
    return session.exec(
        select(TimeBlock)
        .where(
            TimeBlock.source_schedule_request_id == request.id,
            TimeBlock.status.notin_(list(INACTIVE_BLOCK_STATUSES)),
        )
        .order_by(TimeBlock.created_at.desc())
    ).first()


def deduplicate_lifting_workout_time_blocks(
    session: Session,
    *,
    start: date | None = None,
    end: date | None = None,
) -> int:
    """Keep one Planner block per lifting workout and cancel stale copies.

    Earlier concurrent Planner refreshes could materialize several blocks for
    one ScheduleRequest. The workout, its request, and the canonical block are
    now reconciled here without touching the workout's set logs or history.
    """
    statement = select(TimeBlock).where(TimeBlock.source_type == "LiftingWorkout")
    if start is not None:
        statement = statement.where(TimeBlock.date >= start)
    if end is not None:
        statement = statement.where(TimeBlock.date <= end)

    blocks_by_workout: dict[int, list[TimeBlock]] = {}
    for block in session.exec(statement.order_by(TimeBlock.source_id, TimeBlock.created_at, TimeBlock.id)).all():
        if block.source_id is not None:
            blocks_by_workout.setdefault(block.source_id, []).append(block)

    cancelled = 0
    changed = False
    for workout_id, blocks in blocks_by_workout.items():
        active_blocks = [block for block in blocks if block.status not in INACTIVE_BLOCK_STATUSES]
        if len(active_blocks) <= 1:
            continue

        workout = session.get(LiftingWorkout, workout_id)
        if workout is None:
            continue
        request = session.get(ScheduleRequest, workout.schedule_request_id) if workout.schedule_request_id is not None else None

        canonical: TimeBlock | None = None
        if workout.status == "completed":
            canonical = next((block for block in active_blocks if block.status == "completed"), None)
        preferred_ids = [workout.planner_time_block_id, request.generated_time_block_id if request is not None else None]
        if canonical is None:
            canonical = next((block for block_id in preferred_ids if block_id is not None for block in active_blocks if block.id == block_id), None)
        if canonical is None:
            canonical = max(active_blocks, key=lambda block: (block.updated_at or block.created_at, block.id or 0))
        if request is None and canonical.source_schedule_request_id is not None:
            request = session.get(ScheduleRequest, canonical.source_schedule_request_id)

        for block in active_blocks:
            if block.id == canonical.id:
                continue
            block.status = "cancelled"
            block.updated_at = utc_now()
            session.add(block)
            cancelled += 1
            changed = True

        template = session.get(LiftingWorkoutTemplate, workout.workout_template_id) if workout.workout_template_id is not None else None
        weekly_plan = _get_or_create_weekly_plan_without_commit(session, workout.planned_date)
        daily_plan = _get_or_create_daily_plan_without_commit(session, weekly_plan, workout.planned_date)
        canonical.title = _clean_template_title(template.name if template is not None else workout.title)
        canonical.category = "fitness"
        canonical.date = workout.planned_date
        canonical.day_of_week = workout.planned_date.weekday()
        canonical.weekly_plan_id = weekly_plan.id
        canonical.daily_plan_id = daily_plan.id
        canonical.status = "completed" if workout.status == "completed" else "scheduled"
        canonical.updated_at = utc_now()
        session.add(canonical)
        workout.planner_time_block_id = canonical.id
        if request is not None:
            workout.schedule_request_id = request.id
        workout.updated_at = utc_now()
        session.add(workout)
        if request is not None:
            request.title = canonical.title
            request.earliest_date = workout.planned_date
            request.latest_date = workout.planned_date
            request.preferred_days = str(workout.planned_date.weekday())
            request.status = "completed" if workout.status == "completed" else "scheduled"
            request.generated_time_block_id = canonical.id
            request.updated_at = utc_now()
            canonical.source_schedule_request_id = request.id
            session.add(canonical)
            session.add(request)
        changed = True

    if changed:
        session.commit()
    return cancelled


def _reset_stale_scheduled_request(session: Session, request: ScheduleRequest) -> bool:
    if request.status != "scheduled":
        return False
    if _active_generated_block(session, request) is not None:
        return False
    request.status = "pending"
    request.generated_time_block_id = None
    request.updated_at = utc_now()
    session.add(request)
    return True


def _week_start(value: date) -> date:
    return value - timedelta(days=value.weekday())


def _get_or_create_weekly_plan_without_commit(session: Session, target_date: date) -> WeeklyPlan:
    week_start = _week_start(target_date)
    plan = session.exec(select(WeeklyPlan).where(WeeklyPlan.week_start == week_start)).first()
    if plan is None:
        plan = WeeklyPlan(week_start=week_start)
        session.add(plan)
        session.flush()
    return plan


def _get_or_create_daily_plan_without_commit(session: Session, weekly_plan: WeeklyPlan, target_date: date) -> DailyPlan:
    plan = session.exec(select(DailyPlan).where(DailyPlan.date == target_date)).first()
    if plan is None:
        plan = DailyPlan(
            weekly_plan_id=weekly_plan.id,
            date=target_date,
            day_of_week=target_date.weekday(),
            status="draft",
        )
        session.add(plan)
        session.flush()
    return plan


def _clean_template_title(title: str) -> str:
    match = DAY_PREFIX_PATTERN.match(title)
    if match:
        return match.group(2).strip()
    return title.strip()


def _weekday_for_lifting_template(template: LiftingWorkoutTemplate) -> int | None:
    focus = (template.focus or "").lower()
    if focus in POWERLIFTING_TEMPLATE_WEEKDAYS:
        return POWERLIFTING_TEMPLATE_WEEKDAYS[focus]
    name = template.name.lower()
    if "lower a" in name or "squat" in name:
        return 0
    if "upper a" in name:
        return 1
    if "lower b" in name or "deadlift" in name:
        return 3
    if "upper b" in name:
        return 4
    if "push" in name:
        return 0
    if "pull" in name:
        return 1
    if "leg" in name:
        return 3
    if re.search(r"\bupper\b", name):
        return 4
    return None


def materialize_missing_lifting_workouts(session: Session, *, start: date | None = None, end: date | None = None) -> int:
    start_date = start or date.today()
    end_date = end or (start_date + timedelta(days=27))
    created = 0
    templates = list(
        session.exec(
            select(LiftingWorkoutTemplate)
            .where(LiftingWorkoutTemplate.active == True)  # noqa: E712
            .order_by(LiftingWorkoutTemplate.id)
        ).all()
    )
    for template in templates:
        if template.id is None:
            continue
        weekday = _weekday_for_lifting_template(template)
        if weekday is None:
            continue
        focus = template.focus or "other"
        target = start_date
        while target <= end_date:
            if target.weekday() != weekday:
                target += timedelta(days=1)
                continue
            week_start = _week_start(target)
            week_end = week_start + timedelta(days=6)
            existing_active = session.exec(
                select(LiftingWorkout).where(
                    LiftingWorkout.planned_date >= week_start,
                    LiftingWorkout.planned_date <= week_end,
                    LiftingWorkout.focus == focus,
                    LiftingWorkout.status.in_(list(ACTIVE_WORKOUT_STATUSES)),
                )
            ).first()
            if existing_active is None:
                workout = LiftingWorkout(
                    workout_template_id=template.id,
                    title=_clean_template_title(template.name),
                    planned_date=target,
                    planned_duration_minutes=60,
                    focus=focus,
                    status="planned",
                    notes="Restored missing workout during lifting planner repair.",
                )
                session.add(workout)
                session.commit()
                session.refresh(workout)
                create_lifting_schedule_request(session, workout)
                created += 1
            target += timedelta(days=1)
    return created


def estimated_run_minutes(workout: RunningWorkout) -> int:
    if workout.planned_duration_minutes:
        return workout.planned_duration_minutes
    if workout.planned_distance:
        return max(20, int(round(workout.planned_distance * 10)))
    return 45


def create_running_schedule_request(session: Session, workout: RunningWorkout, *, flexible: bool = False) -> ScheduleRequest:
    if workout.id is None:
        raise ValueError("Running workout must be saved before scheduling.")
    existing = _existing_request(session, source_object_type="RunningWorkout", source_object_id=workout.id)
    if existing is not None:
        block = _active_generated_block(session, existing)
        if block is not None:
            workout.schedule_request_id = existing.id
            workout.planner_time_block_id = block.id
            workout.status = "scheduled"
            workout.updated_at = utc_now()
            session.add(workout)
            session.commit()
            return existing
        if existing.status == "scheduled":
            existing.status = "pending"
            existing.generated_time_block_id = None
            existing.updated_at = utc_now()
            session.add(existing)
        workout.schedule_request_id = existing.id
        workout.status = "scheduled"
        workout.updated_at = utc_now()
        session.add(workout)
        session.commit()
        return existing
    request = create_schedule_request(
        session,
        ScheduleRequestCreate(
            title=workout.title,
            description=workout.notes,
            source_module="fitness",
            source_object_type="RunningWorkout",
            source_object_id=workout.id,
            requested_category="fitness",
            estimated_minutes=estimated_run_minutes(workout),
            priority="high" if workout.planned_intensity == "hard" or workout.workout_type in {"long_run", "tempo", "intervals"} else "medium",
            rigidity="anchored",
            earliest_date=workout.planned_date,
            latest_date=None if flexible else workout.planned_date,
            preferred_days=str(workout.planned_date.weekday()),
            preferred_time_of_day="afternoon" if workout.planned_intensity == "hard" else "morning",
        ),
        actor="system",
    )
    workout.schedule_request_id = request.id
    workout.status = "scheduled"
    workout.updated_at = utc_now()
    session.add(workout)
    session.commit()
    return request


def create_lifting_schedule_request(session: Session, workout: LiftingWorkout, *, flexible: bool = False) -> ScheduleRequest:
    if workout.id is None:
        raise ValueError("Lifting workout must be saved before scheduling.")
    existing = _existing_request(session, source_object_type="LiftingWorkout", source_object_id=workout.id)
    if existing is not None:
        block = _active_generated_block(session, existing)
        if block is not None:
            sync_lifting_workout_from_time_block(session, block)
            session.commit()
            return existing
        if existing.status == "scheduled":
            existing.status = "pending"
            existing.generated_time_block_id = None
            existing.updated_at = utc_now()
            session.add(existing)
        workout.schedule_request_id = existing.id
        workout.status = "scheduled"
        workout.updated_at = utc_now()
        session.add(workout)
        session.commit()
        return existing
    request = create_schedule_request(
        session,
        ScheduleRequestCreate(
            title=workout.title,
            description=workout.notes,
            source_module="fitness",
            source_object_type="LiftingWorkout",
            source_object_id=workout.id,
            requested_category="fitness",
            estimated_minutes=workout.planned_duration_minutes or 60,
            priority="high" if workout.focus in {"lower", "legs"} else "medium",
            rigidity="anchored",
            earliest_date=workout.planned_date,
            latest_date=None if flexible else workout.planned_date,
            preferred_days=str(workout.planned_date.weekday()),
            preferred_time_of_day="afternoon",
        ),
        actor="system",
    )
    workout.schedule_request_id = request.id
    workout.status = "scheduled"
    workout.updated_at = utc_now()
    session.add(workout)
    session.commit()
    return request


def _request_for_lifting_block(session: Session, workout: LiftingWorkout, block: TimeBlock) -> ScheduleRequest | None:
    candidate_ids = [
        block.source_schedule_request_id,
        workout.schedule_request_id,
    ]
    for request_id in candidate_ids:
        if request_id is None:
            continue
        request = session.get(ScheduleRequest, request_id)
        if request is not None:
            return request
    if workout.id is None:
        return None
    return session.exec(
        select(ScheduleRequest)
        .where(
            ScheduleRequest.source_module == "fitness",
            ScheduleRequest.source_object_type == "LiftingWorkout",
            ScheduleRequest.source_object_id == workout.id,
            ScheduleRequest.status.in_(["pending", "scheduled"]),
        )
        .order_by(ScheduleRequest.created_at.desc())
    ).first()


def _workout_status_from_block(block: TimeBlock) -> str:
    if block.status in {"completed", "skipped", "cancelled", "archived"}:
        return block.status
    return "scheduled"


def sync_lifting_workout_from_time_block(session: Session, block: TimeBlock) -> bool:
    """Keep the lifting workout triplet aligned when a Planner block is edited directly."""
    if block.source_type != "LiftingWorkout" or block.source_id is None:
        return False
    workout = session.get(LiftingWorkout, block.source_id)
    if workout is None:
        return False

    template = session.get(LiftingWorkoutTemplate, workout.workout_template_id) if workout.workout_template_id is not None else None
    target_title = _clean_template_title(template.name if template is not None else workout.title)
    target_focus = template.focus if template is not None else workout.focus
    target_status = _workout_status_from_block(block)
    request = _request_for_lifting_block(session, workout, block)
    weekly_plan = _get_or_create_weekly_plan_without_commit(session, block.date)
    daily_plan = _get_or_create_daily_plan_without_commit(session, weekly_plan, block.date)

    before = {
        "workout_planned_date": workout.planned_date,
        "workout_title": workout.title,
        "workout_focus": workout.focus,
        "workout_status": workout.status,
        "workout_schedule_request_id": workout.schedule_request_id,
        "workout_planner_time_block_id": workout.planner_time_block_id,
        "block_title": block.title,
        "block_day_of_week": block.day_of_week,
        "block_weekly_plan_id": block.weekly_plan_id,
        "block_daily_plan_id": block.daily_plan_id,
        "block_source_schedule_request_id": block.source_schedule_request_id,
        "request_earliest_date": request.earliest_date if request is not None else None,
        "request_latest_date": request.latest_date if request is not None else None,
        "request_preferred_days": request.preferred_days if request is not None else None,
        "request_status": request.status if request is not None else None,
        "request_generated_time_block_id": request.generated_time_block_id if request is not None else None,
    }

    workout.planned_date = block.date
    workout.title = target_title
    workout.focus = target_focus
    workout.status = target_status
    workout.planner_time_block_id = block.id
    if request is not None:
        workout.schedule_request_id = request.id

    block.title = target_title
    block.category = "fitness"
    block.day_of_week = block.date.weekday()
    block.weekly_plan_id = weekly_plan.id
    block.daily_plan_id = daily_plan.id

    if request is not None:
        request.title = target_title
        request.source_module = "fitness"
        request.source_object_type = "LiftingWorkout"
        request.source_object_id = workout.id
        request.requested_category = "fitness"
        request.earliest_date = block.date
        request.latest_date = block.date
        request.preferred_days = str(block.date.weekday())
        request.status = target_status
        request.generated_time_block_id = block.id
        request.updated_at = utc_now()
        block.source_schedule_request_id = request.id
        session.add(request)

    after = {
        "workout_planned_date": workout.planned_date,
        "workout_title": workout.title,
        "workout_focus": workout.focus,
        "workout_status": workout.status,
        "workout_schedule_request_id": workout.schedule_request_id,
        "workout_planner_time_block_id": workout.planner_time_block_id,
        "block_title": block.title,
        "block_day_of_week": block.day_of_week,
        "block_weekly_plan_id": block.weekly_plan_id,
        "block_daily_plan_id": block.daily_plan_id,
        "block_source_schedule_request_id": block.source_schedule_request_id,
        "request_earliest_date": request.earliest_date if request is not None else None,
        "request_latest_date": request.latest_date if request is not None else None,
        "request_preferred_days": request.preferred_days if request is not None else None,
        "request_status": request.status if request is not None else None,
        "request_generated_time_block_id": request.generated_time_block_id if request is not None else None,
    }
    changed = before != after
    if changed:
        now = utc_now()
        workout.updated_at = now
        block.updated_at = now
        if block.sync_to_google_calendar:
            block.google_sync_status = "not_synced"
            block.google_sync_error = None
        session.add(workout)
        session.add(block)
        session.flush()
    return changed


def link_generated_time_block(session: Session, request: ScheduleRequest) -> None:
    if request.generated_time_block_id is None:
        return
    block = session.get(TimeBlock, request.generated_time_block_id)
    if block is None:
        return
    if request.source_object_type == "RunningWorkout" and request.source_object_id is not None:
        workout = session.get(RunningWorkout, request.source_object_id)
        if workout is not None:
            workout.planner_time_block_id = block.id
            workout.status = "scheduled"
            workout.updated_at = utc_now()
            session.add(workout)
    if request.source_object_type == "LiftingWorkout" and request.source_object_id is not None:
        sync_lifting_workout_from_time_block(session, block)
    session.commit()


def create_next_week_fitness_requests(session: Session, *, week_start: date) -> int:
    end = week_start + timedelta(days=6)
    created = materialize_missing_lifting_workouts(session, start=week_start, end=end)
    for workout in session.exec(
        select(RunningWorkout).where(
            RunningWorkout.planned_date >= week_start,
            RunningWorkout.planned_date <= end,
            RunningWorkout.status.in_(["planned", "scheduled"]),
            RunningWorkout.planner_time_block_id == None,  # noqa: E711
        )
    ).all():
        create_running_schedule_request(session, workout)
        created += 1
    lifting_week = list(session.exec(
        select(LiftingWorkout).where(
            LiftingWorkout.planned_date >= week_start,
            LiftingWorkout.planned_date <= end,
            LiftingWorkout.status.in_(["planned", "scheduled"]),
        )
        .order_by(LiftingWorkout.planned_date, LiftingWorkout.created_at)
    ).all())
    def has_active_lifting_request_or_block(workout: LiftingWorkout) -> bool:
        if workout.planner_time_block_id is not None:
            block = session.get(TimeBlock, workout.planner_time_block_id)
            if block is not None and block.status not in INACTIVE_BLOCK_STATUSES:
                return True
        if workout.schedule_request_id is not None:
            request = session.get(ScheduleRequest, workout.schedule_request_id)
            if request is not None:
                if _reset_stale_scheduled_request(session, request):
                    workout.planner_time_block_id = None
                    workout.status = "scheduled"
                    workout.updated_at = utc_now()
                    session.add(workout)
                    session.flush()
                    return True
                if request.status == "pending":
                    return True
                if request.status == "scheduled" and _active_generated_block(session, request) is not None:
                    return True
        return False

    handled_lifting_focuses = {
        workout.focus
        for workout in lifting_week
        if workout.fitness_plan_id is None and has_active_lifting_request_or_block(workout)
    }
    for workout in lifting_week:
        if has_active_lifting_request_or_block(workout):
            continue
        if workout.fitness_plan_id is None and workout.focus in handled_lifting_focuses:
            continue
        create_lifting_schedule_request(session, workout)
        if workout.fitness_plan_id is None:
            handled_lifting_focuses.add(workout.focus)
        created += 1
    return created


def repair_lifting_planner_blocks(session: Session, *, start: date | None = None, end: date | None = None) -> int:
    from ..scheduling.planner_engine import process_pending_requests

    start_date = start or date.today()
    end_date = end or (start_date + timedelta(days=27))
    duplicates_cancelled = deduplicate_lifting_workout_time_blocks(session, start=start_date, end=end_date)
    repaired = materialize_missing_lifting_workouts(session, start=start_date, end=end_date)
    needs_processing = repaired > 0
    workouts = list(
        session.exec(
            select(LiftingWorkout).where(
                LiftingWorkout.planned_date >= start_date,
                LiftingWorkout.planned_date <= end_date,
                LiftingWorkout.status.in_(["planned", "scheduled"]),
            )
        ).all()
    )
    synced = 0
    for workout in workouts:
        request = session.get(ScheduleRequest, workout.schedule_request_id) if workout.schedule_request_id is not None else None
        block = None
        if workout.planner_time_block_id is not None:
            block = session.get(TimeBlock, workout.planner_time_block_id)
        if block is None and request is not None:
            block = _active_generated_block(session, request)
        if block is not None and block.status not in INACTIVE_BLOCK_STATUSES:
            if sync_lifting_workout_from_time_block(session, block):
                synced += 1
            continue
        if request is not None and request.status == "pending":
            needs_processing = True
            continue
        create_lifting_schedule_request(session, workout)
        repaired += 1
        needs_processing = True
    if needs_processing:
        process_pending_requests(session, start_date=start_date, end_date=end_date)
    elif synced:
        session.commit()
    return duplicates_cancelled + repaired + synced
