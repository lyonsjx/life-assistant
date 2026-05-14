from __future__ import annotations

from datetime import date, timedelta

from sqlmodel import Field, SQLModel, Session, select

from ..core.review_queue import create_review_item
from ..core.system_log import record_system_log
from ..models import FitnessPlan, LiftingWorkout, RunningWorkout, ScheduleRequest, TimeBlock, utc_now
from ..scheduling.time_utils import week_start_for


class FitnessPlacementSmokeResult(SQLModel):
    status: str = "ok"
    active_plan_exists: bool = False
    planned_workouts_count: int = 0
    schedule_requests_count: int = 0
    time_blocks_count: int = 0
    failures: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    checked_at: str = Field(default_factory=lambda: utc_now().isoformat())


def _workouts_for_window(session: Session, start: date, end: date) -> tuple[list[RunningWorkout], list[LiftingWorkout]]:
    runs = list(
        session.exec(
            select(RunningWorkout).where(
                RunningWorkout.planned_date >= start,
                RunningWorkout.planned_date <= end,
                RunningWorkout.status.in_(["planned", "scheduled"]),
            )
        ).all()
    )
    lifts = list(
        session.exec(
            select(LiftingWorkout).where(
                LiftingWorkout.planned_date >= start,
                LiftingWorkout.planned_date <= end,
                LiftingWorkout.status.in_(["planned", "scheduled"]),
            )
        ).all()
    )
    return runs, lifts


def _request_for_workout(session: Session, workout: RunningWorkout | LiftingWorkout, source_object_type: str) -> ScheduleRequest | None:
    if workout.schedule_request_id is not None:
        request = session.get(ScheduleRequest, workout.schedule_request_id)
        if request is not None:
            return request
    if workout.id is None:
        return None
    return session.exec(
        select(ScheduleRequest).where(
            ScheduleRequest.source_module == "fitness",
            ScheduleRequest.source_object_type == source_object_type,
            ScheduleRequest.source_object_id == workout.id,
            ScheduleRequest.status.in_(["pending", "scheduled"]),
        )
    ).first()


def _block_for_workout(session: Session, workout: RunningWorkout | LiftingWorkout, request: ScheduleRequest | None) -> TimeBlock | None:
    block_id = workout.planner_time_block_id or (request.generated_time_block_id if request else None)
    if block_id is None:
        return None
    block = session.get(TimeBlock, block_id)
    if block is None or block.status in {"cancelled", "skipped", "archived"}:
        return None
    return block


def run_fitness_placement_smoke(session: Session, *, create_reviews: bool = False) -> FitnessPlacementSmokeResult:
    start = week_start_for(date.today())
    end = start + timedelta(days=13)
    active_plan = session.exec(select(FitnessPlan).where(FitnessPlan.status == "active").order_by(FitnessPlan.created_at.desc())).first()
    runs, lifts = _workouts_for_window(session, start, end)
    warnings: list[str] = []
    failures: list[str] = []
    request_count = 0
    block_count = 0

    for workout, source_type in [(run, "RunningWorkout") for run in runs] + [(lift, "LiftingWorkout") for lift in lifts]:
        request = _request_for_workout(session, workout, source_type)
        if request is None:
            warnings.append(f"{workout.title} on {workout.planned_date.isoformat()} has no ScheduleRequest yet.")
            continue
        request_count += 1
        block = _block_for_workout(session, workout, request)
        if request.status == "scheduled" and block is None:
            failures.append(f"{workout.title} has a scheduled request but no visible Planner block.")
        elif block is None:
            warnings.append(f"{workout.title} is queued but has not landed on Planner yet.")
        else:
            block_count += 1

    status = "error" if failures else "warning" if warnings else "ok"
    result = FitnessPlacementSmokeResult(
        status=status,
        active_plan_exists=active_plan is not None,
        planned_workouts_count=len(runs) + len(lifts),
        schedule_requests_count=request_count,
        time_blocks_count=block_count,
        failures=failures,
        warnings=warnings,
    )
    if create_reviews and status != "ok":
        create_review_item(
            session,
            source_module="fitness",
            source_object_type="fitness_placement_smoke",
            source_object_id=active_plan.id if active_plan else None,
            title="Fitness workouts are not fully reaching Planner",
            description="Fitness placement check found workout scheduling gaps. Open Fitness to review planned workouts and schedule requests.",
            severity="important" if failures else "warning",
            action_url="/fitness",
        )
    record_system_log(
        session,
        level="error" if status == "error" else "warning" if status == "warning" else "info",
        module="fitness",
        message="Fitness placement smoke check completed",
        details=result.model_dump(),
    )
    return result
