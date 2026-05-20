from __future__ import annotations

from datetime import date, datetime, time, timedelta

from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..core.review_queue import get_review_summary, is_snoozed
from ..core.system_log import record_system_log
from ..finance.scheduling_hooks import create_weekly_finance_review_request
from ..fitness.scheduling_hooks import create_next_week_fitness_requests
from ..fitness.metrics import miles_for
from ..fitness.garmin.sync import garmin_summary
from ..insights.engine import active_insights, run_insights
from ..models import (
    ActionItem,
    Bill,
    CalendarIntegration,
    CalendarSyncMapping,
    CleaningJob,
    CleaningJobChunk,
    DashboardWeeklyReviewSummary,
    FinanceImportRun,
    FitnessPlan,
    FitnessSettings,
    FinancialAccount,
    FinancialStatement,
    GroceryList,
    HomeRoom,
    HouseworkSupply,
    ImportedTransactionRaw,
    LiftingSetLog,
    LiftingWorkout,
    MealPlan,
    MealPlanEntry,
    MealPrepSession,
    NotificationEvent,
    PantryItem,
    Recipe,
    Reminder,
    ReviewItem,
    RunLog,
    RunningWorkout,
    Routine,
    ScheduleConflict,
    ScheduleRequest,
    ScheduledBlocksSummary,
    ShoppingTrip,
    StatementTransactionRaw,
    TimeBlock,
    Transaction,
    TransactionCategory,
    WeeklyReview,
    WeeklyReviewMetric,
    WeeklyReviewSetupSummary,
    utc_now,
)
from ..reminders.service import get_overdue_reminders
from ..scheduling.conflict_detection import detect_schedule_conflicts
from ..scheduling.planner_engine import process_pending_requests
from ..scheduling.time_utils import week_start_for
from .health_summary import get_system_health_summary


def week_bounds(value: date) -> tuple[date, date]:
    start = week_start_for(value)
    return start, start + timedelta(days=6)


def get_or_create_weekly_review(session: Session, week_start: date) -> WeeklyReview:
    week_start, week_end = week_bounds(week_start)
    review = session.exec(select(WeeklyReview).where(WeeklyReview.week_start == week_start).order_by(WeeklyReview.created_at.desc())).first()
    if review is None:
        review = WeeklyReview(week_start=week_start, week_start_date=week_start, week_end_date=week_end)
        session.add(review)
        session.commit()
        session.refresh(review)
    if review.week_start_date is None:
        review.week_start_date = week_start
    if review.week_end_date is None:
        review.week_end_date = week_end
    return review


def aggregate_block_metrics(blocks: list[TimeBlock]) -> list[ScheduledBlocksSummary]:
    by_category: dict[str, ScheduledBlocksSummary] = {}
    for block in blocks:
        summary = by_category.setdefault(block.category, ScheduledBlocksSummary(category=block.category))
        summary.planned_minutes += block.estimated_minutes
        if block.status == "completed":
            summary.completed_minutes += block.estimated_minutes
            summary.completed_count += 1
        if block.status == "skipped":
            summary.skipped_minutes += block.estimated_minutes
            summary.skipped_count += 1
    return sorted(by_category.values(), key=lambda item: item.category)


def sync_review_metrics(session: Session, review: WeeklyReview, metrics: list[ScheduledBlocksSummary]) -> list[WeeklyReviewMetric]:
    if review.id is None:
        return []
    existing = {metric.category: metric for metric in session.exec(select(WeeklyReviewMetric).where(WeeklyReviewMetric.weekly_review_id == review.id)).all()}
    saved: list[WeeklyReviewMetric] = []
    for summary in metrics:
        metric = existing.get(summary.category)
        if metric is None:
            metric = WeeklyReviewMetric(weekly_review_id=review.id, category=summary.category)
        metric.planned_minutes = summary.planned_minutes
        metric.completed_minutes = summary.completed_minutes
        metric.skipped_minutes = summary.skipped_minutes
        metric.completed_count = summary.completed_count
        metric.skipped_count = summary.skipped_count
        session.add(metric)
        saved.append(metric)
    session.commit()
    for metric in saved:
        session.refresh(metric)
    return saved


def get_weekly_review_dashboard(session: Session, week_start: date) -> DashboardWeeklyReviewSummary:
    week_start, week_end = week_bounds(week_start)
    blocks = list(
        session.exec(
            select(TimeBlock)
            .where(TimeBlock.date >= week_start, TimeBlock.date <= week_end)
            .order_by(TimeBlock.date, TimeBlock.start_time)
        ).all()
    )
    completed_blocks = [block for block in blocks if block.status == "completed"]
    skipped_blocks = [block for block in blocks if block.status == "skipped"]
    review_summary = get_review_summary(session)
    open_review_items = [
        item
        for item in session.exec(select(ReviewItem).where(ReviewItem.status == "open").order_by(ReviewItem.priority_score.desc(), ReviewItem.created_at.desc())).all()
        if not is_snoozed(item)
    ]
    schedule_conflicts = list(
        session.exec(
            select(ScheduleConflict)
            .where(ScheduleConflict.status == "open", ScheduleConflict.date >= week_start, ScheduleConflict.date <= week_end)
            .order_by(ScheduleConflict.created_at.desc())
        ).all()
    )
    stale_cutoff = utc_now() - timedelta(days=14)
    stale_requests = [
        request
        for request in session.exec(select(ScheduleRequest).where(ScheduleRequest.status == "pending")).all()
        if (request.created_at.replace(tzinfo=stale_cutoff.tzinfo) if request.created_at.tzinfo is None else request.created_at) < stale_cutoff
    ]
    completed_actions = list(
        session.exec(select(ActionItem).where(ActionItem.status == "completed").order_by(ActionItem.updated_at.desc())).all()
    )
    skipped_actions = list(session.exec(select(ActionItem).where(ActionItem.status == "skipped").order_by(ActionItem.updated_at.desc())).all())

    recent_cutoff = utc_now() - timedelta(days=7)
    successful_imports = list(
        session.exec(
            select(FinanceImportRun).where(
                FinanceImportRun.status.in_(["imported", "imported_with_review"]),
                FinanceImportRun.finished_at != None,  # noqa: E711
            )
        ).all()
    )
    failed_imports = list(session.exec(select(FinanceImportRun).where(FinanceImportRun.status == "failed")).all())
    needs_mapping_imports = list(session.exec(select(FinanceImportRun).where(FinanceImportRun.status == "needs_mapping")).all())
    tracked_accounts = list(
        session.exec(
            select(FinancialAccount).where(
                FinancialAccount.active == True,  # noqa: E712
                FinancialAccount.source == "file_import",
                FinancialAccount.name.in_(["TD Chequing", "TD Infinite Visa", "TD USD Visa", "American Express"]),
            )
        ).all()
    )
    def is_recent(value: datetime | None) -> bool:
        if value is None:
            return False
        comparable = value.replace(tzinfo=recent_cutoff.tzinfo) if value.tzinfo is None else value
        return comparable >= recent_cutoff

    imported_recently = {
        account.name: any(
            (run.final_account_id == account.id or run.detected_account_id == account.id) and is_recent(run.finished_at)
            for run in successful_imports
        )
        for account in tracked_accounts
    }
    uncategorized_transactions = list(
        session.exec(select(Transaction).where(Transaction.source == "file_import", Transaction.category_id == None)).all()  # noqa: E711
    )
    raw_review_rows = list(session.exec(select(ImportedTransactionRaw).where(ImportedTransactionRaw.status == "needs_review")).all())
    statement_review_rows = list(session.exec(select(StatementTransactionRaw).where(StatementTransactionRaw.status == "needs_review")).all())
    categories = {category.id: category.name for category in session.exec(select(TransactionCategory)).all() if category.id is not None}
    week_transactions = list(session.exec(select(Transaction).where(Transaction.date >= week_start, Transaction.date <= week_end)).all())
    spending_by_category: dict[str, float] = {}
    for transaction in week_transactions:
        if transaction.transaction_type == "expense":
            spending_by_category[categories.get(transaction.category_id, "Uncategorized")] = spending_by_category.get(categories.get(transaction.category_id, "Uncategorized"), 0) + abs(transaction.amount)
    upcoming_bills = list(session.exec(select(Bill).where(Bill.active == True)).all())  # noqa: E712
    last_amex_statement = session.exec(
        select(FinancialStatement)
        .where(FinancialStatement.institution == "American Express")
        .order_by(FinancialStatement.statement_date.desc(), FinancialStatement.created_at.desc())
    ).first()
    finance_summary = {
        "successful_imports": len(successful_imports),
        "failed_imports": len(failed_imports),
        "needs_mapping": len(needs_mapping_imports),
        "td_chequing_imported_last_7_days": imported_recently.get("TD Chequing", False),
        "td_infinite_imported_last_7_days": imported_recently.get("TD Infinite Visa", False),
        "td_usd_visa_imported_last_7_days": imported_recently.get("TD USD Visa", False),
        "amex_imported_last_7_days": imported_recently.get("American Express", False),
        "uncategorized_transactions": len(uncategorized_transactions),
        "transactions_needing_review": len(raw_review_rows) + len(statement_review_rows),
        "spending_by_category": spending_by_category,
        "upcoming_bills": len(upcoming_bills),
        "last_amex_statement_balance": last_amex_statement.new_balance if last_amex_statement else None,
        "last_amex_payment_due_date": last_amex_statement.payment_due_date if last_amex_statement else None,
    }

    meal_entries = list(session.exec(select(MealPlanEntry).where(MealPlanEntry.date >= week_start, MealPlanEntry.date <= week_end)).all())
    next_week_start = week_start + timedelta(days=7)
    next_week_end = next_week_start + timedelta(days=6)
    next_week_plan = session.exec(
        select(MealPlan).where(MealPlan.week_start_date == next_week_start, MealPlan.status.in_(["draft", "active"])).order_by(MealPlan.created_at.desc())
    ).first()
    next_week_grocery = (
        session.exec(select(GroceryList).where(GroceryList.meal_plan_id == next_week_plan.id, GroceryList.status.in_(["draft", "active"]))).first()
        if next_week_plan and next_week_plan.id
        else None
    )
    next_week_shopping_trips = list(
        session.exec(select(ShoppingTrip).where(ShoppingTrip.planned_date >= next_week_start, ShoppingTrip.planned_date <= next_week_end)).all()
    )
    next_week_prep_sessions = list(
        session.exec(select(MealPrepSession).where(MealPrepSession.planned_date >= next_week_start, MealPrepSession.planned_date <= next_week_end)).all()
    )
    meal_requests = list(session.exec(select(ScheduleRequest).where(ScheduleRequest.source_module == "meals", ScheduleRequest.status.in_(["pending", "scheduled"]))).all())
    low_stock_staples = [
        item
        for item in session.exec(select(PantryItem).where(PantryItem.active == True, PantryItem.staple == True)).all()  # noqa: E712
        if item.low_stock_threshold is not None and (item.quantity or 0) <= item.low_stock_threshold
    ]
    meals_summary = {
        "planned": len(meal_entries),
        "cooked": len([entry for entry in meal_entries if entry.status in {"cooked", "made"} or entry.was_made]),
        "skipped": len([entry for entry in meal_entries if entry.status == "skipped" or entry.was_skipped]),
        "next_week_has_meal_plan": next_week_plan is not None,
        "next_week_has_grocery_list": next_week_grocery is not None,
        "grocery_shopping_requested_or_scheduled": any(trip.schedule_request_id or trip.planner_time_block_id for trip in next_week_shopping_trips)
        or any(request.source_object_type in {"ShoppingTrip", "grocery_list"} for request in meal_requests),
        "meal_prep_requested_or_scheduled": any(session.schedule_request_id or session.planner_time_block_id for session in next_week_prep_sessions)
        or any(request.source_object_type in {"MealPrepSession", "meal_plan"} and "meal prep" in request.title.lower() for request in meal_requests),
        "low_stock_pantry_staples": len(low_stock_staples),
    }

    housework_chunks = list(session.exec(select(CleaningJobChunk).where(CleaningJobChunk.scheduled_date >= week_start, CleaningJobChunk.scheduled_date <= week_end)).all())
    housework_jobs_by_id = {
        job.id: job
        for job in session.exec(select(CleaningJob)).all()
        if job.id is not None
    }
    rooms_by_id = {
        room.id: room.name
        for room in session.exec(select(HomeRoom)).all()
        if room.id is not None
    }
    completed_housework_jobs = [
        housework_jobs_by_id.get(chunk.cleaning_job_id)
        for chunk in housework_chunks
        if chunk.status == "completed" and housework_jobs_by_id.get(chunk.cleaning_job_id) is not None
    ]
    active_housework_jobs = list(session.exec(select(CleaningJob).where(CleaningJob.status.in_(["approved", "scheduled", "skipped", "suggested"]))).all())
    room_counts: dict[int, int] = {}
    for job in active_housework_jobs:
        if job.room_id is not None:
            room_counts[job.room_id] = room_counts.get(job.room_id, 0) + 1
    low_stock_housework_supplies = [
        supply
        for supply in session.exec(select(HouseworkSupply).where(HouseworkSupply.active == True, HouseworkSupply.staple == True)).all()  # noqa: E712
        if supply.low_stock_threshold is not None and (supply.quantity or 0) <= supply.low_stock_threshold
    ]
    overdue_recurring = [
        job.title
        for job in active_housework_jobs
        if job.recurrence_rule and job.due_date is not None and job.due_date < week_end and job.status != "completed"
    ]
    housework_summary = {
        "scheduled": len(housework_chunks),
        "completed": len([chunk for chunk in housework_chunks if chunk.status == "completed"]),
        "skipped": len([chunk for chunk in housework_chunks if chunk.status == "skipped"]),
        "scheduled_minutes": sum(chunk.estimated_minutes for chunk in housework_chunks),
        "completed_minutes": sum(chunk.estimated_minutes for chunk in housework_chunks if chunk.status == "completed"),
        "rooms_cleaned": sorted({rooms_by_id.get(job.room_id, "General") for job in completed_housework_jobs if job is not None}),
        "overdue_recurring_jobs": overdue_recurring,
        "rooms_with_high_attention": [
            rooms_by_id.get(room_id, "General")
            for room_id, _ in sorted(room_counts.items(), key=lambda item: item[1], reverse=True)[:5]
        ],
        "low_stock_supplies": len(low_stock_housework_supplies),
        "suggested_next_week_minutes": min(150, max(30, sum(job.estimated_minutes for job in active_housework_jobs if job.status in {"approved", "skipped"}))),
    }

    active_fitness_plan = session.exec(select(FitnessPlan).where(FitnessPlan.status == "active").order_by(FitnessPlan.created_at.desc())).first()
    fitness_settings = session.exec(select(FitnessSettings).order_by(FitnessSettings.id)).first()
    running_workouts = list(session.exec(select(RunningWorkout).where(RunningWorkout.planned_date >= week_start, RunningWorkout.planned_date <= week_end)).all())
    lifting_workouts = list(session.exec(select(LiftingWorkout).where(LiftingWorkout.planned_date >= week_start, LiftingWorkout.planned_date <= week_end)).all())
    run_logs = list(session.exec(select(RunLog).where(RunLog.date >= week_start, RunLog.date <= week_end)).all())
    lifting_ids = {workout.id for workout in lifting_workouts if workout.id is not None}
    lifting_logs = [log for log in session.exec(select(LiftingSetLog)).all() if log.lifting_workout_id in lifting_ids and log.completed]
    hard_workout_count = len([run for run in running_workouts if run.planned_intensity == "hard" or run.workout_type in {"tempo", "intervals", "race"}]) + len(
        [lift for lift in lifting_workouts if lift.focus in {"lower", "legs"}]
    )
    fitness_summary = {
        "planned_runs": len(running_workouts),
        "completed_runs": len([run for run in running_workouts if run.status == "completed"]),
        "total_mileage": round(sum(miles_for(log.distance, log.distance_unit) for log in run_logs), 2),
        "mileage_target": active_fitness_plan.weekly_mileage_target if active_fitness_plan else (fitness_settings.weekly_running_target if fitness_settings else 20),
        "planned_lifts": len(lifting_workouts),
        "completed_lifts": len([lift for lift in lifting_workouts if lift.status == "completed"]),
        "skipped_workouts": len([run for run in running_workouts if run.status == "skipped"]) + len([lift for lift in lifting_workouts if lift.status == "skipped"]),
        "hard_workout_count": hard_workout_count,
        "lifting_volume": round(sum((log.reps or 0) * (log.weight or 0) for log in lifting_logs), 2),
        "notes_for_next_week": "Keep manual logs current so planned versus completed training stays useful.",
    }
    garmin = garmin_summary(session, week_start, week_end)
    fitness_summary.update(
        {
            "garmin_imported_mileage": round(sum(miles_for(log.distance, log.distance_unit) for log in run_logs if log.source == "garmin"), 2),
            "weekly_steps_total": garmin.weekly_steps_total,
            "weekly_steps_average": garmin.weekly_steps_average,
            "step_goal_days_hit": garmin.step_goal_days_hit,
            "highest_step_day": garmin.highest_step_day.date if garmin.highest_step_day else None,
            "lowest_step_day": garmin.lowest_step_day.date if garmin.lowest_step_day else None,
            "vo2_max_latest": garmin.latest_vo2_max.vo2_max if garmin.latest_vo2_max else None,
            "vo2_max_change": garmin.vo2_max_change,
            "latest_sleep_seconds": garmin.latest_sleep.duration_seconds if garmin.latest_sleep else None,
            "latest_hrv_status": garmin.latest_hrv.hrv_status if garmin.latest_hrv else None,
            "latest_body_battery_low": garmin.latest_body_battery.body_battery_low if garmin.latest_body_battery else None,
            "latest_training_readiness": garmin.latest_recovery.training_readiness if garmin.latest_recovery else None,
            "activities_imported_this_week": garmin.activities_imported_count,
        }
    )

    week_start_dt = datetime.combine(week_start, time.min)
    week_end_dt = datetime.combine(week_end, time.max)
    reminder_events = list(
        session.exec(
            select(NotificationEvent).where(NotificationEvent.created_at >= week_start_dt, NotificationEvent.created_at <= week_end_dt)
        ).all()
    )
    overdue_reminders = get_overdue_reminders(session)
    repeated_snoozes = [
        reminder_id
        for reminder_id in {event.reminder_id for event in reminder_events if event.reminder_id is not None}
        if len([event for event in reminder_events if event.reminder_id == reminder_id and event.event_type == "snoozed"]) >= 2
    ]
    reminders_summary = {
        "completed_this_week": len([event for event in reminder_events if event.event_type == "completed"]),
        "dismissed_this_week": len([event for event in reminder_events if event.event_type == "dismissed"]),
        "triggered_this_week": len([event for event in reminder_events if event.event_type == "triggered"]),
        "overdue": len(overdue_reminders),
        "repeated_snoozes": len(repeated_snoozes),
        "active_reminders": len(list(session.exec(select(Reminder).where(Reminder.status.in_(["pending", "triggered", "snoozed"]))).all())),
    }

    integration = session.exec(select(CalendarIntegration).where(CalendarIntegration.provider == "google")).first()
    calendar_sync_summary = {
        "status": integration.status if integration else "disconnected",
        "last_sync_at": integration.last_sync_at if integration else None,
        "last_busy_import_at": integration.last_busy_import_at if integration else None,
        "last_sync_status": integration.last_sync_status if integration else None,
        "sync_errors": len([block for block in blocks if block.google_sync_status == "error"]),
        "synced_time_blocks": len(
            list(
                session.exec(
                    select(CalendarSyncMapping).where(
                        CalendarSyncMapping.provider == "google",
                        CalendarSyncMapping.local_object_type == "time_block",
                        CalendarSyncMapping.status == "active",
                        CalendarSyncMapping.last_synced_at != None,  # noqa: E711
                        CalendarSyncMapping.last_synced_at >= datetime.combine(week_start, time.min),
                        CalendarSyncMapping.last_synced_at <= datetime.combine(week_end, time.max),
                    )
                ).all()
            )
        ),
        "google_busy_conflicts": len([conflict for conflict in schedule_conflicts if conflict.source_module == "calendar" and conflict.conflict_type == "overlap"]),
    }
    metrics = aggregate_block_metrics(blocks)
    review = get_or_create_weekly_review(session, week_start)
    saved_metrics = sync_review_metrics(session, review, metrics)
    suggested_next_week_actions = list(
        session.exec(select(ActionItem).where(ActionItem.status == "suggested").order_by(ActionItem.created_at.desc()).limit(8)).all()
    )
    return DashboardWeeklyReviewSummary(
        week_start_date=week_start,
        week_end_date=week_end,
        scheduled_blocks_summary=metrics,
        completed_blocks=completed_blocks,
        skipped_blocks=skipped_blocks,
        open_review_items=open_review_items,
        review_queue_summary=review_summary.model_dump(),
        schedule_conflicts=schedule_conflicts,
        stale_schedule_requests=stale_requests,
        action_items_completed=completed_actions[:12],
        action_items_skipped=skipped_actions[:12],
        finance_summary=finance_summary,
        meals_summary=meals_summary,
        housework_summary=housework_summary,
        fitness_summary=fitness_summary,
        reminders_summary=reminders_summary,
        calendar_sync_summary=calendar_sync_summary,
        system_health_summary=get_system_health_summary(session),
        suggested_next_week_actions=suggested_next_week_actions,
        weekly_insights=active_insights(session, exclude_source_module="ai_insights", limit=8),
        existing_weekly_review=review,
        metrics=saved_metrics,
    )


def generate_weekly_review_summary(session: Session, week_start: date) -> WeeklyReview:
    dashboard = get_weekly_review_dashboard(session, week_start)
    review = get_or_create_weekly_review(session, dashboard.week_start_date)
    completed_count = len(dashboard.completed_blocks)
    skipped_count = len(dashboard.skipped_blocks)
    conflict_count = len(dashboard.schedule_conflicts)
    review.summary = (
        f"Planned {sum(item.planned_minutes for item in dashboard.scheduled_blocks_summary)} minutes, "
        f"completed {completed_count} blocks, skipped {skipped_count} blocks, with {conflict_count} open schedule conflicts."
    )
    review.wins = ", ".join(block.title for block in dashboard.completed_blocks[:5]) or "No completed blocks recorded yet."
    review.blockers = ", ".join(conflict.title for conflict in dashboard.schedule_conflicts[:5]) or "No active schedule blockers."
    heavy = [item.category for item in dashboard.scheduled_blocks_summary if item.planned_minutes >= 240]
    review.too_heavy_categories = ", ".join(heavy)
    review.updated_at = utc_now()
    session.add(review)
    session.commit()
    session.refresh(review)
    return review


def complete_weekly_review(session: Session, review: WeeklyReview) -> WeeklyReview:
    review.status = "completed"
    review.completed_at = utc_now()
    review.updated_at = utc_now()
    session.add(review)
    session.commit()
    session.refresh(review)
    record_audit_log(
        session,
        actor="user",
        module="dashboard",
        action="complete_weekly_review",
        object_type="weekly_review",
        object_id=review.id,
        after=review.model_dump(),
    )
    return review


def verify_routine(session: Session, title: str, category: str, day_of_week: int, start: time, minutes: int) -> str:
    existing = session.exec(select(Routine).where(Routine.title == title)).first()
    end_minutes = start.hour * 60 + start.minute + minutes
    end = time(hour=min(23, end_minutes // 60), minute=end_minutes % 60)
    if existing is None:
        session.add(
            Routine(
                title=title,
                category=category,
                day_of_week=day_of_week,
                start_time=start,
                end_time=end,
                estimated_minutes=minutes,
                priority="medium",
                rigidity="anchored",
                recurrence="weekly",
                status="active",
            )
        )
        session.commit()
    return title


def setup_next_week(session: Session, week_start: date) -> WeeklyReviewSetupSummary:
    next_week_start, next_week_end = week_bounds(week_start)
    create_weekly_finance_review_request(session, latest_date=next_week_end)
    create_next_week_fitness_requests(session, week_start=next_week_start)
    result = process_pending_requests(session, start_date=next_week_start, end_date=next_week_end)
    conflicts = detect_schedule_conflicts(session, start_date=next_week_start, end_date=next_week_end)
    insight_run = run_insights(session, run_type="weekly", start_date=next_week_start, end_date=next_week_end)
    routines = [
        verify_routine(session, "Weekly Review", "planning", 6, time(18, 0), 60),
        verify_routine(session, "Grocery Planning", "meals", 6, time(12, 0), 20),
        verify_routine(session, "Grocery Shopping", "meals", 6, time(14, 0), 60),
        verify_routine(session, "Meal Prep", "meals", 6, time(16, 0), 90),
        verify_routine(session, "Weekly Finance Review", "finance", 6, time(19, 0), 30),
        verify_routine(session, "Weekly Apartment Reset", "housework", 6, time(17, 0), 30),
    ]
    critical = [conflict for conflict in conflicts if conflict.severity == "critical" and conflict.status == "open"]
    summary = WeeklyReviewSetupSummary(
        next_week_start=next_week_start,
        next_week_end=next_week_end,
        scheduled_requests=len(result.scheduled_requests),
        pending_requests=len(result.pending_requests),
        conflicts_found=len(conflicts),
        critical_conflicts=len(critical),
        routines_verified=routines,
        message=f"Next week setup completed. Weekly insights run created {insight_run.insights_created} insight(s).",
    )
    record_audit_log(
        session,
        actor="system",
        module="dashboard",
        action="setup_next_week",
        object_type="weekly_review",
        object_id=None,
        after=summary.model_dump(),
    )
    record_system_log(
        session,
        level="info",
        module="dashboard",
        message="Next week setup completed",
        details=summary.model_dump(),
    )
    return summary
