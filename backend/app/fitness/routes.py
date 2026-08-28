from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..core.review_queue import create_review_item
from ..core.system_log import record_system_log
from ..config import app_env
from ..database import get_session
from ..models import (
    FitnessDashboardSummary,
    FitnessDefaultHybridPlanRequest,
    FitnessMetricSnapshot,
    FitnessMetricSnapshotRead,
    FitnessPlan,
    FitnessPlanCreate,
    FitnessPlanRead,
    FitnessPlanUpdate,
    FitnessSettings,
    FitnessSettingsRead,
    FitnessSettingsUpdate,
    AllTimePR,
    ExerciseHistoryPoint,
    HeadlineStats,
    LiftingExerciseTemplate,
    LiftingExerciseTemplateCreate,
    LiftingExerciseTemplateRead,
    LiftingExerciseTemplateUpdate,
    LiftingPlanPrescription,
    LiftingSetLog,
    LiftingSetLogCreate,
    LiftingSetLogRead,
    LiftingSetLogUpdate,
    LiftingWorkout,
    LiftingWorkoutCreate,
    LiftingWorkoutRead,
    LiftingWorkoutTemplate,
    LiftingWorkoutTemplateCreate,
    LiftingWorkoutTemplateDetail,
    LiftingWorkoutTemplateRead,
    LiftingWorkoutTemplateUpdate,
    LiftingWorkoutUpdate,
    PRRecord,
    ReviewItem,
    RunLog,
    RunLogCreate,
    RunLogRead,
    RunLogUpdate,
    RunningWorkout,
    RunningWorkoutCreate,
    RunningWorkoutRead,
    RunningWorkoutUpdate,
    ScheduleConflict,
    ScheduleRequest,
    ScheduleRequestRead,
    TimeBlock,
    WeeklyExerciseSummary,
    WorkoutSummary,
    utc_now,
)
from ..scheduling.planner_engine import process_pending_requests
from .garmin.routes import router as garmin_router
from .garmin.sync import garmin_summary
from .metrics import recalculate_weekly_metrics, week_start_for
from .plan_import import (
    CANCELLED_DUPLICATE_NOTE,
    ImportSummary,
    cancel_lifting_workout_triplet,
    clean_template_title,
    duplicate_lifting_workouts_for_focus_week,
    estimate_template_duration,
    import_parsed_plan,
    linked_time_blocks_for_lifting_workout,
    linked_time_block_for_lifting_workout,
    parse_workout_plan_file,
)
from .progress import all_time_prs, exercise_history, exercise_weekly_summary, headline_stats, list_tracked_exercises, recent_prs, total_weekly_tonnage, workout_summary
from .scheduling_hooks import (
    create_lifting_schedule_request,
    create_next_week_fitness_requests,
    create_running_schedule_request,
)
from ..scheduling.schedule_requests import convert_request_to_time_block, day_blocks, get_or_create_daily_plan, get_or_create_weekly_plan
from ..scheduling.time_utils import minutes_from_time, overlaps
from .seed import seed_default_fitness_data, seed_demo_workout
from .smoke import FitnessPlacementSmokeResult, run_fitness_placement_smoke


router = APIRouter(prefix="/fitness", tags=["fitness"])
router.include_router(garmin_router)
PLAN_IMPORT_DIR = Path(__file__).resolve().parent / "plan-imports"


class LiftingTopSetRead(BaseModel):
    exercise_name: str
    reps: int | None = None
    weight: float | None = None
    weight_unit: str = "lb"


class LiftingWorkoutSummaryRead(BaseModel):
    total_volume: float = 0
    top_sets: list[LiftingTopSetRead] = Field(default_factory=list)
    elapsed_seconds: int = 0
    set_count: int = 0
    exercise_count: int = 0
    pr_hits: list[str] = Field(default_factory=list)


class LiftingProgressWeekRead(BaseModel):
    week_start: date
    top_weight: float | None = None
    top_reps: int | None = None
    top_e1rm: float | None = None
    tonnage: float = 0
    session_count: int = 0
    pr_count: int = 0


class LiftingProgressExerciseRead(BaseModel):
    exercise_name: str
    weekly: list[LiftingProgressWeekRead] = Field(default_factory=list)


class LiftingWorkoutRescheduleRequest(BaseModel):
    planned_date: date
    start_time: time | None = None
    end_time: time | None = None
    notes_for_change: str | None = Field(default=None, max_length=500)
    target_date_conflict_strategy: Literal["keep", "swap", "replace"] = "keep"
    swap_with_lifting_workout_id: int | None = None


class LiftingWorkoutFromTemplateRequest(BaseModel):
    workout_template_id: int
    planned_date: date
    start_time: time | None = None
    end_time: time | None = None


def apply_update(instance, update_model) -> None:
    for field, value in update_model.model_dump(exclude_unset=True).items():
        setattr(instance, field, value)
    instance.updated_at = utc_now()


def get_plan_or_404(session: Session, plan_id: int) -> FitnessPlan:
    plan = session.get(FitnessPlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Fitness plan not found")
    return plan


def get_run_workout_or_404(session: Session, workout_id: int) -> RunningWorkout:
    workout = session.get(RunningWorkout, workout_id)
    if workout is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Running workout not found")
    return workout


def get_lift_workout_or_404(session: Session, workout_id: int) -> LiftingWorkout:
    workout = session.get(LiftingWorkout, workout_id)
    if workout is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lifting workout not found")
    return workout


def place_fitness_requests_for_range(session: Session, *, start: date, end: date, context: str) -> None:
    try:
        process_pending_requests(session, start_date=start, end_date=end)
    except Exception as exc:  # pragma: no cover - defensive guard for user-facing fitness flows.
        record_system_log(
            session,
            level="warning",
            module="fitness",
            message="Fitness workout could not be placed on Planner",
            details={
                "context": context,
                "error": str(exc),
                "start": start.isoformat(),
                "end": end.isoformat(),
            },
        )


def get_template_or_404(session: Session, template_id: int) -> LiftingWorkoutTemplate:
    template = session.get(LiftingWorkoutTemplate, template_id)
    if template is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lifting template not found")
    return template


def get_settings(session: Session) -> FitnessSettings:
    settings = session.exec(select(FitnessSettings).order_by(FitnessSettings.id)).first()
    if settings is None:
        settings = FitnessSettings()
        session.add(settings)
        session.commit()
        session.refresh(settings)
    return settings


def format_overlap_detail(block: TimeBlock) -> str:
    return f"Time block overlaps with {block.title} ({block.start_time.strftime('%H:%M')}-{block.end_time.strftime('%H:%M')})"


def linked_lifting_time_block(session: Session, workout: LiftingWorkout) -> TimeBlock | None:
    if workout.planner_time_block_id is not None:
        block = session.get(TimeBlock, workout.planner_time_block_id)
        if block is not None:
            return block
    if workout.schedule_request_id is not None:
        block = session.exec(
            select(TimeBlock).where(
                TimeBlock.source_schedule_request_id == workout.schedule_request_id,
                TimeBlock.source_type == "LiftingWorkout",
                TimeBlock.source_id == workout.id,
            )
        ).first()
        if block is not None:
            return block
    return session.exec(
        select(TimeBlock).where(
            TimeBlock.source_type == "LiftingWorkout",
            TimeBlock.source_id == workout.id,
        )
    ).first()


def overlap_for_lifting_move(
    session: Session,
    *,
    target_date: date,
    start_time: time,
    end_time: time,
    current_block_id: int | None,
    ignored_block_ids: set[int] | None = None,
) -> TimeBlock | None:
    ignored_block_ids = ignored_block_ids or set()
    for block in day_blocks(session, target_date):
        if current_block_id is not None and block.id == current_block_id:
            continue
        if block.id in ignored_block_ids:
            continue
        if overlaps(start_time, end_time, block.start_time, block.end_time):
            return block
    return None


def append_change_note(existing: str | None, note: str | None) -> str | None:
    if not note:
        return existing
    stamped = f"Schedule change: {note.strip()}"
    return f"{existing.rstrip()}\n\n{stamped}" if existing else stamped


def active_lifting_workouts_on_date(session: Session, target_date: date, *, exclude_ids: set[int]) -> list[LiftingWorkout]:
    workouts = list(
        session.exec(
            select(LiftingWorkout)
            .where(
                LiftingWorkout.planned_date == target_date,
                LiftingWorkout.status.in_(["planned", "scheduled"]),
            )
            .order_by(LiftingWorkout.created_at)
        ).all()
    )
    return [workout for workout in workouts if workout.id is not None and workout.id not in exclude_ids]


def move_lifting_triplet(
    session: Session,
    *,
    workout: LiftingWorkout,
    request: ScheduleRequest,
    block: TimeBlock | None,
    title: str,
    focus: str | None,
    target_date: date,
    start_time: time,
    end_time: time,
    note: str | None = None,
) -> TimeBlock | None:
    request.title = title
    request.earliest_date = target_date
    request.latest_date = target_date
    request.preferred_days = str(target_date.weekday())
    request.status = "scheduled"
    request.updated_at = utc_now()

    workout.planned_date = target_date
    workout.title = title
    if focus is not None:
        workout.focus = focus
    workout.status = "scheduled"
    workout.schedule_request_id = request.id
    workout.notes = append_change_note(workout.notes, note)
    workout.updated_at = utc_now()

    if block is None:
        request.status = "pending"
        session.add(request)
        session.add(workout)
        session.commit()
        block = convert_request_to_time_block(session, request, target_date=target_date, start_time=start_time, end_time=end_time)
    else:
        weekly_plan = get_or_create_weekly_plan(session, target_date)
        daily_plan = get_or_create_daily_plan(session, weekly_plan, target_date)
        block.weekly_plan_id = weekly_plan.id
        block.daily_plan_id = daily_plan.id
        block.date = target_date
        block.day_of_week = target_date.weekday()
        block.start_time = start_time
        block.end_time = end_time
        block.title = title
        block.status = "scheduled"
        block.updated_at = utc_now()
        if block.sync_to_google_calendar:
            block.google_sync_status = "not_synced"
            block.google_sync_error = None
        request.generated_time_block_id = block.id
        workout.planner_time_block_id = block.id
        session.add(block)

    session.add(request)
    session.add(workout)
    return block


def skip_lifting_triplet(session: Session, workout: LiftingWorkout, *, reason: str) -> None:
    workout.status = "skipped"
    workout.notes = append_change_note(workout.notes, reason)
    workout.updated_at = utc_now()
    session.add(workout)
    if workout.schedule_request_id is not None:
        request = session.get(ScheduleRequest, workout.schedule_request_id)
        if request is not None:
            request.status = "skipped"
            request.updated_at = utc_now()
            session.add(request)
    for block in linked_time_blocks_for_lifting_workout(session, workout):
        block.status = "skipped"
        block.updated_at = utc_now()
        session.add(block)


def end_time_from_duration(start: time, minutes: int) -> time:
    anchor = datetime.combine(date.today(), start)
    return (anchor + timedelta(minutes=minutes)).time()


def as_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def volume_for_lifting_logs(logs: list[LiftingSetLog]) -> float:
    return sum((log.reps or 0) * (log.weight or 0) for log in logs if log.completed)


def best_top_set(logs: list[LiftingSetLog]) -> LiftingSetLog | None:
    valid = [log for log in logs if log.completed and log.weight is not None]
    if not valid:
        return None
    return sorted(valid, key=lambda log: (log.weight or 0, log.reps or 0, log.created_at), reverse=True)[0]


def lifting_workout_read(session: Session, workout: LiftingWorkout) -> dict:
    payload = LiftingWorkoutRead.model_validate(workout).model_dump()
    prescribed_weights, prescription_week, warnings = prescribed_weights_for_workout(session, workout)
    payload["prescribed_weights"] = prescribed_weights
    payload["prescription_week"] = prescription_week
    payload["prescription_warnings"] = warnings
    return payload


def prescribed_weights_for_workout(session: Session, workout: LiftingWorkout) -> tuple[dict[int, float], int | None, list[str]]:
    if workout.workout_template_id is None:
        return {}, None, []
    exercises = list(
        session.exec(
            select(LiftingExerciseTemplate)
            .where(LiftingExerciseTemplate.workout_template_id == workout.workout_template_id)
            .order_by(LiftingExerciseTemplate.sequence_order)
        ).all()
    )
    exercise_ids = [exercise.id for exercise in exercises if exercise.id is not None]
    if not exercise_ids:
        return {}, None, []
    prescriptions = list(
        session.exec(
            select(LiftingPlanPrescription).where(
                LiftingPlanPrescription.exercise_template_id.in_(exercise_ids),
            )
        ).all()
    )
    if not prescriptions:
        return {}, None, []
    program_week = program_week_for_workout(session, workout)
    if program_week is None:
        return {}, None, []
    prescribed: dict[int, float] = {}
    warnings: list[str] = []
    for prescription in prescriptions:
        if prescription.exercise_template_id is None:
            continue
        loads = {int(week): weight for week, weight in prescription.week_loads_json.items() if str(week).isdigit()}
        if not loads:
            continue
        target_week = program_week
        max_week = max(loads)
        if target_week > max_week:
            target_week = max_week
            warnings.append(f"Beyond program week {max_week} — using W{max_week} weights for {prescription.lift_name}.")
        weight = loads.get(target_week)
        if weight is not None:
            prescribed[prescription.exercise_template_id] = weight
    return prescribed, program_week, warnings


def program_week_for_workout(session: Session, workout: LiftingWorkout) -> int | None:
    settings = get_settings(session)
    anchor = settings.program_anchor_date
    if anchor is None:
        if workout.workout_template_id is None:
            return None
        first_completed = session.exec(
            select(LiftingWorkout)
            .where(
                LiftingWorkout.workout_template_id == workout.workout_template_id,
                LiftingWorkout.status == "completed",
            )
            .order_by(LiftingWorkout.planned_date)
        ).first()
        anchor = first_completed.planned_date if first_completed else workout.planned_date
    days = (workout.planned_date - anchor).days
    return max(1, days // 7 + 1)


def sync_linked_time_block(session: Session, block_id: int | None, status_value: str) -> None:
    if block_id is None:
        return
    block = session.get(TimeBlock, block_id)
    if block is None:
        return
    block.status = status_value
    block.updated_at = utc_now()
    session.add(block)


def maybe_create_skipped_review(session: Session, *, source_object_type: str, source_object_id: int | None, title: str) -> None:
    if source_object_id is None:
        return
    create_review_item(
        session,
        source_module="fitness",
        source_object_type=source_object_type,
        source_object_id=source_object_id,
        title=f"Skipped fitness item: {title}",
        description="Review whether this workout should be rescheduled or left skipped.",
        severity="warning",
        action_url="/fitness/review",
    )


@router.get("/dashboard", response_model=FitnessDashboardSummary)
def get_fitness_dashboard(week_start: date | None = None, session: Session = Depends(get_session)) -> FitnessDashboardSummary:
    start = week_start_for(week_start or date.today())
    end = start + timedelta(days=6)
    today = date.today()
    active_plan = session.exec(select(FitnessPlan).where(FitnessPlan.status == "active").order_by(FitnessPlan.created_at.desc())).first()
    running = list(session.exec(select(RunningWorkout).where(RunningWorkout.planned_date >= start, RunningWorkout.planned_date <= end).order_by(RunningWorkout.planned_date)).all())
    lifting = list(session.exec(select(LiftingWorkout).where(LiftingWorkout.planned_date >= start, LiftingWorkout.planned_date <= end).order_by(LiftingWorkout.planned_date)).all())
    snapshot = recalculate_weekly_metrics(session, start)
    garmin = garmin_summary(session, start, end)
    next_run = session.exec(
        select(RunningWorkout)
        .where(RunningWorkout.planned_date >= today, RunningWorkout.status.in_(["planned", "scheduled"]))
        .order_by(RunningWorkout.planned_date)
    ).first()
    next_lift = session.exec(
        select(LiftingWorkout)
        .where(LiftingWorkout.planned_date >= today, LiftingWorkout.status.in_(["planned", "scheduled"]))
        .order_by(LiftingWorkout.planned_date)
    ).first()
    return FitnessDashboardSummary(
        week_start=start,
        active_plan=active_plan,
        weekly_mileage_target=(active_plan.weekly_mileage_target if active_plan else get_settings(session).weekly_running_target),
        weekly_mileage_completed=snapshot.total_running_distance,
        planned_workouts_this_week=len(running) + len(lifting),
        completed_workouts_this_week=len([item for item in running if item.status == "completed"]) + len([item for item in lifting if item.status == "completed"]),
        skipped_workouts_this_week=len([item for item in running if item.status == "skipped"]) + len([item for item in lifting if item.status == "skipped"]),
        next_running_workout=next_run,
        next_lifting_workout=next_lift,
        running_workouts=running,
        lifting_workouts=lifting,
        recent_run_logs=list(session.exec(select(RunLog).order_by(RunLog.date.desc(), RunLog.created_at.desc()).limit(6)).all()),
        recent_lifting_logs=list(session.exec(select(LiftingSetLog).order_by(LiftingSetLog.created_at.desc()).limit(10)).all()),
        metric_snapshot=snapshot,
        garmin_summary=garmin,
        review_items=list(session.exec(select(ReviewItem).where(ReviewItem.source_module == "fitness", ReviewItem.status == "open").order_by(ReviewItem.created_at.desc()).limit(8)).all()),
        schedule_requests=list(session.exec(select(ScheduleRequest).where(ScheduleRequest.source_module == "fitness", ScheduleRequest.status.in_(["pending", "scheduled"])).order_by(ScheduleRequest.created_at.desc()).limit(8)).all()),
        schedule_conflicts=list(session.exec(select(ScheduleConflict).where(ScheduleConflict.source_module == "fitness", ScheduleConflict.status == "open").order_by(ScheduleConflict.created_at.desc()).limit(8)).all()),
    )


@router.get("/smoke/placement", response_model=FitnessPlacementSmokeResult)
def fitness_placement_smoke(session: Session = Depends(get_session)) -> FitnessPlacementSmokeResult:
    return run_fitness_placement_smoke(session, create_reviews=False)


@router.post("/smoke/placement/run", response_model=FitnessPlacementSmokeResult)
def run_fitness_placement_smoke_endpoint(session: Session = Depends(get_session)) -> FitnessPlacementSmokeResult:
    return run_fitness_placement_smoke(session, create_reviews=True)


@router.post("/demo-data/workout", response_model=RunningWorkoutRead)
def seed_fitness_demo_workout(session: Session = Depends(get_session)) -> RunningWorkout:
    if app_env() != "local":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Fitness demo workouts can only be seeded in local mode.")
    return seed_demo_workout(session)


@router.get("/plans", response_model=list[FitnessPlanRead])
def list_plans(session: Session = Depends(get_session)) -> list[FitnessPlan]:
    return list(session.exec(select(FitnessPlan).order_by(FitnessPlan.created_at.desc())).all())


@router.post("/plans", response_model=FitnessPlanRead, status_code=status.HTTP_201_CREATED)
def create_plan(plan: FitnessPlanCreate, session: Session = Depends(get_session)) -> FitnessPlan:
    db_plan = FitnessPlan.model_validate(plan)
    session.add(db_plan)
    session.commit()
    session.refresh(db_plan)
    record_audit_log(session, actor="user", module="fitness", action="create_plan", object_type="fitness_plan", object_id=db_plan.id, after=db_plan.model_dump())
    return db_plan


@router.get("/plans/{plan_id}", response_model=FitnessPlanRead)
def get_plan(plan_id: int, session: Session = Depends(get_session)) -> FitnessPlan:
    return get_plan_or_404(session, plan_id)


@router.patch("/plans/{plan_id}", response_model=FitnessPlanRead)
def update_plan(plan_id: int, plan_update: FitnessPlanUpdate, session: Session = Depends(get_session)) -> FitnessPlan:
    plan = get_plan_or_404(session, plan_id)
    before = plan.model_dump()
    apply_update(plan, plan_update)
    session.add(plan)
    session.commit()
    session.refresh(plan)
    record_audit_log(session, actor="user", module="fitness", action="update_plan", object_type="fitness_plan", object_id=plan.id, before=before, after=plan.model_dump())
    return plan


@router.delete("/plans/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_plan(plan_id: int, session: Session = Depends(get_session)) -> Response:
    plan = get_plan_or_404(session, plan_id)
    plan.status = "archived"
    plan.updated_at = utc_now()
    session.add(plan)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/plans/{plan_id}/activate", response_model=FitnessPlanRead)
def activate_plan(plan_id: int, session: Session = Depends(get_session)) -> FitnessPlan:
    for active in session.exec(select(FitnessPlan).where(FitnessPlan.status == "active")).all():
        active.status = "archived"
        active.updated_at = utc_now()
        session.add(active)
    plan = get_plan_or_404(session, plan_id)
    before = plan.model_dump()
    plan.status = "active"
    plan.updated_at = utc_now()
    session.add(plan)
    session.commit()
    session.refresh(plan)
    record_audit_log(session, actor="user", module="fitness", action="activate_plan", object_type="fitness_plan", object_id=plan.id, before=before, after=plan.model_dump())
    return plan


@router.post("/plans/{plan_id}/archive", response_model=FitnessPlanRead)
def archive_plan(plan_id: int, session: Session = Depends(get_session)) -> FitnessPlan:
    plan = get_plan_or_404(session, plan_id)
    before = plan.model_dump()
    plan.status = "archived"
    plan.updated_at = utc_now()
    session.add(plan)
    session.commit()
    session.refresh(plan)
    record_audit_log(session, actor="user", module="fitness", action="archive_plan", object_type="fitness_plan", object_id=plan.id, before=before, after=plan.model_dump())
    return plan


@router.post("/plans/generate-default-hybrid", response_model=FitnessPlanRead, status_code=status.HTTP_201_CREATED)
def generate_default_hybrid_plan(request: FitnessDefaultHybridPlanRequest | None = None, session: Session = Depends(get_session)) -> FitnessPlan:
    seed_default_fitness_data(session)
    start = week_start_for((request.week_start_date if request else None) or date.today())
    plan = FitnessPlan(
        name=f"Default hybrid week starting {start.isoformat()}",
        plan_type="hybrid",
        start_date=start,
        end_date=start + timedelta(days=6),
        status="active",
        weekly_mileage_target=20,
        lifting_days_per_week=4,
        running_days_per_week=4,
        notes="Default local-first hybrid structure.",
    )
    for active in session.exec(select(FitnessPlan).where(FitnessPlan.status == "active")).all():
        active.status = "archived"
        active.updated_at = utc_now()
        session.add(active)
    session.add(plan)
    session.flush()
    templates = {template.name: template for template in session.exec(select(LiftingWorkoutTemplate)).all()}
    lifting_rows = [
        (0, "Lower A - Squat", "Lower A / Squat", "lower"),
        (1, "Upper A", "Upper A", "upper"),
        (3, "Lower B - Deadlift", "Lower B / Deadlift", "lower"),
        (4, "Upper B", "Upper B", "upper"),
    ]
    for offset, title, template_name, focus in lifting_rows:
        template = templates.get(template_name)
        session.add(
            LiftingWorkout(
                fitness_plan_id=plan.id,
                workout_template_id=template.id if template else None,
                title=title,
                planned_date=start + timedelta(days=offset),
                planned_duration_minutes=60,
                focus=focus,
                status="planned",
            )
        )
    running_rows = [
        (1, "Quality Run", "tempo", 5, 50, "hard"),
        (2, "Easy Run", "easy", 4, 40, "easy"),
        (4, "Easy Run", "easy", 4, 40, "easy"),
        (5, "Long Run", "long_run", 7, 75, "moderate"),
    ]
    for offset, title, workout_type, distance, minutes, intensity in running_rows:
        session.add(
            RunningWorkout(
                fitness_plan_id=plan.id,
                title=title,
                workout_type=workout_type,
                planned_date=start + timedelta(days=offset),
                planned_distance=distance,
                planned_distance_unit="mi",
                planned_duration_minutes=minutes,
                planned_intensity=intensity,
                status="planned",
            )
        )
    session.commit()
    session.refresh(plan)
    try:
        create_next_week_fitness_requests(session, week_start=start)
        place_fitness_requests_for_range(
            session,
            start=start,
            end=start + timedelta(days=6),
            context="generate_default_hybrid_plan",
        )
        session.refresh(plan)
    except Exception as exc:  # pragma: no cover - the plan should still be usable if placement creates conflicts.
        record_system_log(
            session,
            level="warning",
            module="fitness",
            message="Default hybrid plan was created, but Planner placement did not finish",
            details={"error": str(exc), "week_start": start.isoformat()},
        )
    record_audit_log(
        session,
        actor="system",
        module="fitness",
        action="generate_default_hybrid_plan",
        object_type="fitness_plan",
        object_id=plan.id,
        after=plan.model_dump(),
    )
    return plan


@router.get("/running/workouts", response_model=list[RunningWorkoutRead])
def list_running_workouts(session: Session = Depends(get_session)) -> list[RunningWorkout]:
    return list(session.exec(select(RunningWorkout).order_by(RunningWorkout.planned_date.desc(), RunningWorkout.created_at.desc())).all())


@router.post("/running/workouts", response_model=RunningWorkoutRead, status_code=status.HTTP_201_CREATED)
def create_running_workout(workout: RunningWorkoutCreate, session: Session = Depends(get_session)) -> RunningWorkout:
    db_workout = RunningWorkout.model_validate(workout)
    session.add(db_workout)
    session.commit()
    session.refresh(db_workout)
    if db_workout.status in {"planned", "scheduled"}:
        create_running_schedule_request(session, db_workout)
        place_fitness_requests_for_range(
            session,
            start=db_workout.planned_date,
            end=db_workout.planned_date,
            context="create_running_workout",
        )
        session.refresh(db_workout)
    record_audit_log(
        session,
        actor="user",
        module="fitness",
        action="create_running_workout",
        object_type="running_workout",
        object_id=db_workout.id,
        after=db_workout.model_dump(),
    )
    return db_workout


@router.get("/running/workouts/{workout_id}", response_model=RunningWorkoutRead)
def get_running_workout(workout_id: int, session: Session = Depends(get_session)) -> RunningWorkout:
    return get_run_workout_or_404(session, workout_id)


@router.patch("/running/workouts/{workout_id}", response_model=RunningWorkoutRead)
def update_running_workout(workout_id: int, workout_update: RunningWorkoutUpdate, session: Session = Depends(get_session)) -> RunningWorkout:
    workout = get_run_workout_or_404(session, workout_id)
    before = workout.model_dump()
    apply_update(workout, workout_update)
    session.add(workout)
    session.commit()
    session.refresh(workout)
    if workout.status in {"planned", "scheduled"} and workout.planner_time_block_id is None:
        create_running_schedule_request(session, workout)
        place_fitness_requests_for_range(
            session,
            start=workout.planned_date,
            end=workout.planned_date,
            context="update_running_workout",
        )
        session.refresh(workout)
    record_audit_log(session, actor="user", module="fitness", action="update_running_workout", object_type="running_workout", object_id=workout.id, before=before, after=workout.model_dump())
    return workout


@router.delete("/running/workouts/{workout_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_running_workout(workout_id: int, session: Session = Depends(get_session)) -> Response:
    workout = get_run_workout_or_404(session, workout_id)
    workout.status = "skipped"
    workout.updated_at = utc_now()
    session.add(workout)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/running/workouts/{workout_id}/request-schedule", response_model=ScheduleRequestRead)
def request_running_schedule(workout_id: int, session: Session = Depends(get_session)) -> ScheduleRequest:
    workout = get_run_workout_or_404(session, workout_id)
    request = create_running_schedule_request(session, workout)
    place_fitness_requests_for_range(session, start=workout.planned_date, end=workout.planned_date, context="request_running_schedule")
    session.refresh(request)
    return request


@router.post("/running/workouts/{workout_id}/complete", response_model=RunningWorkoutRead)
def complete_running_workout(workout_id: int, session: Session = Depends(get_session)) -> RunningWorkout:
    workout = get_run_workout_or_404(session, workout_id)
    before = workout.model_dump()
    workout.status = "completed"
    workout.updated_at = utc_now()
    sync_linked_time_block(session, workout.planner_time_block_id, "completed")
    session.add(workout)
    session.commit()
    session.refresh(workout)
    record_audit_log(session, actor="user", module="fitness", action="complete_running_workout", object_type="running_workout", object_id=workout.id, before=before, after=workout.model_dump())
    return workout


@router.post("/running/workouts/{workout_id}/skip", response_model=RunningWorkoutRead)
def skip_running_workout(workout_id: int, session: Session = Depends(get_session)) -> RunningWorkout:
    workout = get_run_workout_or_404(session, workout_id)
    before = workout.model_dump()
    workout.status = "skipped"
    workout.updated_at = utc_now()
    sync_linked_time_block(session, workout.planner_time_block_id, "skipped")
    session.add(workout)
    session.commit()
    session.refresh(workout)
    maybe_create_skipped_review(session, source_object_type="RunningWorkout", source_object_id=workout.id, title=workout.title)
    record_audit_log(session, actor="user", module="fitness", action="skip_running_workout", object_type="running_workout", object_id=workout.id, before=before, after=workout.model_dump())
    return workout


@router.get("/running/logs", response_model=list[RunLogRead])
def list_run_logs(session: Session = Depends(get_session)) -> list[RunLog]:
    return list(session.exec(select(RunLog).order_by(RunLog.date.desc(), RunLog.created_at.desc())).all())


@router.post("/running/logs", response_model=RunLogRead, status_code=status.HTTP_201_CREATED)
def create_run_log(log: RunLogCreate, session: Session = Depends(get_session)) -> RunLog:
    db_log = RunLog.model_validate(log)
    session.add(db_log)
    if db_log.running_workout_id is not None:
        workout = session.get(RunningWorkout, db_log.running_workout_id)
        if workout is not None:
            workout.status = "completed"
            workout.updated_at = utc_now()
            sync_linked_time_block(session, workout.planner_time_block_id, "completed")
            session.add(workout)
    session.commit()
    session.refresh(db_log)
    record_audit_log(session, actor="user", module="fitness", action="log_run", object_type="run_log", object_id=db_log.id, after=db_log.model_dump())
    return db_log


@router.get("/running/logs/{log_id}", response_model=RunLogRead)
def get_run_log(log_id: int, session: Session = Depends(get_session)) -> RunLog:
    log = session.get(RunLog, log_id)
    if log is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run log not found")
    return log


@router.patch("/running/logs/{log_id}", response_model=RunLogRead)
def update_run_log(log_id: int, log_update: RunLogUpdate, session: Session = Depends(get_session)) -> RunLog:
    log = session.get(RunLog, log_id)
    if log is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run log not found")
    apply_update(log, log_update)
    session.add(log)
    session.commit()
    session.refresh(log)
    return log


@router.delete("/running/logs/{log_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_run_log(log_id: int, session: Session = Depends(get_session)) -> Response:
    log = session.get(RunLog, log_id)
    if log is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run log not found")
    session.delete(log)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def template_detail(session: Session, template: LiftingWorkoutTemplate) -> LiftingWorkoutTemplateDetail:
    exercises = list(session.exec(select(LiftingExerciseTemplate).where(LiftingExerciseTemplate.workout_template_id == template.id).order_by(LiftingExerciseTemplate.sequence_order)).all())
    return LiftingWorkoutTemplateDetail(template=template, exercises=exercises)


@router.get("/lifting/templates", response_model=list[LiftingWorkoutTemplateRead])
def list_lifting_templates(session: Session = Depends(get_session)) -> list[LiftingWorkoutTemplate]:
    return list(session.exec(select(LiftingWorkoutTemplate).where(LiftingWorkoutTemplate.active == True).order_by(LiftingWorkoutTemplate.name)).all())  # noqa: E712


@router.post("/lifting/templates", response_model=LiftingWorkoutTemplateRead, status_code=status.HTTP_201_CREATED)
def create_lifting_template(template: LiftingWorkoutTemplateCreate, session: Session = Depends(get_session)) -> LiftingWorkoutTemplate:
    db_template = LiftingWorkoutTemplate.model_validate(template)
    session.add(db_template)
    session.commit()
    session.refresh(db_template)
    return db_template


@router.get("/lifting/templates/{template_id}", response_model=LiftingWorkoutTemplateDetail)
def get_lifting_template(template_id: int, session: Session = Depends(get_session)) -> LiftingWorkoutTemplateDetail:
    return template_detail(session, get_template_or_404(session, template_id))


@router.patch("/lifting/templates/{template_id}", response_model=LiftingWorkoutTemplateRead)
def update_lifting_template(template_id: int, template_update: LiftingWorkoutTemplateUpdate, session: Session = Depends(get_session)) -> LiftingWorkoutTemplate:
    template = get_template_or_404(session, template_id)
    apply_update(template, template_update)
    session.add(template)
    session.commit()
    session.refresh(template)
    return template


@router.delete("/lifting/templates/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lifting_template(template_id: int, session: Session = Depends(get_session)) -> Response:
    template = get_template_or_404(session, template_id)
    template.active = False
    template.updated_at = utc_now()
    session.add(template)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/lifting/templates/seed-defaults", response_model=list[LiftingWorkoutTemplateRead])
def seed_lifting_templates(session: Session = Depends(get_session)) -> list[LiftingWorkoutTemplate]:
    seed_default_fitness_data(session)
    return list_lifting_templates(session)


@router.post("/lifting/plan-imports/upload", response_model=ImportSummary)
async def upload_lifting_plan_import(
    file: UploadFile = File(...),
    mode: str = Query(default="merge", pattern="^(merge|replace)$"),
    session: Session = Depends(get_session),
) -> ImportSummary:
    filename = Path(file.filename or "workout-plan.xlsx").name
    if Path(filename).suffix.lower() not in {".xlsx", ".csv"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Workout plan uploads must be .xlsx or .csv files.")
    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded workout plan is empty.")
    PLAN_IMPORT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = utc_now().strftime("%Y%m%d%H%M%S")
    target = PLAN_IMPORT_DIR / f"{timestamp}-{filename}"
    target.write_bytes(contents)
    try:
        parsed = parse_workout_plan_file(contents, filename=filename)
        summary = import_parsed_plan(session, parsed, mode=mode)  # type: ignore[arg-type]
    except Exception as exc:
        record_system_log(
            session,
            level="error",
            module="fitness",
            message="Workout plan import failed",
            details={"filename": filename, "error": str(exc)},
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    record_audit_log(
        session,
        actor="user",
        module="fitness",
        action="upload_lifting_plan_import",
        object_type="lifting_workout_template",
        object_id=None,
        after={"filename": filename, "mode": mode, "summary": summary.model_dump()},
    )
    return summary


@router.post("/lifting/templates/{template_id}/exercises", response_model=LiftingExerciseTemplateRead, status_code=status.HTTP_201_CREATED)
def create_lifting_exercise_template(template_id: int, exercise: LiftingExerciseTemplateCreate, session: Session = Depends(get_session)) -> LiftingExerciseTemplate:
    get_template_or_404(session, template_id)
    payload = exercise.model_dump()
    payload["workout_template_id"] = template_id
    db_exercise = LiftingExerciseTemplate(**payload)
    session.add(db_exercise)
    session.commit()
    session.refresh(db_exercise)
    return db_exercise


@router.patch("/lifting/templates/exercises/{exercise_id}", response_model=LiftingExerciseTemplateRead)
def update_lifting_exercise_template(exercise_id: int, exercise_update: LiftingExerciseTemplateUpdate, session: Session = Depends(get_session)) -> LiftingExerciseTemplate:
    exercise = session.get(LiftingExerciseTemplate, exercise_id)
    if exercise is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exercise template not found")
    apply_update(exercise, exercise_update)
    session.add(exercise)
    session.commit()
    session.refresh(exercise)
    return exercise


@router.delete("/lifting/templates/exercises/{exercise_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lifting_exercise_template(exercise_id: int, session: Session = Depends(get_session)) -> Response:
    exercise = session.get(LiftingExerciseTemplate, exercise_id)
    if exercise is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exercise template not found")
    session.delete(exercise)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/lifting/workouts", response_model=list[LiftingWorkoutRead])
def list_lifting_workouts(session: Session = Depends(get_session)) -> list[LiftingWorkout]:
    return list(session.exec(select(LiftingWorkout).order_by(LiftingWorkout.planned_date.desc(), LiftingWorkout.created_at.desc())).all())


@router.post("/lifting/workouts", response_model=LiftingWorkoutRead, status_code=status.HTTP_201_CREATED)
def create_lifting_workout(workout: LiftingWorkoutCreate, session: Session = Depends(get_session)) -> LiftingWorkout:
    db_workout = LiftingWorkout.model_validate(workout)
    session.add(db_workout)
    session.commit()
    session.refresh(db_workout)
    if db_workout.status in {"planned", "scheduled"}:
        create_lifting_schedule_request(session, db_workout)
        place_fitness_requests_for_range(
            session,
            start=db_workout.planned_date,
            end=db_workout.planned_date,
            context="create_lifting_workout",
        )
        session.refresh(db_workout)
    record_audit_log(
        session,
        actor="user",
        module="fitness",
        action="create_lifting_workout",
        object_type="lifting_workout",
        object_id=db_workout.id,
        after=db_workout.model_dump(),
    )
    return db_workout


@router.post("/lifting/workouts/from-template", response_model=LiftingWorkoutRead, status_code=status.HTTP_201_CREATED)
def create_lifting_workout_from_template(payload: LiftingWorkoutFromTemplateRequest, session: Session = Depends(get_session)) -> dict:
    template = get_template_or_404(session, payload.workout_template_id)
    target_title = clean_template_title(template.name)
    existing = session.exec(
        select(LiftingWorkout)
        .where(
            LiftingWorkout.workout_template_id == template.id,
            LiftingWorkout.planned_date == payload.planned_date,
        )
        .order_by(LiftingWorkout.created_at)
    ).first()
    if existing is not None:
        return lifting_workout_read(session, existing)

    start_time = payload.start_time
    end_time = payload.end_time
    if bool(start_time) != bool(end_time):
        if start_time is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="start_time is required when end_time is provided")
        end_time = end_time_from_duration(start_time, estimate_template_duration(template))
    if start_time is not None and end_time is not None:
        if minutes_from_time(end_time) <= minutes_from_time(start_time):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Workout end_time must be after start_time")
        overlapping = overlap_for_lifting_move(session, target_date=payload.planned_date, start_time=start_time, end_time=end_time, current_block_id=None)
        if overlapping is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=format_overlap_detail(overlapping))

    workout = LiftingWorkout(
        workout_template_id=template.id,
        title=target_title,
        planned_date=payload.planned_date,
        planned_duration_minutes=estimate_template_duration(template),
        focus=template.focus,
        status="scheduled",
        notes="Ad-hoc workout created from template.",
    )
    session.add(workout)
    session.commit()
    session.refresh(workout)
    request = create_lifting_schedule_request(session, workout)
    if start_time is not None and end_time is not None:
        request.earliest_date = payload.planned_date
        request.latest_date = payload.planned_date
        request.preferred_days = str(payload.planned_date.weekday())
        request.status = "pending"
        request.updated_at = utc_now()
        session.add(request)
        session.commit()
        try:
            convert_request_to_time_block(session, request, target_date=payload.planned_date, start_time=start_time, end_time=end_time)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    else:
        place_fitness_requests_for_range(session, start=payload.planned_date, end=payload.planned_date, context="create_lifting_workout_from_template")
    session.refresh(workout)
    record_audit_log(
        session,
        actor="user",
        module="fitness",
        action="create_lifting_workout_from_template",
        object_type="lifting_workout",
        object_id=workout.id,
        after=workout.model_dump(),
    )
    return lifting_workout_read(session, workout)


@router.get("/lifting/workouts/{workout_id}", response_model=LiftingWorkoutRead)
def get_lifting_workout(workout_id: int, session: Session = Depends(get_session)) -> dict:
    return lifting_workout_read(session, get_lift_workout_or_404(session, workout_id))


@router.post("/lifting/workouts/{workout_id}/reschedule", response_model=LiftingWorkoutRead)
def reschedule_lifting_workout(workout_id: int, payload: LiftingWorkoutRescheduleRequest, session: Session = Depends(get_session)) -> dict:
    workout = get_lift_workout_or_404(session, workout_id)
    if workout.status == "completed":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Completed workouts cannot be moved.")

    request = session.get(ScheduleRequest, workout.schedule_request_id) if workout.schedule_request_id is not None else None
    if request is None:
        request = create_lifting_schedule_request(session, workout)
        session.refresh(workout)

    block = linked_lifting_time_block(session, workout)
    start_time = payload.start_time or (block.start_time if block is not None else None)
    end_time = payload.end_time or (block.end_time if block is not None else None)
    if start_time is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This workout has no linked Planner time to move. Add a start_time and end_time to create one.")
    if end_time is None:
        end_time = end_time_from_duration(start_time, workout.planned_duration_minutes or request.estimated_minutes or 60)
    if minutes_from_time(end_time) <= minutes_from_time(start_time):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Workout end_time must be after start_time")

    template = session.get(LiftingWorkoutTemplate, workout.workout_template_id) if workout.workout_template_id is not None else None
    target_focus = template.focus if template is not None else workout.focus
    target_title = clean_template_title(template.name if template is not None else workout.title)
    old_date = workout.planned_date
    old_start_time = block.start_time if block is not None else start_time
    old_end_time = block.end_time if block is not None else end_time
    target_date_lifts = active_lifting_workouts_on_date(session, payload.planned_date, exclude_ids={workout.id} if workout.id is not None else set())

    swap_workout: LiftingWorkout | None = None
    swap_request: ScheduleRequest | None = None
    swap_block: TimeBlock | None = None
    replaced_workouts: list[LiftingWorkout] = []
    if payload.target_date_conflict_strategy == "swap":
        if payload.swap_with_lifting_workout_id is not None:
            swap_workout = session.get(LiftingWorkout, payload.swap_with_lifting_workout_id)
            if swap_workout is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Swap workout not found")
            if swap_workout.id == workout.id:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Choose a different workout to swap with.")
            if swap_workout.status not in {"planned", "scheduled"}:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only planned or scheduled workouts can be swapped.")
        elif len(target_date_lifts) == 1:
            swap_workout = target_date_lifts[0]
        elif target_date_lifts:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Pick the target-day workout to swap with.")
        else:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="There is no active target-day workout to swap with.")
        if swap_workout.planned_date != payload.planned_date:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The swap workout must be on the target date.")
        swap_request = session.get(ScheduleRequest, swap_workout.schedule_request_id) if swap_workout.schedule_request_id is not None else None
        if swap_request is None:
            swap_request = create_lifting_schedule_request(session, swap_workout)
            session.refresh(swap_workout)
        swap_block = linked_lifting_time_block(session, swap_workout)
        old_slot_ignored_block_ids = {block.id} if block is not None and block.id is not None else set()
        old_slot_overlap = overlap_for_lifting_move(
            session,
            target_date=old_date,
            start_time=old_start_time,
            end_time=old_end_time,
            current_block_id=swap_block.id if swap_block is not None else None,
            ignored_block_ids=old_slot_ignored_block_ids,
        )
        if old_slot_overlap is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=format_overlap_detail(old_slot_overlap))
    elif payload.target_date_conflict_strategy == "replace":
        replaced_workouts = target_date_lifts

    managed_target_ids = {
        managed.id
        for managed in [swap_workout, *replaced_workouts]
        if managed is not None and managed.id is not None
    }
    duplicate_workouts = [
        duplicate
        for duplicate in duplicate_lifting_workouts_for_focus_week(session, focus=target_focus, planned_date=payload.planned_date, keep_id=workout.id)
        if duplicate.id not in managed_target_ids
    ]
    ignored_block_ids = {
        duplicate_block.id
        for duplicate in duplicate_workouts
        if (duplicate_block := linked_time_block_for_lifting_workout(session, duplicate)) is not None and duplicate_block.id is not None
    }
    if swap_block is not None and swap_block.id is not None:
        ignored_block_ids.add(swap_block.id)
    for replaced in replaced_workouts:
        for replaced_block in linked_time_blocks_for_lifting_workout(session, replaced):
            if replaced_block.id is not None:
                ignored_block_ids.add(replaced_block.id)
    overlapping = overlap_for_lifting_move(
        session,
        target_date=payload.planned_date,
        start_time=start_time,
        end_time=end_time,
        current_block_id=block.id if block else None,
        ignored_block_ids=ignored_block_ids,
    )
    if overlapping is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=format_overlap_detail(overlapping))

    before = {
        "workout": workout.model_dump(),
        "schedule_request": request.model_dump() if request else None,
        "time_block": block.model_dump() if block else None,
        "swap_workout": swap_workout.model_dump() if swap_workout else None,
        "replaced_workouts": [replaced.model_dump() for replaced in replaced_workouts],
    }
    try:
        if swap_workout is not None and swap_request is not None:
            swap_template = session.get(LiftingWorkoutTemplate, swap_workout.workout_template_id) if swap_workout.workout_template_id is not None else None
            swap_title = clean_template_title(swap_template.name if swap_template is not None else swap_workout.title)
            swap_focus = swap_template.focus if swap_template is not None else swap_workout.focus
            move_lifting_triplet(
                session,
                workout=swap_workout,
                request=swap_request,
                block=swap_block,
                title=swap_title,
                focus=swap_focus,
                target_date=old_date,
                start_time=old_start_time,
                end_time=old_end_time,
                note=f"Swapped with {target_title}.",
            )
        for replaced in replaced_workouts:
            skip_lifting_triplet(session, replaced, reason=f"Replaced by {target_title} on {payload.planned_date.isoformat()}.")
        move_lifting_triplet(
            session,
            workout=workout,
            request=request,
            block=block,
            title=target_title,
            focus=target_focus,
            target_date=payload.planned_date,
            start_time=start_time,
            end_time=end_time,
            note=payload.notes_for_change,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    for duplicate in duplicate_workouts:
        cancel_lifting_workout_triplet(session, duplicate, reason=CANCELLED_DUPLICATE_NOTE)
    session.commit()
    session.refresh(workout)
    record_audit_log(
        session,
        actor="user",
        module="fitness",
        action="reschedule_lifting_workout",
        object_type="lifting_workout",
        object_id=workout.id,
        before=before,
        after={
            "workout": workout.model_dump(),
            "old_date": old_date.isoformat(),
            "new_date": payload.planned_date.isoformat(),
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
            "notes_for_change": payload.notes_for_change,
            "target_date_conflict_strategy": payload.target_date_conflict_strategy,
            "swapped_workout_id": swap_workout.id if swap_workout is not None else None,
            "replaced_workout_ids": [replaced.id for replaced in replaced_workouts],
        },
    )
    return lifting_workout_read(session, workout)


@router.patch("/lifting/workouts/{workout_id}", response_model=LiftingWorkoutRead)
def update_lifting_workout(workout_id: int, workout_update: LiftingWorkoutUpdate, session: Session = Depends(get_session)) -> LiftingWorkout:
    workout = get_lift_workout_or_404(session, workout_id)
    before = workout.model_dump()
    apply_update(workout, workout_update)
    session.add(workout)
    session.commit()
    session.refresh(workout)
    if workout.status in {"planned", "scheduled"} and workout.planner_time_block_id is None:
        create_lifting_schedule_request(session, workout)
        place_fitness_requests_for_range(
            session,
            start=workout.planned_date,
            end=workout.planned_date,
            context="update_lifting_workout",
        )
        session.refresh(workout)
    record_audit_log(session, actor="user", module="fitness", action="update_lifting_workout", object_type="lifting_workout", object_id=workout.id, before=before, after=workout.model_dump())
    return workout


@router.delete("/lifting/workouts/{workout_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lifting_workout(workout_id: int, session: Session = Depends(get_session)) -> Response:
    workout = get_lift_workout_or_404(session, workout_id)
    workout.status = "skipped"
    workout.updated_at = utc_now()
    session.add(workout)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/lifting/workouts/{workout_id}/request-schedule", response_model=ScheduleRequestRead)
def request_lifting_schedule(workout_id: int, session: Session = Depends(get_session)) -> ScheduleRequest:
    workout = get_lift_workout_or_404(session, workout_id)
    request = create_lifting_schedule_request(session, workout)
    place_fitness_requests_for_range(session, start=workout.planned_date, end=workout.planned_date, context="request_lifting_schedule")
    session.refresh(request)
    return request


@router.post("/lifting/workouts/{workout_id}/complete", response_model=LiftingWorkoutRead)
def complete_lifting_workout(workout_id: int, session: Session = Depends(get_session)) -> LiftingWorkout:
    workout = get_lift_workout_or_404(session, workout_id)
    before = workout.model_dump()
    workout.status = "completed"
    workout.updated_at = utc_now()
    sync_linked_time_block(session, workout.planner_time_block_id, "completed")
    session.add(workout)
    session.commit()
    session.refresh(workout)
    record_audit_log(session, actor="user", module="fitness", action="complete_lifting_workout", object_type="lifting_workout", object_id=workout.id, before=before, after=workout.model_dump())
    return workout


@router.post("/lifting/workouts/{workout_id}/skip", response_model=LiftingWorkoutRead)
def skip_lifting_workout(workout_id: int, session: Session = Depends(get_session)) -> LiftingWorkout:
    workout = get_lift_workout_or_404(session, workout_id)
    before = workout.model_dump()
    workout.status = "skipped"
    workout.updated_at = utc_now()
    sync_linked_time_block(session, workout.planner_time_block_id, "skipped")
    session.add(workout)
    session.commit()
    session.refresh(workout)
    maybe_create_skipped_review(session, source_object_type="LiftingWorkout", source_object_id=workout.id, title=workout.title)
    record_audit_log(session, actor="user", module="fitness", action="skip_lifting_workout", object_type="lifting_workout", object_id=workout.id, before=before, after=workout.model_dump())
    return workout


@router.get("/lifting/exercises", response_model=list[str])
def lifting_exercises(session: Session = Depends(get_session)) -> list[str]:
    return list_tracked_exercises(session)


@router.get("/lifting/exercises/{name}/history", response_model=list[ExerciseHistoryPoint])
def lifting_exercise_history(
    name: str,
    weeks: int = Query(default=12, ge=1, le=52),
    session: Session = Depends(get_session),
) -> list[ExerciseHistoryPoint]:
    return exercise_history(session, name, weeks=weeks)


@router.get("/lifting/exercises/{name}/weekly", response_model=list[WeeklyExerciseSummary])
def lifting_exercise_weekly(
    name: str,
    weeks: int = Query(default=12, ge=1, le=52),
    session: Session = Depends(get_session),
) -> list[WeeklyExerciseSummary]:
    return exercise_weekly_summary(session, name, weeks=weeks)


@router.get("/lifting/prs", response_model=list[PRRecord])
def lifting_recent_prs(
    since: date | None = Query(default=None),
    session: Session = Depends(get_session),
) -> list[PRRecord]:
    return recent_prs(session, since=since or (date.today() - timedelta(days=30)))


@router.get("/lifting/weekly-tonnage", response_model=list[WeeklyExerciseSummary])
def lifting_weekly_tonnage(
    weeks: int = Query(default=12, ge=1, le=52),
    session: Session = Depends(get_session),
) -> list[WeeklyExerciseSummary]:
    return total_weekly_tonnage(session, weeks=weeks)


@router.get("/lifting/progress/headline", response_model=HeadlineStats)
def lifting_progress_headline(
    weeks: int = Query(default=4, ge=1, le=52),
    session: Session = Depends(get_session),
) -> HeadlineStats:
    return headline_stats(session, weeks=weeks)


@router.get("/lifting/progress/all-time-prs", response_model=list[AllTimePR])
def lifting_all_time_prs(
    limit: int = Query(default=10, ge=1, le=50),
    session: Session = Depends(get_session),
) -> list[AllTimePR]:
    return all_time_prs(session, limit=limit)


@router.get("/lifting/workouts/{workout_id}/summary", response_model=WorkoutSummary)
def lifting_workout_summary(workout_id: int, session: Session = Depends(get_session)) -> WorkoutSummary:
    workout = get_lift_workout_or_404(session, workout_id)
    if workout.status != "completed":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Workout summary is only available for completed lifting workouts.")
    return workout_summary(session, workout_id)


@router.get("/lifting/progress", response_model=list[LiftingProgressExerciseRead])
def lifting_progress(
    weeks: int = Query(default=4, ge=1, le=52),
    exercises: str = Query(default="Back Squat,Deadlift,Bench Press"),
    session: Session = Depends(get_session),
) -> list[LiftingProgressExerciseRead]:
    requested = [item.strip() for item in exercises.split(",") if item.strip()]
    if not requested:
        return []
    series: list[LiftingProgressExerciseRead] = []
    for exercise_query in requested:
        weekly = exercise_weekly_summary(session, exercise_query, weeks=weeks)
        if any(week.top_weight is not None or week.tonnage > 0 for week in weekly):
            series.append(
                LiftingProgressExerciseRead(
                    exercise_name=exercise_query,
                    weekly=[LiftingProgressWeekRead(**week.model_dump()) for week in weekly],
                )
            )
    return series


@router.get("/lifting/logs", response_model=list[LiftingSetLogRead])
def list_lifting_logs(
    lifting_workout_id: int | None = Query(default=None),
    session: Session = Depends(get_session),
) -> list[LiftingSetLog]:
    statement = select(LiftingSetLog)
    if lifting_workout_id is not None:
        statement = statement.where(LiftingSetLog.lifting_workout_id == lifting_workout_id)
    return list(session.exec(statement.order_by(LiftingSetLog.created_at.desc())).all())


@router.post("/lifting/logs", response_model=LiftingSetLogRead, status_code=status.HTTP_201_CREATED)
def create_lifting_log(log: LiftingSetLogCreate, session: Session = Depends(get_session)) -> LiftingSetLog:
    db_log = LiftingSetLog.model_validate(log)
    session.add(db_log)
    session.commit()
    session.refresh(db_log)
    record_audit_log(session, actor="user", module="fitness", action="log_lifting_set", object_type="lifting_set_log", object_id=db_log.id, after=db_log.model_dump())
    return db_log


@router.patch("/lifting/logs/{set_log_id}", response_model=LiftingSetLogRead)
def update_lifting_log(set_log_id: int, log_update: LiftingSetLogUpdate, session: Session = Depends(get_session)) -> LiftingSetLog:
    log = session.get(LiftingSetLog, set_log_id)
    if log is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lifting log not found")
    apply_update(log, log_update)
    session.add(log)
    session.commit()
    session.refresh(log)
    return log


@router.delete("/lifting/logs/{set_log_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lifting_log(set_log_id: int, session: Session = Depends(get_session)) -> Response:
    log = session.get(LiftingSetLog, set_log_id)
    if log is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lifting log not found")
    session.delete(log)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/metrics/week", response_model=FitnessMetricSnapshotRead)
def get_week_metrics(week_start: date | None = None, session: Session = Depends(get_session)) -> FitnessMetricSnapshot:
    return recalculate_weekly_metrics(session, week_start_for(week_start or date.today()))


@router.post("/metrics/recalculate", response_model=FitnessMetricSnapshotRead)
def recalculate_metrics(week_start: date | None = None, session: Session = Depends(get_session)) -> FitnessMetricSnapshot:
    return recalculate_weekly_metrics(session, week_start_for(week_start or date.today()))


@router.get("/settings", response_model=FitnessSettingsRead)
def read_fitness_settings(session: Session = Depends(get_session)) -> FitnessSettings:
    return get_settings(session)


@router.patch("/settings", response_model=FitnessSettingsRead)
def update_fitness_settings(settings_update: FitnessSettingsUpdate, session: Session = Depends(get_session)) -> FitnessSettings:
    settings = get_settings(session)
    apply_update(settings, settings_update)
    session.add(settings)
    session.commit()
    session.refresh(settings)
    return settings
