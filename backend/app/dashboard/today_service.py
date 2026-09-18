from __future__ import annotations

from datetime import date, timedelta

from sqlmodel import Session, select

from ..models import (
    LiftingWorkout,
    RunningWorkout,
    ScheduleConflict,
    ScheduleRequest,
    SystemHealthSummary,
    TimeBlock,
    TodayDashboardSummary,
)
from ..scheduling.time_block_visibility import is_visible_in_schedule

LEGACY_MODULES = {"finance", "meals", "housework", "reminders", "review", "habits", "insights"}
LEGACY_BLOCK_CATEGORIES = {"finance", "meals", "housework", "reminders", "review", "habit"}


def _is_legacy_time_block(block: TimeBlock) -> bool:
    source = (block.source_type or "").lower()
    category = (block.category or "").lower()
    title = block.title.lower()
    if category in LEGACY_BLOCK_CATEGORIES:
        return True
    if any(module in source for module in LEGACY_MODULES):
        return True
    return any(token in title for token in ("meal prep", "grocery", "finance review", "cleaning", "housework"))


def _is_core_request(request: ScheduleRequest) -> bool:
    return request.source_module.lower() in {"planner", "fitness", "tasks", "core", "assistant"}


def get_today_dashboard(session: Session, target_date: date) -> TodayDashboardSummary:
    # Today is intentionally a read-only, planner-and-training surface. Legacy
    # records remain in the database for safety but do not drive this response.
    blocks = [
        block
        for block in session.exec(
            select(TimeBlock)
            .where(TimeBlock.date == target_date, TimeBlock.status.notin_(["cancelled", "skipped", "archived"]))
            .order_by(TimeBlock.start_time, TimeBlock.end_time)
        ).all()
        if is_visible_in_schedule(block) and not _is_legacy_time_block(block)
    ]
    conflicts = [
        conflict
        for conflict in session.exec(
            select(ScheduleConflict)
            .where(ScheduleConflict.status == "open", ScheduleConflict.date == target_date)
            .order_by(ScheduleConflict.created_at.desc())
        ).all()
        if conflict.source_module.lower() not in LEGACY_MODULES
    ]
    due_soon = [
        request
        for request in session.exec(
            select(ScheduleRequest)
            .where(
                ScheduleRequest.status == "pending",
                ScheduleRequest.latest_date != None,  # noqa: E711
                ScheduleRequest.latest_date <= target_date + timedelta(days=3),
            )
            .order_by(ScheduleRequest.latest_date, ScheduleRequest.created_at)
        ).all()
        if _is_core_request(request)
    ]
    fitness_today = [
        {
            "id": workout.id,
            "type": "run",
            "title": workout.title,
            "status": workout.status,
            "planned_date": workout.planned_date,
            "planned_distance": workout.planned_distance,
            "planned_distance_unit": workout.planned_distance_unit,
            "planned_intensity": workout.planned_intensity,
        }
        for workout in session.exec(
            select(RunningWorkout).where(RunningWorkout.planned_date == target_date).order_by(RunningWorkout.created_at)
        ).all()
    ] + [
        {
            "id": workout.id,
            "type": "lift",
            "title": workout.title,
            "status": workout.status,
            "planned_date": workout.planned_date,
            "planned_duration_minutes": workout.planned_duration_minutes,
            "focus": workout.focus,
        }
        for workout in session.exec(
            select(LiftingWorkout).where(LiftingWorkout.planned_date == target_date).order_by(LiftingWorkout.created_at)
        ).all()
    ]
    next_fitness_block = next(
        (
            block
            for block in blocks
            if (block.source_type or "").lower() == "liftingworkout" and block.status in {"scheduled", "planned"}
        ),
        None,
    )

    return TodayDashboardSummary(
        date=target_date,
        daily_autopilot=None,
        daily_briefing=None,
        top_insights=[],
        today_time_blocks=blocks,
        top_priority_action_items=[],
        open_review_items=[],
        review_queue_summary=None,
        conflicts_for_today=conflicts,
        pending_schedule_requests_due_soon=due_soon[:8],
        overdue_action_items=[],
        meals_today=[],
        grocery_status=None,
        shopping_trip_today=None,
        meal_prep_today=None,
        meal_review_items=[],
        meal_schedule_requests=[],
        housework_today=[],
        quick_housework_jobs=[],
        housework_review_items=[],
        housework_schedule_requests=[],
        housework_conflicts=[],
        skipped_housework_to_reschedule=[],
        finance_reminders=[],
        finance_review_items=[],
        finance_schedule_requests=[],
        fitness_today=fitness_today,
        garmin_summary=None,
        fitness_review_items=[],
        fitness_schedule_requests=[],
        fitness_conflicts=conflicts,
        next_fitness_block=next_fitness_block,
        reminders_today=[],
        overdue_reminders=[],
        snoozed_reminders=[],
        calendar_sync_status=None,
        system_health_summary=SystemHealthSummary(),
        setup_status=None,
        setup_warnings=[],
        habit_streaks=[],
        daily_check_in=None,
        daily_closeout=None,
    )
