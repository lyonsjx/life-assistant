from __future__ import annotations

from datetime import date, timedelta

from sqlmodel import Session, select

from ..calendar_integrations.import_filters import retire_unwanted_google_import_blocks
from ..core.review_queue import get_review_summary, is_snoozed, review_preset_matches
from ..settings.setup_checks import run_setup_checks
from ..models import (
    ActionItem,
    LiftingWorkout,
    DailyCheckIn,
    DailyCloseout,
    ReviewItem,
    RunningWorkout,
    ScheduleConflict,
    ScheduleRequest,
    TimeBlock,
    TodayDashboardSummary,
)
from .health_summary import get_system_health_summary
from .daily_autopilot import build_daily_autopilot


PRIORITY_WEIGHT = {"high": 0, "medium": 1, "low": 2}

def get_today_dashboard(session: Session, target_date: date) -> TodayDashboardSummary:
    retire_summary = retire_unwanted_google_import_blocks(session)
    if retire_summary.get("events_filtered") or retire_summary.get("blocks_cancelled") or retire_summary.get("events_restored"):
        session.commit()
    blocks = list(
        session.exec(
            select(TimeBlock)
            .where(TimeBlock.date == target_date, TimeBlock.status.notin_(["cancelled", "skipped", "completed", "archived"]))
            .order_by(TimeBlock.start_time, TimeBlock.end_time)
        ).all()
    )
    actions = list(
        session.exec(
            select(ActionItem).where(ActionItem.status.in_(["suggested", "approved", "scheduled"]))
        ).all()
    )
    actions = sorted(
        actions,
        key=lambda item: (
            PRIORITY_WEIGHT.get(item.priority, 1),
            item.due_date or target_date + timedelta(days=365),
            item.created_at,
        ),
    )
    overdue_actions = [
        item
        for item in actions
        if item.due_date is not None and item.due_date < target_date and item.status not in {"completed", "skipped", "archived"}
    ]
    review_summary = get_review_summary(session, preset="personal_today")
    review_items = [
        item
        for item in session.exec(select(ReviewItem).where(ReviewItem.status == "open").order_by(ReviewItem.priority_score.desc(), ReviewItem.created_at.desc()).limit(16)).all()
        if not is_snoozed(item) and review_preset_matches(item, "personal_today")
    ][:8]
    conflicts = list(
        session.exec(
            select(ScheduleConflict)
            .where(ScheduleConflict.status == "open", ScheduleConflict.date == target_date)
            .order_by(ScheduleConflict.created_at.desc())
        ).all()
    )
    due_soon = list(
        session.exec(
            select(ScheduleRequest)
            .where(
                ScheduleRequest.status == "pending",
                ScheduleRequest.latest_date != None,  # noqa: E711
                ScheduleRequest.latest_date <= target_date + timedelta(days=3),
            )
            .order_by(ScheduleRequest.latest_date, ScheduleRequest.created_at)
        ).all()
    )
    meals_today: list[dict[str, object]] = []
    grocery_status = None
    shopping_trip = None
    meal_prep = None
    meal_review_items: list[ReviewItem] = []
    meal_schedule_requests: list[ScheduleRequest] = []
    housework_today: list[dict[str, object]] = []
    quick_housework_jobs: list[dict[str, object]] = []
    housework_review_items: list[ReviewItem] = []
    housework_schedule_requests: list[ScheduleRequest] = []
    housework_conflicts: list[ScheduleConflict] = []
    skipped_housework: list[dict[str, object]] = []
    finance_reminders: list[dict[str, object]] = []
    finance_review_items: list[ReviewItem] = []
    finance_schedule_requests: list[ScheduleRequest] = []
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
        for workout in session.exec(select(RunningWorkout).where(RunningWorkout.planned_date == target_date).order_by(RunningWorkout.created_at)).all()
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
        for workout in session.exec(select(LiftingWorkout).where(LiftingWorkout.planned_date == target_date).order_by(LiftingWorkout.created_at)).all()
    ]
    fitness_review_items = list(
        session.exec(select(ReviewItem).where(ReviewItem.source_module == "fitness", ReviewItem.status == "open").order_by(ReviewItem.created_at.desc()).limit(5)).all()
    )
    fitness_schedule_requests = list(
        session.exec(
            select(ScheduleRequest)
            .where(ScheduleRequest.source_module == "fitness", ScheduleRequest.status.in_(["pending", "scheduled"]))
            .order_by(ScheduleRequest.created_at.desc())
            .limit(5)
        ).all()
    )
    fitness_conflicts = [conflict for conflict in conflicts if conflict.source_module == "fitness"]
    calendar_sync_status = None
    check_in = session.exec(select(DailyCheckIn).where(DailyCheckIn.date == target_date).order_by(DailyCheckIn.created_at.desc())).first()
    closeout = session.exec(select(DailyCloseout).where(DailyCloseout.date == target_date).order_by(DailyCloseout.created_at.desc())).first()
    next_fitness_block = session.exec(
        select(TimeBlock)
        .where(TimeBlock.category == "fitness", TimeBlock.date >= target_date, TimeBlock.status.in_(["scheduled", "planned"]))
        .order_by(TimeBlock.date, TimeBlock.start_time)
    ).first()
    reminders_today = []
    overdue_reminders = []
    snoozed_reminders = []
    setup_summary = run_setup_checks(session, create_reviews=False)

    return TodayDashboardSummary(
        date=target_date,
        daily_autopilot=build_daily_autopilot(session, target_date).model_dump(mode="json"),
        daily_briefing=None,
        top_insights=[],
        today_time_blocks=blocks,
        top_priority_action_items=actions[:5],
        open_review_items=review_items,
        review_queue_summary=review_summary.model_dump(),
        conflicts_for_today=conflicts,
        pending_schedule_requests_due_soon=due_soon[:8],
        overdue_action_items=overdue_actions[:8],
        meals_today=meals_today,
        grocery_status=grocery_status,
        shopping_trip_today=shopping_trip.model_dump() if shopping_trip else None,
        meal_prep_today=meal_prep.model_dump() if meal_prep else None,
        meal_review_items=meal_review_items,
        meal_schedule_requests=meal_schedule_requests,
        housework_today=housework_today,
        quick_housework_jobs=quick_housework_jobs,
        housework_review_items=housework_review_items,
        housework_schedule_requests=housework_schedule_requests,
        housework_conflicts=housework_conflicts,
        skipped_housework_to_reschedule=skipped_housework,
        finance_reminders=finance_reminders,
        finance_review_items=finance_review_items,
        finance_schedule_requests=finance_schedule_requests,
        fitness_today=fitness_today,
        garmin_summary=None,
        fitness_review_items=fitness_review_items,
        fitness_schedule_requests=fitness_schedule_requests,
        fitness_conflicts=fitness_conflicts,
        next_fitness_block=next_fitness_block,
        reminders_today=reminders_today,
        overdue_reminders=overdue_reminders,
        snoozed_reminders=snoozed_reminders,
        calendar_sync_status=calendar_sync_status,
        system_health_summary=get_system_health_summary(session),
        setup_status={
            "onboarding_status": setup_summary.onboarding.status,
            "current_step": setup_summary.onboarding.current_step,
            "completion_percentage": setup_summary.completion_percentage,
            "required_steps_completed": setup_summary.required_steps_completed,
        },
        setup_warnings=[item.model_dump(mode="json") for item in setup_summary.missing_items + setup_summary.recommended_actions],
        habit_streaks=[],
        daily_check_in=check_in,
        daily_closeout=closeout,
    )
