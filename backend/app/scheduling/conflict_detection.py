from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from ..core.review_queue import create_review_item, dismiss_review_item, resolve_review_item
from ..core.system_log import record_system_log
from ..models import (
    CategoryLoadLimit,
    CleaningJob,
    CleaningJobChunk,
    Bill,
    FinancialAccount,
    FinanceImportRun,
    FinancialStatement,
    FitnessSettings,
    GarminBodyBatteryMetric,
    GarminDailyStepMetric,
    GarminRecoveryMetric,
    GarminSleepMetric,
    GarminStressMetric,
    GarminVO2MaxMetric,
    GoogleBusyEvent,
    GroceryList,
    GroceryListItem,
    HomePhotoAssessment,
    HouseworkSettings,
    ImportedTransactionRaw,
    LiftingWorkout,
    MealPlan,
    MealPrepSession,
    ReviewItem,
    RunningWorkout,
    ScheduleConflict,
    ScheduleConflictCreate,
    ScheduleRequest,
    ShoppingTrip,
    StatementTransactionRaw,
    TimeBlock,
    utc_now,
)
from .time_utils import overlaps, week_start_for


SUPPORTED_AUTO_RESOLVE_TYPES = {
    "overlap",
    "overbooked_day",
    "category_limit_exceeded",
    "unscheduled_required_item",
    "calendar_sync_error",
    "stale_schedule_request",
    "unrealistic_duration",
    "missing_dependency",
}


def ensure_aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def conflict_key(conflict: ScheduleConflict | ScheduleConflictCreate) -> tuple:
    return (
        conflict.date,
        conflict.conflict_type,
        conflict.title,
        conflict.source_module,
        conflict.source_object_type,
        conflict.source_object_id,
        conflict.related_time_block_id,
        conflict.related_schedule_request_id,
    )


def create_or_keep_conflict(session: Session, payload: ScheduleConflictCreate) -> ScheduleConflict:
    existing = session.exec(
        select(ScheduleConflict).where(
            ScheduleConflict.status == "open",
            ScheduleConflict.date == payload.date,
            ScheduleConflict.conflict_type == payload.conflict_type,
            ScheduleConflict.title == payload.title,
            ScheduleConflict.source_module == payload.source_module,
            ScheduleConflict.source_object_type == payload.source_object_type,
            ScheduleConflict.source_object_id == payload.source_object_id,
            ScheduleConflict.related_time_block_id == payload.related_time_block_id,
            ScheduleConflict.related_schedule_request_id == payload.related_schedule_request_id,
        )
    ).first()
    if existing is not None:
        return existing

    conflict = ScheduleConflict.model_validate(payload)
    session.add(conflict)
    session.commit()
    session.refresh(conflict)
    if conflict.severity in {"warning", "critical"}:
        create_review_item(
            session,
            source_module="scheduling",
            source_object_type="schedule_conflict",
            source_object_id=conflict.id,
            title=conflict.title,
            description=conflict.description,
            severity="important" if conflict.severity == "critical" else "warning",
            action_url="/planner/conflicts",
        )
    return conflict


def resolve_conflict(session: Session, conflict: ScheduleConflict) -> ScheduleConflict:
    conflict.status = "resolved"
    conflict.resolved_at = utc_now()
    session.add(conflict)
    session.commit()
    session.refresh(conflict)
    review = session.exec(
        select(ReviewItem).where(
            ReviewItem.source_module == "scheduling",
            ReviewItem.source_object_type == "schedule_conflict",
            ReviewItem.source_object_id == conflict.id,
            ReviewItem.status == "open",
        )
    ).first()
    if review is not None:
        resolve_review_item(session, review)
    return conflict


def dismiss_conflict(session: Session, conflict: ScheduleConflict) -> ScheduleConflict:
    conflict.status = "dismissed"
    conflict.resolved_at = utc_now()
    session.add(conflict)
    session.commit()
    session.refresh(conflict)
    review = session.exec(
        select(ReviewItem).where(
            ReviewItem.source_module == "scheduling",
            ReviewItem.source_object_type == "schedule_conflict",
            ReviewItem.source_object_id == conflict.id,
            ReviewItem.status == "open",
        )
    ).first()
    if review is not None:
        dismiss_review_item(session, review)
    return conflict


def blocks_in_range(session: Session, start_date: date | None, end_date: date | None) -> list[TimeBlock]:
    statement = (
        select(TimeBlock)
        .where(TimeBlock.status.notin_(["cancelled", "skipped", "completed", "archived"]))
        .order_by(TimeBlock.date, TimeBlock.start_time)
    )
    if start_date is not None:
        statement = statement.where(TimeBlock.date >= start_date)
    if end_date is not None:
        statement = statement.where(TimeBlock.date <= end_date)
    return list(session.exec(statement).all())


def naive_datetime(value: datetime) -> datetime:
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def detect_schedule_conflicts(
    session: Session,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    stale_days: int = 14,
) -> list[ScheduleConflict]:
    today = date.today()
    candidates: list[ScheduleConflictCreate] = []
    blocks = blocks_in_range(session, start_date, end_date)
    blocks_by_date: dict[date, list[TimeBlock]] = {}
    for block in blocks:
        blocks_by_date.setdefault(block.date, []).append(block)

    for target_date, day_blocks in blocks_by_date.items():
        for index, block in enumerate(day_blocks):
            for other in day_blocks[index + 1 :]:
                if overlaps(block.start_time, block.end_time, other.start_time, other.end_time):
                    fixed_involved = block.rigidity == "fixed" or other.rigidity == "fixed"
                    candidates.append(
                        ScheduleConflictCreate(
                            date=target_date,
                            conflict_type="overlap",
                            severity="critical" if fixed_involved else "warning",
                            title=f"Overlapping blocks on {target_date.isoformat()}",
                            description=f"{block.title} overlaps with {other.title}.",
                            source_module="planner",
                            source_object_type="time_block",
                            source_object_id=block.id,
                            related_time_block_id=block.id,
                        )
                    )

        non_rest_minutes = sum(block.estimated_minutes for block in day_blocks if block.category not in {"rest", "sleep"})
        if non_rest_minutes > 600:
            candidates.append(
                ScheduleConflictCreate(
                    date=target_date,
                    conflict_type="overbooked_day",
                    severity="warning",
                    title=f"Overbooked day on {target_date.isoformat()}",
                    description=f"{non_rest_minutes} non-rest minutes are scheduled.",
                    source_module="planner",
                )
            )

    active_limits = list(session.exec(select(CategoryLoadLimit).where(CategoryLoadLimit.active == True)).all())  # noqa: E712
    for limit in active_limits:
        for target_date, day_blocks in blocks_by_date.items():
            category_blocks = [block for block in day_blocks if block.category == limit.category]
            day_minutes = sum(block.estimated_minutes for block in category_blocks)
            if limit.max_minutes_per_day is not None and day_minutes > limit.max_minutes_per_day:
                candidates.append(
                    ScheduleConflictCreate(
                        date=target_date,
                        conflict_type="category_limit_exceeded",
                        severity="warning",
                        title=f"{limit.category.title()} daily load exceeded",
                        description=f"{day_minutes} minutes scheduled; limit is {limit.max_minutes_per_day}.",
                        source_module="scheduling",
                        source_object_type="category_load_limit",
                        source_object_id=limit.id,
                    )
                )

        if limit.max_minutes_per_week is not None:
            week_totals: dict[date, int] = {}
            for block in blocks:
                if block.category == limit.category:
                    week_start = week_start_for(block.date)
                    week_totals[week_start] = week_totals.get(week_start, 0) + block.estimated_minutes
            for week_start, week_minutes in week_totals.items():
                if week_minutes > limit.max_minutes_per_week:
                    candidates.append(
                        ScheduleConflictCreate(
                            date=week_start,
                            conflict_type="category_limit_exceeded",
                            severity="warning",
                            title=f"{limit.category.title()} weekly load exceeded",
                            description=f"{week_minutes} minutes scheduled; limit is {limit.max_minutes_per_week}.",
                            source_module="scheduling",
                            source_object_type="category_load_limit",
                            source_object_id=limit.id,
                        )
                    )

    pending_requests = list(session.exec(select(ScheduleRequest).where(ScheduleRequest.status == "pending")).all())
    stale_cutoff = utc_now() - timedelta(days=stale_days)
    for request in pending_requests:
        if request.estimated_minutes > 480:
            candidates.append(
                ScheduleConflictCreate(
                    date=request.latest_date,
                    conflict_type="unrealistic_duration",
                    severity="critical",
                    title=f"Unrealistic schedule request: {request.title}",
                    description=f"{request.estimated_minutes} minutes is too large for one scheduling request.",
                    source_module=request.source_module,
                    source_object_type=request.source_object_type or "schedule_request",
                    source_object_id=request.source_object_id,
                    related_schedule_request_id=request.id,
                )
            )
        if request.latest_date is not None and request.latest_date < today:
            candidates.append(
                ScheduleConflictCreate(
                    date=request.latest_date,
                    conflict_type="unscheduled_required_item",
                    severity="critical",
                    title=f"Required item was not scheduled: {request.title}",
                    description="The request is still pending after its latest allowed date.",
                    source_module=request.source_module,
                    source_object_type=request.source_object_type or "schedule_request",
                    source_object_id=request.source_object_id,
                    related_schedule_request_id=request.id,
                )
            )
        if request.recurrence_rule:
            continue
        if ensure_aware(request.created_at) < stale_cutoff:
            candidates.append(
                ScheduleConflictCreate(
                    date=request.latest_date,
                    conflict_type="stale_schedule_request",
                    severity="warning",
                    title=f"Stale schedule request: {request.title}",
                    description=f"This request has been pending for more than {stale_days} days.",
                    source_module=request.source_module,
                    source_object_type=request.source_object_type or "schedule_request",
                    source_object_id=request.source_object_id,
                    related_schedule_request_id=request.id,
                )
            )

    def grocery_list_has_items(grocery_list_id: int | None) -> bool:
        if grocery_list_id is None:
            return False
        return session.exec(select(GroceryListItem).where(GroceryListItem.grocery_list_id == grocery_list_id)).first() is not None

    for request in pending_requests:
        if request.source_module != "meals":
            continue
        source_type = request.source_object_type or ""
        if source_type in {"ShoppingTrip", "shopping_trip", "grocery_list"} or "grocery" in request.title.lower():
            grocery_list_id = request.source_object_id if source_type == "grocery_list" else None
            trip = session.get(ShoppingTrip, request.source_object_id) if source_type == "ShoppingTrip" and request.source_object_id else None
            if trip is not None:
                grocery_list_id = trip.grocery_list_id
            if grocery_list_id is None or not grocery_list_has_items(grocery_list_id):
                candidates.append(
                    ScheduleConflictCreate(
                        date=request.latest_date or request.earliest_date,
                        conflict_type="missing_dependency",
                        severity="warning",
                        title="Grocery shopping needs a grocery list",
                        description="A grocery shopping request exists, but it is not connected to a grocery list with items.",
                        source_module="meals",
                        source_object_type=source_type or "schedule_request",
                        source_object_id=request.source_object_id,
                        related_schedule_request_id=request.id,
                    )
                )
        if source_type in {"MealPrepSession", "meal_prep", "meal_plan"} or "meal prep" in request.title.lower():
            meal_plan_id = request.source_object_id if source_type == "meal_plan" else None
            meal_prep = session.get(MealPrepSession, request.source_object_id) if source_type == "MealPrepSession" and request.source_object_id else None
            if meal_prep is not None:
                meal_plan_id = meal_prep.meal_plan_id
            if meal_plan_id is None or session.get(MealPlan, meal_plan_id) is None:
                candidates.append(
                    ScheduleConflictCreate(
                        date=request.latest_date or request.earliest_date,
                        conflict_type="missing_dependency",
                        severity="warning",
                        title="Meal prep needs a meal plan",
                        description="A meal prep request exists, but it is not connected to a meal plan.",
                        source_module="meals",
                        source_object_type=source_type or "schedule_request",
                        source_object_id=request.source_object_id,
                        related_schedule_request_id=request.id,
                    )
                )

    for block in blocks:
        if block.google_sync_status == "error":
            candidates.append(
                ScheduleConflictCreate(
                    date=block.date,
                    conflict_type="calendar_sync_error",
                    severity="warning",
                    title=f"Calendar sync error: {block.title}",
                    description="This scheduled block has a Google Calendar sync error.",
                    source_module="calendar",
                    source_object_type="time_block",
                    source_object_id=block.id,
                    related_time_block_id=block.id,
                )
            )

    busy_statement = select(GoogleBusyEvent).where(
        GoogleBusyEvent.status.notin_(["cancelled", "filtered", "ignored", "archived"]),
        GoogleBusyEvent.transparency != "transparent",
    )
    if start_date is not None:
        busy_statement = busy_statement.where(GoogleBusyEvent.end_time >= datetime.combine(start_date, datetime.min.time()))
    if end_date is not None:
        busy_statement = busy_statement.where(GoogleBusyEvent.start_time <= datetime.combine(end_date, datetime.max.time()))
    busy_events = list(session.exec(busy_statement).all())
    for block in blocks:
        block_start = datetime.combine(block.date, block.start_time)
        block_end = datetime.combine(block.date, block.end_time)
        for busy_event in busy_events:
            busy_start = naive_datetime(busy_event.start_time)
            busy_end = naive_datetime(busy_event.end_time)
            if block_start < busy_end and block_end > busy_start:
                candidates.append(
                    ScheduleConflictCreate(
                        date=block.date,
                        conflict_type="overlap",
                        severity="critical" if block.rigidity in {"fixed", "anchored"} else "warning",
                        title=f"Google busy event overlaps: {block.title}",
                        description=f"{block.title} overlaps with {busy_event.summary or 'Google busy event'}.",
                        source_module="calendar",
                        source_object_type="google_busy_event",
                        source_object_id=busy_event.id,
                        related_time_block_id=block.id,
                    )
                )

    meal_plan_statement = select(MealPlan).where(MealPlan.status.in_(["draft", "active"]))
    if start_date is not None:
        meal_plan_statement = meal_plan_statement.where(MealPlan.week_start_date >= week_start_for(start_date))
    if end_date is not None:
        meal_plan_statement = meal_plan_statement.where(MealPlan.week_start_date <= end_date)
    meal_plans_in_range = list(session.exec(meal_plan_statement).all())

    if start_date is not None and end_date is not None and start_date >= today and not meal_plans_in_range:
        candidates.append(
            ScheduleConflictCreate(
                date=start_date,
                conflict_type="missing_dependency",
                severity="warning",
                title="Next week needs a meal plan",
                description="No active or draft meal plan exists for the selected week.",
                source_module="meals",
                source_object_type="meal_plan",
            )
        )

    for meal_plan in meal_plans_in_range:
        grocery_list = session.exec(select(GroceryList).where(GroceryList.meal_plan_id == meal_plan.id, GroceryList.status.in_(["draft", "active"]))).first()
        if grocery_list is None:
            candidates.append(
                ScheduleConflictCreate(
                    date=meal_plan.week_start_date,
                    conflict_type="missing_dependency",
                    severity="warning",
                    title="Meal plan needs a grocery list",
                    description=f"{meal_plan.name} does not have an active grocery list.",
                    source_module="meals",
                    source_object_type="meal_plan",
                    source_object_id=meal_plan.id,
                )
            )
            continue
        trips = list(session.exec(select(ShoppingTrip).where(ShoppingTrip.grocery_list_id == grocery_list.id, ShoppingTrip.status != "completed")).all())
        has_trip_request = any(trip.schedule_request_id is not None or trip.planner_time_block_id is not None for trip in trips)
        if not trips or not has_trip_request:
            candidates.append(
                ScheduleConflictCreate(
                    date=grocery_list.week_start_date,
                    conflict_type="missing_dependency",
                    severity="warning",
                    title="Grocery list needs scheduled shopping",
                    description=f"{grocery_list.name} exists, but no shopping trip has been requested or scheduled.",
                    source_module="meals",
                    source_object_type="grocery_list",
                    source_object_id=grocery_list.id,
                )
            )

    meal_prep_statement = select(MealPrepSession).where(MealPrepSession.status != "completed")
    if start_date is not None:
        meal_prep_statement = meal_prep_statement.where(MealPrepSession.planned_date >= start_date)
    if end_date is not None:
        meal_prep_statement = meal_prep_statement.where(MealPrepSession.planned_date <= end_date)
    for meal_prep in session.exec(meal_prep_statement).all():
        if meal_prep.schedule_request_id is None and meal_prep.planner_time_block_id is None:
            candidates.append(
                ScheduleConflictCreate(
                    date=meal_prep.planned_date,
                    conflict_type="missing_dependency",
                    severity="warning",
                    title="Meal prep needs a schedule request",
                    description="This meal prep session exists but has not been requested or scheduled.",
                    source_module="meals",
                    source_object_type="MealPrepSession",
                    source_object_id=meal_prep.id,
                )
            )

    meal_plans_exist = session.exec(select(MealPlan)).first() is not None
    grocery_lists_exist = session.exec(select(GroceryList)).first() is not None
    for block in blocks:
        title = block.title.lower()
        if block.category == "meals" and "grocery" in title and "shopping" in title and not grocery_lists_exist:
            candidates.append(
                ScheduleConflictCreate(
                    date=block.date,
                    conflict_type="missing_dependency",
                    severity="warning",
                    title="Grocery shopping needs a grocery list",
                    description="A grocery shopping block is scheduled, but no grocery list exists.",
                    source_module="meals",
                    source_object_type="time_block",
                    source_object_id=block.id,
                    related_time_block_id=block.id,
                )
            )
        if block.category == "meals" and "meal prep" in title and not meal_plans_exist:
            candidates.append(
                ScheduleConflictCreate(
                    date=block.date,
                    conflict_type="missing_dependency",
                    severity="warning",
                    title="Meal prep needs a meal plan",
                    description="A meal prep block is scheduled, but no meal plan exists.",
                    source_module="meals",
                    source_object_type="time_block",
                    source_object_id=block.id,
                    related_time_block_id=block.id,
                )
            )
        if block.category in {"finance", "finances"} and "review" in title:
            recent_import = session.exec(
                select(FinanceImportRun).where(
                    FinanceImportRun.status.in_(["imported", "imported_with_review"]),
                    FinanceImportRun.finished_at != None,  # noqa: E711
                    FinanceImportRun.finished_at >= utc_now() - timedelta(days=7),
                )
            ).first()
            if recent_import is None:
                candidates.append(
                    ScheduleConflictCreate(
                        date=block.date,
                        conflict_type="missing_dependency",
                        severity="info",
                        title="Finance review has no recent import",
                        description="No successful finance import was found in the last 7 days.",
                        source_module="finance",
                        source_object_type="time_block",
                        source_object_id=block.id,
                        related_time_block_id=block.id,
                    )
                )

    recent_import_cutoff = utc_now() - timedelta(days=7)
    tracked_accounts = list(
        session.exec(
            select(FinancialAccount).where(
                FinancialAccount.active == True,  # noqa: E712
                FinancialAccount.source == "file_import",
                FinancialAccount.name.in_(["TD Chequing", "TD Infinite Visa", "TD USD Visa", "American Express"]),
            )
        ).all()
    )
    for account in tracked_accounts:
        recent_account_imports = list(session.exec(
            select(FinanceImportRun).where(
                FinanceImportRun.status.in_(["imported", "imported_with_review"]),
                FinanceImportRun.finished_at != None,  # noqa: E711
                FinanceImportRun.finished_at >= recent_import_cutoff,
            )
        ).all())
        if not any(run.final_account_id == account.id or run.detected_account_id == account.id for run in recent_account_imports):
            candidates.append(
                ScheduleConflictCreate(
                    date=today,
                    conflict_type="missing_required_block",
                    severity="warning",
                    title=f"No recent finance import: {account.name}",
                    description="Download the latest file for this account into the Finance Inbox.",
                    source_module="finance",
                    source_object_type="financial_account",
                    source_object_id=account.id,
                )
            )

    unresolved_failed_imports = list(session.exec(select(FinanceImportRun).where(FinanceImportRun.status == "failed")).all())
    for run in unresolved_failed_imports:
        candidates.append(
            ScheduleConflictCreate(
                date=today,
                conflict_type="missing_dependency",
                severity="warning",
                title=f"Finance import failed: {run.original_filename}",
                description=run.error_message or "A finance import failed and needs review.",
                source_module="finance",
                source_object_type="finance_import_run",
                source_object_id=run.id,
            )
        )

    unmapped_imports = list(session.exec(select(FinanceImportRun).where(FinanceImportRun.status == "needs_mapping")).all())
    for run in unmapped_imports:
        candidates.append(
            ScheduleConflictCreate(
                date=today,
                conflict_type="missing_dependency",
                severity="warning",
                title=f"Finance import needs account mapping: {run.original_filename}",
                description="Map this import run to an account before approving transactions.",
                source_module="finance",
                source_object_type="finance_import_run",
                source_object_id=run.id,
            )
        )

    old_review_cutoff = utc_now() - timedelta(days=7)
    old_raw_rows = [
        row
        for row in session.exec(select(ImportedTransactionRaw).where(ImportedTransactionRaw.status == "needs_review")).all()
        if ensure_aware(row.created_at) < old_review_cutoff
    ]
    old_statement_rows = [
        row
        for row in session.exec(select(StatementTransactionRaw).where(StatementTransactionRaw.status == "needs_review")).all()
        if ensure_aware(row.created_at) < old_review_cutoff
    ]
    if old_raw_rows or old_statement_rows:
        candidates.append(
            ScheduleConflictCreate(
                date=today,
                conflict_type="stale_schedule_request",
                severity="warning",
                title="Finance review rows are getting stale",
                description=f"{len(old_raw_rows) + len(old_statement_rows)} imported finance rows have needed review for more than 7 days.",
                source_module="finance",
                source_object_type="imported_transaction_raw",
            )
        )

    upcoming_amex_statement = session.exec(
        select(FinancialStatement)
        .where(
            FinancialStatement.institution == "American Express",
            FinancialStatement.payment_due_date != None,  # noqa: E711
            FinancialStatement.payment_due_date <= today + timedelta(days=3),
            FinancialStatement.payment_due_date >= today,
        )
        .order_by(FinancialStatement.payment_due_date)
    ).first()
    if upcoming_amex_statement is not None:
        pay_amex_bill = session.exec(select(Bill).where(Bill.name == "Pay Amex", Bill.active == True)).first()  # noqa: E712
        has_payment_request = False
        if pay_amex_bill is not None:
            has_payment_request = (
                session.exec(
                    select(ScheduleRequest).where(
                        ScheduleRequest.source_module == "finance",
                        ScheduleRequest.source_object_type == "bill",
                        ScheduleRequest.source_object_id == pay_amex_bill.id,
                        ScheduleRequest.status.in_(["pending", "scheduled"]),
                    )
                ).first()
                is not None
            )
        if not has_payment_request:
            candidates.append(
                ScheduleConflictCreate(
                    date=upcoming_amex_statement.payment_due_date,
                    conflict_type="missing_required_block",
                    severity="critical",
                    title="Amex payment reminder is missing",
                    description="The Amex due date is within 3 days and no payment reminder request exists.",
                    source_module="finance",
                    source_object_type="financial_statement",
                    source_object_id=upcoming_amex_statement.id,
                )
            )

    if start_date is not None and end_date is not None and start_date >= today:
        has_finance_review = any(
            block.category in {"finance", "finances"} and "finance" in block.title.lower() and "review" in block.title.lower()
            for block in blocks
        ) or (
            session.exec(
                select(ScheduleRequest).where(
                    ScheduleRequest.source_module == "finance",
                    ScheduleRequest.source_object_type == "finance_review",
                    ScheduleRequest.status.in_(["pending", "scheduled"]),
                )
            ).first()
            is not None
        )
        if not has_finance_review:
            candidates.append(
                ScheduleConflictCreate(
                    date=start_date,
                    conflict_type="missing_required_block",
                    severity="warning",
                    title="Weekly finance review is missing",
                    description="Create a Weekly Finance Review schedule request for this week.",
                    source_module="finance",
                    source_object_type="finance_review",
                )
            )

    fitness_settings = session.exec(select(FitnessSettings)).first()
    max_hard_workouts = fitness_settings.max_hard_workouts_per_week if fitness_settings else 3
    if start_date is not None and end_date is not None:
        running_workouts = list(
            session.exec(
                select(RunningWorkout).where(
                    RunningWorkout.planned_date >= start_date,
                    RunningWorkout.planned_date <= end_date,
                    RunningWorkout.status.in_(["planned", "scheduled", "completed"]),
                )
            ).all()
        )
        lifting_workouts = list(
            session.exec(
                select(LiftingWorkout).where(
                    LiftingWorkout.planned_date >= start_date,
                    LiftingWorkout.planned_date <= end_date,
                    LiftingWorkout.status.in_(["planned", "scheduled", "completed"]),
                )
            ).all()
        )
        hard_runs = [run for run in running_workouts if run.planned_intensity == "hard" or run.workout_type in {"tempo", "intervals", "race"}]
        hard_lifts = [lift for lift in lifting_workouts if lift.focus in {"lower", "legs"}]
        if len(hard_runs) + len(hard_lifts) > max_hard_workouts:
            candidates.append(
                ScheduleConflictCreate(
                    date=start_date,
                    conflict_type="category_limit_exceeded",
                    severity="warning",
                    title="Fitness hard workout load is high",
                    description=f"{len(hard_runs) + len(hard_lifts)} hard fitness sessions are planned; limit is {max_hard_workouts}.",
                    source_module="fitness",
                    source_object_type="fitness_settings",
                    source_object_id=fitness_settings.id if fitness_settings else None,
                )
            )

        hard_run_dates = {run.planned_date for run in hard_runs}
        for lift in hard_lifts:
            if lift.planned_date in hard_run_dates:
                candidates.append(
                    ScheduleConflictCreate(
                        date=lift.planned_date,
                        conflict_type="category_limit_exceeded",
                        severity="warning",
                        title="Hard run and lower-body lift on same day",
                        description="A hard run and lower-body lift are both planned for this day.",
                        source_module="fitness",
                        source_object_type="lifting_workout",
                        source_object_id=lift.id,
                    )
                )

        long_runs = [run for run in running_workouts if run.workout_type == "long_run" or (run.planned_distance or 0) >= 7]
        lower_lift_dates = {lift.planned_date for lift in hard_lifts}
        for run in long_runs:
            if any(abs((run.planned_date - lift_date).days) <= 1 for lift_date in lower_lift_dates):
                candidates.append(
                    ScheduleConflictCreate(
                        date=run.planned_date,
                        conflict_type="missing_dependency",
                        severity="warning",
                        title="Long run is close to lower-body lifting",
                        description="A long run is within one day of a lower-body lifting workout.",
                        source_module="fitness",
                        source_object_type="running_workout",
                        source_object_id=run.id,
                    )
                )

        mileage_target = fitness_settings.weekly_running_target if fitness_settings else 20
        planned_mileage = sum(run.planned_distance or 0 for run in running_workouts if run.planned_distance_unit == "mi")
        if mileage_target and planned_mileage < mileage_target * 0.5 and start_date <= today <= end_date:
            candidates.append(
                ScheduleConflictCreate(
                    date=end_date,
                    conflict_type="unscheduled_required_item",
                    severity="info",
                    title="Running mileage target needs more planned miles",
                    description=f"{planned_mileage:g} miles are planned against a {mileage_target:g} mile target.",
                    source_module="fitness",
                    source_object_type="running_workout",
                )
            )

        if fitness_settings and fitness_settings.garmin_use_recovery_metrics_in_scheduling_conflicts:
            for run in hard_runs + long_runs:
                recovery = session.exec(select(GarminRecoveryMetric).where(GarminRecoveryMetric.date == run.planned_date)).first()
                sleep = session.exec(select(GarminSleepMetric).where(GarminSleepMetric.sleep_date == run.planned_date)).first()
                battery = session.exec(select(GarminBodyBatteryMetric).where(GarminBodyBatteryMetric.date == run.planned_date)).first()
                stress = session.exec(select(GarminStressMetric).where(GarminStressMetric.date == run.planned_date)).first()
                reasons: list[str] = []
                if recovery and recovery.training_readiness is not None and recovery.training_readiness < fitness_settings.garmin_low_readiness_threshold:
                    reasons.append(f"training readiness is {recovery.training_readiness}")
                if sleep and sleep.duration_seconds is not None and sleep.duration_seconds < fitness_settings.garmin_low_sleep_threshold_hours * 3600:
                    reasons.append("sleep duration is below the configured threshold")
                if battery and battery.body_battery_morning is not None and battery.body_battery_morning < fitness_settings.garmin_low_body_battery_threshold:
                    reasons.append(f"morning Body Battery is {battery.body_battery_morning}")
                if stress and stress.average_stress is not None and stress.average_stress >= 60:
                    reasons.append("average stress is elevated")
                if reasons:
                    candidates.append(
                        ScheduleConflictCreate(
                            date=run.planned_date,
                            conflict_type="category_limit_exceeded",
                            severity="warning",
                            title="Recovery metrics suggest reviewing intense training",
                            description="Recovery metrics suggest this may be a harder day for intense training: " + "; ".join(reasons) + ".",
                            source_module="fitness",
                            source_object_type="running_workout",
                            source_object_id=run.id,
                        )
                    )
                steps = session.exec(select(GarminDailyStepMetric).where(GarminDailyStepMetric.date == run.planned_date)).first()
                if steps and steps.steps >= fitness_settings.garmin_high_steps_hard_workout_warning_threshold:
                    candidates.append(
                        ScheduleConflictCreate(
                            date=run.planned_date,
                            conflict_type="overbooked_day",
                            severity="info",
                            title="High step day with intense workout",
                            description="Garmin steps are already high for a day with an intense planned workout.",
                            source_module="fitness",
                            source_object_type="running_workout",
                            source_object_id=run.id,
                        )
                    )
            low_step_days = [
                item
                for item in session.exec(select(GarminDailyStepMetric).where(GarminDailyStepMetric.date >= start_date, GarminDailyStepMetric.date <= end_date)).all()
                if item.steps < fitness_settings.garmin_low_steps_warning_threshold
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
            vo2_values = list(session.exec(select(GarminVO2MaxMetric).order_by(GarminVO2MaxMetric.date.desc()).limit(4)).all())
            if len(vo2_values) >= 3 and vo2_values[0].vo2_max < vo2_values[-1].vo2_max and len(hard_runs) + len(hard_lifts) >= max_hard_workouts:
                candidates.append(
                    ScheduleConflictCreate(
                        date=end_date,
                        conflict_type="other",
                        severity="info",
                        title="VO2 max trend and training load need review",
                        description="VO2 max has trended down while planned hard training load is high. This is planning context only.",
                        source_module="fitness",
                        source_object_type="garmin_vo2max",
                    )
                )

    skipped_fitness_count = len(list(session.exec(select(RunningWorkout).where(RunningWorkout.status == "skipped")).all())) + len(
        list(session.exec(select(LiftingWorkout).where(LiftingWorkout.status == "skipped")).all())
    )
    if skipped_fitness_count >= 3:
        candidates.append(
            ScheduleConflictCreate(
                date=today,
                conflict_type="stale_schedule_request",
                severity="warning",
                title="Skipped fitness workouts are piling up",
                description=f"{skipped_fitness_count} fitness workouts are currently skipped.",
                source_module="fitness",
            )
        )

    housework_settings = session.exec(select(HouseworkSettings)).first()
    max_housework_minutes = housework_settings.max_housework_minutes_per_day if housework_settings else 30
    for target_date, day_blocks in blocks_by_date.items():
        housework_minutes = sum(block.estimated_minutes for block in day_blocks if block.category == "housework")
        if housework_minutes > max_housework_minutes:
            candidates.append(
                ScheduleConflictCreate(
                    date=target_date,
                    conflict_type="category_limit_exceeded",
                    severity="warning",
                    title=f"Housework daily load exceeded on {target_date.isoformat()}",
                    description=f"{housework_minutes} housework minutes scheduled; setting is {max_housework_minutes}.",
                    source_module="housework",
                )
            )
        large_housework_blocks = [block for block in day_blocks if block.category == "housework" and block.estimated_minutes > 45]
        if len(large_housework_blocks) > 1:
            candidates.append(
                ScheduleConflictCreate(
                    date=target_date,
                    conflict_type="overbooked_day",
                    severity="warning",
                    title="Too many large housework jobs",
                    description="More than one large housework block is scheduled on this day.",
                    source_module="housework",
                )
            )

    due_window = today + timedelta(days=3)
    high_priority_due = list(
        session.exec(
            select(CleaningJob).where(
                CleaningJob.priority == "high",
                CleaningJob.status.in_(["approved", "skipped"]),
                CleaningJob.due_date != None,  # noqa: E711
                CleaningJob.due_date <= due_window,
                CleaningJob.schedule_request_id == None,  # noqa: E711
                CleaningJob.planner_time_block_id == None,  # noqa: E711
            )
        ).all()
    )
    for job in high_priority_due:
        candidates.append(
            ScheduleConflictCreate(
                date=job.due_date,
                conflict_type="unscheduled_required_item",
                severity="warning",
                title=f"High-priority housework is unscheduled: {job.title}",
                description="This high-priority cleaning job is due soon but has no schedule request or planner block.",
                source_module="housework",
                source_object_type="cleaning_job",
                source_object_id=job.id,
            )
        )

    overdue_recurring = list(
        session.exec(
            select(CleaningJob).where(
                CleaningJob.recurrence_rule != None,  # noqa: E711
                CleaningJob.status.in_(["approved", "skipped"]),
                CleaningJob.due_date != None,  # noqa: E711
                CleaningJob.due_date < today,
            )
        ).all()
    )
    for job in overdue_recurring:
        candidates.append(
            ScheduleConflictCreate(
                date=job.due_date,
                conflict_type="unscheduled_required_item",
                severity="warning",
                title=f"Recurring housework is overdue: {job.title}",
                description="This recurring cleaning job is overdue.",
                source_module="housework",
                source_object_type="cleaning_job",
                source_object_id=job.id,
            )
        )

    skipped_chunks = list(session.exec(select(CleaningJobChunk).where(CleaningJobChunk.status == "skipped")).all())
    if len(skipped_chunks) >= 3:
        candidates.append(
            ScheduleConflictCreate(
                date=today,
                conflict_type="overbooked_day",
                severity="warning",
                title="Skipped housework is piling up",
                description=f"{len(skipped_chunks)} skipped housework chunks need a lighter reschedule.",
                source_module="housework",
                source_object_type="cleaning_job_chunk",
            )
        )

    stale_assessment_cutoff = utc_now() - timedelta(days=7)
    stale_assessments = [
        assessment
        for assessment in session.exec(select(HomePhotoAssessment).where(HomePhotoAssessment.status == "needs_review")).all()
        if ensure_aware(assessment.created_at) < stale_assessment_cutoff
    ]
    for assessment in stale_assessments:
        candidates.append(
            ScheduleConflictCreate(
                date=today,
                conflict_type="stale_schedule_request",
                severity="warning",
                title="Photo suggestion has been waiting for review",
                description="A housework photo assessment has needed review for more than 7 days.",
                source_module="housework",
                source_object_type="home_photo_assessment",
                source_object_id=assessment.id,
            )
        )

    active_keys = {conflict_key(candidate) for candidate in candidates}
    kept: list[ScheduleConflict] = []
    for candidate in candidates:
        kept.append(create_or_keep_conflict(session, candidate))

    statement = select(ScheduleConflict).where(ScheduleConflict.status == "open", ScheduleConflict.conflict_type.in_(SUPPORTED_AUTO_RESOLVE_TYPES))
    if start_date is not None:
        statement = statement.where((ScheduleConflict.date == None) | (ScheduleConflict.date >= start_date))  # noqa: E711
    if end_date is not None:
        statement = statement.where((ScheduleConflict.date == None) | (ScheduleConflict.date <= end_date))  # noqa: E711
    for conflict in session.exec(statement).all():
        if conflict_key(conflict) not in active_keys:
            resolve_conflict(session, conflict)

    record_system_log(
        session,
        level="info",
        module="scheduling",
        message="Conflict detection completed",
        details={"conflicts_found": len(kept), "start_date": start_date, "end_date": end_date},
    )
    return kept
