from __future__ import annotations

from datetime import date, timedelta

from sqlmodel import Session, select

from ..models import LiftingWorkout, RunningWorkout, ScheduleRequest, ScheduleRequestCreate, TimeBlock, utc_now
from ..scheduling.schedule_requests import create_schedule_request


INACTIVE_BLOCK_STATUSES = {"cancelled", "skipped", "archived"}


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
        workout = session.get(LiftingWorkout, request.source_object_id)
        if workout is not None:
            workout.planner_time_block_id = block.id
            workout.status = "scheduled"
            workout.updated_at = utc_now()
            session.add(workout)
    session.commit()


def create_next_week_fitness_requests(session: Session, *, week_start: date) -> int:
    end = week_start + timedelta(days=6)
    created = 0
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
    repaired = 0
    workouts = list(
        session.exec(
            select(LiftingWorkout).where(
                LiftingWorkout.planned_date >= start_date,
                LiftingWorkout.planned_date <= end_date,
                LiftingWorkout.status.in_(["planned", "scheduled"]),
            )
        ).all()
    )
    for workout in workouts:
        request = session.get(ScheduleRequest, workout.schedule_request_id) if workout.schedule_request_id is not None else None
        block = None
        if workout.planner_time_block_id is not None:
            block = session.get(TimeBlock, workout.planner_time_block_id)
        if block is None and request is not None:
            block = _active_generated_block(session, request)
        if block is not None and block.status not in INACTIVE_BLOCK_STATUSES:
            continue
        create_lifting_schedule_request(session, workout)
        repaired += 1
    if repaired:
        process_pending_requests(session, start_date=start_date, end_date=end_date)
    return repaired
