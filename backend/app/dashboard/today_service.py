from __future__ import annotations

import calendar
from datetime import date, datetime, time, timedelta

from sqlmodel import Session, select

from ..calendar_integrations.import_filters import retire_unwanted_google_import_blocks
from ..core.review_queue import get_review_summary, is_snoozed, review_preset_matches
from ..core.habit_streaks import compute_active_habit_streaks
from ..reminders.scheduler import run_reminder_trigger_check
from ..reminders.service import get_overdue_reminders, get_today_reminders
from ..settings.setup_checks import run_setup_checks
from ..fitness.garmin.sync import garmin_summary
from ..insights.engine import active_insights
from ..meals.nutrition_review import run_due_weekly_nutrition_review
from ..meals.pantry import run_pantry_expiry_review
from ..models import (
    ActionItem,
    Bill,
    CalendarIntegration,
    CleaningJobChunk,
    FinanceImportRun,
    FinancialAccount,
    FinancialStatement,
    LiftingWorkout,
    GoogleBusyEvent,
    DailyCheckIn,
    DailyCloseout,
    GroceryList,
    ImportedTransactionRaw,
    MealPrepSession,
    MealPlanEntry,
    Recipe,
    ReviewItem,
    RunningWorkout,
    ScheduleConflict,
    ScheduleRequest,
    ShoppingTrip,
    StatementTransactionRaw,
    TimeBlock,
    TodayDashboardSummary,
)
from .health_summary import get_system_health_summary
from .daily_autopilot import build_daily_autopilot
from .daily_briefing import get_or_generate_daily_briefing


PRIORITY_WEIGHT = {"high": 0, "medium": 1, "low": 2}


def due_date_for_bill(bill: Bill, target: date) -> date:
    if bill.due_date is not None and bill.due_date >= target:
        return bill.due_date
    last_day = calendar.monthrange(target.year, target.month)[1]
    return date(target.year, target.month, min(bill.due_day, last_day))


def get_today_dashboard(session: Session, target_date: date) -> TodayDashboardSummary:
    run_reminder_trigger_check(session)
    run_due_weekly_nutrition_review(session)
    run_pantry_expiry_review(session)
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
    recipe_by_id = {
        recipe.id: recipe.title
        for recipe in session.exec(select(Recipe)).all()
        if recipe.id is not None
    }
    meals_today = [
        {
            "id": entry.id,
            "meal_slot": entry.meal_slot,
            "recipe": recipe_by_id.get(entry.recipe_id, entry.notes or "No matching recipe"),
            "status": entry.status,
            "servings_planned": entry.servings_planned,
        }
        for entry in session.exec(select(MealPlanEntry).where(MealPlanEntry.date == target_date)).all()
    ]
    latest_grocery = session.exec(select(GroceryList).order_by(GroceryList.created_at.desc())).first()
    grocery_status = (
        {"id": latest_grocery.id, "name": latest_grocery.name, "status": latest_grocery.status, "week_start_date": latest_grocery.week_start_date}
        if latest_grocery
        else None
    )
    shopping_trip = session.exec(select(ShoppingTrip).where(ShoppingTrip.planned_date == target_date).order_by(ShoppingTrip.planned_start_time)).first()
    meal_prep = session.exec(select(MealPrepSession).where(MealPrepSession.planned_date == target_date).order_by(MealPrepSession.planned_start_time)).first()
    meal_review_items = list(
        session.exec(
            select(ReviewItem)
            .where(ReviewItem.source_module == "meals", ReviewItem.status == "open")
            .order_by(ReviewItem.created_at.desc())
            .limit(5)
        ).all()
    )
    meal_schedule_requests = list(
        session.exec(
            select(ScheduleRequest)
            .where(ScheduleRequest.source_module == "meals", ScheduleRequest.status.in_(["pending", "scheduled"]))
            .order_by(ScheduleRequest.created_at.desc())
            .limit(5)
        ).all()
    )
    housework_today = [
        {
            "id": chunk.id,
            "title": chunk.title,
            "status": chunk.status,
            "estimated_minutes": chunk.estimated_minutes,
        }
        for chunk in session.exec(select(CleaningJobChunk).where(CleaningJobChunk.scheduled_date == target_date)).all()
    ]
    quick_housework_jobs = [
        {
            "id": chunk.id,
            "title": chunk.title,
            "status": chunk.status,
            "estimated_minutes": chunk.estimated_minutes,
        }
        for chunk in session.exec(
            select(CleaningJobChunk)
            .where(CleaningJobChunk.status == "approved", CleaningJobChunk.estimated_minutes <= 15)
            .order_by(CleaningJobChunk.estimated_minutes, CleaningJobChunk.created_at)
            .limit(6)
        ).all()
    ]
    housework_review_items = list(
        session.exec(
            select(ReviewItem)
            .where(ReviewItem.source_module == "housework", ReviewItem.status == "open")
            .order_by(ReviewItem.created_at.desc())
            .limit(5)
        ).all()
    )
    housework_schedule_requests = list(
        session.exec(
            select(ScheduleRequest)
            .where(ScheduleRequest.source_module == "housework", ScheduleRequest.status.in_(["pending", "scheduled"]))
            .order_by(ScheduleRequest.created_at.desc())
            .limit(5)
        ).all()
    )
    housework_conflicts = [conflict for conflict in conflicts if conflict.source_module == "housework"]
    skipped_housework = [
        {
            "id": chunk.id,
            "title": chunk.title,
            "estimated_minutes": chunk.estimated_minutes,
        }
        for chunk in session.exec(select(CleaningJobChunk).where(CleaningJobChunk.status == "skipped").limit(6)).all()
    ]
    finance_reminders = []
    for bill in session.exec(select(Bill).where(Bill.active == True)).all():  # noqa: E712
        due_date = due_date_for_bill(bill, target_date)
        if target_date <= due_date <= target_date + timedelta(days=7):
            finance_reminders.append({"type": "upcoming_bill", "id": bill.id, "name": bill.name, "amount": bill.amount, "due_date": due_date, "autopay": bill.autopay})
    failed_imports = list(session.exec(select(FinanceImportRun).where(FinanceImportRun.status == "failed").order_by(FinanceImportRun.started_at.desc()).limit(5)).all())
    for run in failed_imports:
        finance_reminders.append({"type": "failed_import", "id": run.id, "name": run.original_filename, "status": run.status, "error": run.error_message})
    latest_import = session.exec(
        select(FinanceImportRun)
        .where(FinanceImportRun.status.in_(["imported", "imported_with_review"]))
        .order_by(FinanceImportRun.finished_at.desc())
    ).first()
    if latest_import is not None:
        final_account = session.get(FinancialAccount, latest_import.final_account_id) if latest_import.final_account_id is not None else None
        finance_reminders.append({"type": "latest_import", "id": latest_import.id, "name": latest_import.original_filename, "finished_at": latest_import.finished_at, "account": final_account.name if final_account else latest_import.detected_account_name})
    raw_review_count = len(list(session.exec(select(ImportedTransactionRaw).where(ImportedTransactionRaw.status == "needs_review")).all()))
    statement_review_count = len(list(session.exec(select(StatementTransactionRaw).where(StatementTransactionRaw.status == "needs_review")).all()))
    if raw_review_count or statement_review_count:
        finance_reminders.append({"type": "transactions_needing_review", "count": raw_review_count + statement_review_count})
    amex_statement = session.exec(
        select(FinancialStatement)
        .where(FinancialStatement.institution == "American Express")
        .order_by(FinancialStatement.payment_due_date.desc(), FinancialStatement.created_at.desc())
    ).first()
    if amex_statement and amex_statement.payment_due_date:
        finance_reminders.append({"type": "amex_due_date", "due_date": amex_statement.payment_due_date, "balance": amex_statement.new_balance})
    finance_review_items = list(
        session.exec(select(ReviewItem).where(ReviewItem.source_module == "finance", ReviewItem.status == "open").order_by(ReviewItem.created_at.desc()).limit(5)).all()
    )
    finance_schedule_requests = list(
        session.exec(
            select(ScheduleRequest)
            .where(ScheduleRequest.source_module == "finance", ScheduleRequest.status.in_(["pending", "scheduled"]))
            .order_by(ScheduleRequest.created_at.desc())
            .limit(5)
        ).all()
    )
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
    garmin = garmin_summary(session, target_date - timedelta(days=6), target_date)

    integration = session.exec(select(CalendarIntegration).where(CalendarIntegration.provider == "google")).first()
    sync_errors = len([block for block in blocks if block.google_sync_status == "error"])
    unsynced_blocks = len([block for block in blocks if block.sync_to_google_calendar and block.google_sync_status in {"not_synced", "syncing"}])
    google_busy_conflicts = len([conflict for conflict in conflicts if conflict.source_module == "calendar" and conflict.conflict_type == "overlap"])
    calendar_sync_status = {
        "status": integration.status if integration else "disconnected",
        "last_sync_at": integration.last_sync_at if integration else None,
        "last_busy_import_at": integration.last_busy_import_at if integration else None,
        "last_sync_status": integration.last_sync_status if integration else None,
        "life_assistant_calendar_id": integration.life_assistant_calendar_id if integration else None,
        "life_assistant_calendar_name": integration.life_assistant_calendar_name if integration else None,
        "sync_errors_today": sync_errors,
        "unsynced_time_blocks_today": unsynced_blocks,
        "google_busy_conflicts_today": google_busy_conflicts,
        "external_busy_events_today": len(
            list(
                session.exec(
                    select(GoogleBusyEvent).where(
                        GoogleBusyEvent.status.notin_(["cancelled", "filtered", "ignored", "archived"]),
                        GoogleBusyEvent.transparency != "transparent",
                        GoogleBusyEvent.start_time <= datetime.combine(target_date, time.max),
                        GoogleBusyEvent.end_time >= datetime.combine(target_date, time.min),
                    )
                ).all()
            )
        ),
    }
    check_in = session.exec(select(DailyCheckIn).where(DailyCheckIn.date == target_date).order_by(DailyCheckIn.created_at.desc())).first()
    closeout = session.exec(select(DailyCloseout).where(DailyCloseout.date == target_date).order_by(DailyCloseout.created_at.desc())).first()
    next_fitness_block = session.exec(
        select(TimeBlock)
        .where(TimeBlock.category == "fitness", TimeBlock.date >= target_date, TimeBlock.status.in_(["scheduled", "planned"]))
        .order_by(TimeBlock.date, TimeBlock.start_time)
    ).first()
    reminders_today = get_today_reminders(session, target_date)
    overdue_reminders = get_overdue_reminders(session)
    snoozed_reminders = [
        reminder
        for reminder in reminders_today
        if reminder.status == "snoozed"
    ]
    setup_summary = run_setup_checks(session, create_reviews=False)

    return TodayDashboardSummary(
        date=target_date,
        daily_autopilot=build_daily_autopilot(session, target_date).model_dump(mode="json"),
        daily_briefing=get_or_generate_daily_briefing(session, target_date),
        top_insights=active_insights(session, exclude_source_module="ai_insights", limit=5),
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
        garmin_summary=garmin.model_dump(mode="json"),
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
        habit_streaks=compute_active_habit_streaks(session),
        daily_check_in=check_in,
        daily_closeout=closeout,
    )
