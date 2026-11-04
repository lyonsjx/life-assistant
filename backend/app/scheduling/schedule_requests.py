from __future__ import annotations

from datetime import date, time

from sqlmodel import Session, select

from ..calendar_integrations.event_mapping import should_sync_time_block_by_default
from ..core.audit_log import record_audit_log
from ..models import (
    ActionItem,
    DailyPlan,
    ScheduleRequest,
    ScheduleRequestCreate,
    ScheduleRequestUpdate,
    TimeBlock,
    WeeklyPlan,
    utc_now,
)
from .time_utils import minutes_from_time, overlaps, week_start_for


def get_or_create_weekly_plan(session: Session, target_date: date, *, commit: bool = True) -> WeeklyPlan:
    week_start = week_start_for(target_date)
    plan = session.exec(select(WeeklyPlan).where(WeeklyPlan.week_start == week_start)).first()
    if plan is None:
        plan = WeeklyPlan(week_start=week_start)
        session.add(plan)
        if commit:
            session.commit()
            session.refresh(plan)
        else:
            session.flush()
    return plan


def get_or_create_daily_plan(
    session: Session,
    weekly_plan: WeeklyPlan,
    target_date: date,
    *,
    commit: bool = True,
) -> DailyPlan:
    plan = session.exec(select(DailyPlan).where(DailyPlan.date == target_date)).first()
    if plan is None:
        plan = DailyPlan(
            weekly_plan_id=weekly_plan.id,
            date=target_date,
            day_of_week=target_date.weekday(),
            status="draft",
        )
        session.add(plan)
        if commit:
            session.commit()
            session.refresh(plan)
        else:
            session.flush()
    return plan


def create_schedule_request(session: Session, request: ScheduleRequestCreate, *, actor: str = "user") -> ScheduleRequest:
    db_request = ScheduleRequest.model_validate(request)
    session.add(db_request)
    session.commit()
    session.refresh(db_request)
    record_audit_log(
        session,
        actor=actor,
        module=db_request.source_module,
        action="create_schedule_request",
        object_type="schedule_request",
        object_id=db_request.id,
        after=db_request.model_dump(),
    )
    return db_request


def update_schedule_request(session: Session, request: ScheduleRequest, update: ScheduleRequestUpdate) -> ScheduleRequest:
    before = request.model_dump()
    for key, value in update.model_dump(exclude_unset=True).items():
        setattr(request, key, value)
    request.updated_at = utc_now()
    session.add(request)
    session.commit()
    session.refresh(request)
    record_audit_log(
        session,
        actor="user",
        module=request.source_module,
        action="update_schedule_request",
        object_type="schedule_request",
        object_id=request.id,
        before=before,
        after=request.model_dump(),
    )
    return request


def reject_schedule_request(session: Session, request: ScheduleRequest) -> ScheduleRequest:
    return update_schedule_request(session, request, ScheduleRequestUpdate(status="rejected"))


def cancel_schedule_request(session: Session, request: ScheduleRequest) -> ScheduleRequest:
    return update_schedule_request(session, request, ScheduleRequestUpdate(status="cancelled"))


def expire_old_requests(session: Session, today: date | None = None) -> list[ScheduleRequest]:
    today = today or date.today()
    expired = list(
        session.exec(
            select(ScheduleRequest).where(
                ScheduleRequest.status == "pending",
                ScheduleRequest.latest_date != None,  # noqa: E711
                ScheduleRequest.latest_date < today,
            )
        ).all()
    )
    for request in expired:
        request.status = "expired"
        request.updated_at = utc_now()
        session.add(request)
    session.commit()
    return expired


def day_blocks(session: Session, target_date: date) -> list[TimeBlock]:
    return list(
        session.exec(
            select(TimeBlock)
            .where(TimeBlock.date == target_date, TimeBlock.status.notin_(["cancelled", "skipped", "completed", "archived"]))
            .order_by(TimeBlock.start_time, TimeBlock.end_time)
        ).all()
    )


def block_has_overlap(session: Session, target_date: date, start_time: time, end_time: time) -> TimeBlock | None:
    for block in day_blocks(session, target_date):
        if overlaps(start_time, end_time, block.start_time, block.end_time):
            return block
    return None


def create_time_block_from_request_fields(
    session: Session,
    request: ScheduleRequest,
    *,
    target_date: date,
    start_time: time,
    end_time: time,
    source_schedule_request_id: int | None = None,
    audit_action: str | None = None,
    actor: str = "system",
    commit: bool = True,
    create_reminders: bool = True,
) -> TimeBlock:
    if minutes_from_time(end_time) <= minutes_from_time(start_time):
        raise ValueError("Time block end_time must be after start_time")
    overlapping = block_has_overlap(session, target_date, start_time, end_time)
    if overlapping is not None:
        raise ValueError(
            f"Requested time overlaps with {overlapping.title} "
            f"({overlapping.start_time.strftime('%H:%M')}-{overlapping.end_time.strftime('%H:%M')})"
        )

    weekly_plan = get_or_create_weekly_plan(session, target_date, commit=commit)
    daily_plan = get_or_create_daily_plan(session, weekly_plan, target_date, commit=commit)
    sync_to_google = should_sync_time_block_by_default(
        request.title,
        request.requested_category,
        request.source_object_type or request.source_module,
        request.estimated_minutes,
    )
    block = TimeBlock(
        weekly_plan_id=weekly_plan.id,
        daily_plan_id=daily_plan.id,
        source_schedule_request_id=source_schedule_request_id,
        source_type=request.source_object_type or ("schedule_request" if source_schedule_request_id is not None else request.source_module),
        source_id=request.source_object_id or source_schedule_request_id,
        title=request.title,
        category=request.requested_category,
        day_of_week=target_date.weekday(),
        date=target_date,
        start_time=start_time,
        end_time=end_time,
        estimated_minutes=request.estimated_minutes,
        priority=request.priority,
        rigidity=request.rigidity,
        recurrence=request.recurrence_rule or "none",
        status="scheduled",
        sync_to_google_calendar=sync_to_google,
        google_sync_status="not_synced" if sync_to_google else "disabled",
    )
    session.add(block)
    if commit:
        session.commit()
        session.refresh(block)
    else:
        session.flush()

    if create_reminders:
        try:
            from ..reminders.service import create_time_block_reminders

            create_time_block_reminders(session, block)
        except Exception:
            pass

    if audit_action:
        record_audit_log(
            session,
            actor=actor,
            module=request.source_module,
            action=audit_action,
            object_type="time_block",
            object_id=block.id,
            after={"request": request.model_dump(), "time_block": block.model_dump()},
        )
    return block


def active_time_block_for_request(session: Session, request_id: int) -> TimeBlock | None:
    """Return the one live block already generated for a one-off request."""
    return session.exec(
        select(TimeBlock)
        .where(
            TimeBlock.source_schedule_request_id == request_id,
            TimeBlock.status.notin_(["cancelled", "skipped", "archived"]),
        )
        .order_by(TimeBlock.created_at.desc())
    ).first()


def create_one_off_time_block_from_request(
    session: Session,
    request: ScheduleRequest,
    *,
    target_date: date,
    start_time: time,
    end_time: time,
) -> TimeBlock:
    return create_time_block_from_request_fields(
        session,
        request,
        target_date=target_date,
        start_time=start_time,
        end_time=end_time,
        audit_action="place_time_block_from_slot",
        actor="user",
    )


def convert_request_to_time_block(
    session: Session,
    request: ScheduleRequest,
    *,
    target_date: date,
    start_time: time,
    end_time: time,
) -> TimeBlock:
    if request.id is None:
        raise ValueError("ScheduleRequest must be saved before scheduling")

    # Planner views can request a schedule refresh concurrently. Locking the
    # request and committing its block in the same transaction makes a
    # one-off request idempotent instead of creating one block per refresh.
    request = session.exec(
        select(ScheduleRequest)
        .where(ScheduleRequest.id == request.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()

    if not request.recurrence_rule:
        existing = None
        if request.generated_time_block_id is not None:
            generated = session.get(TimeBlock, request.generated_time_block_id)
            if generated is not None and generated.status not in {"cancelled", "skipped", "archived"}:
                existing = generated
        existing = existing or active_time_block_for_request(session, request.id)
        if existing is not None:
            if request.status != "scheduled" or request.generated_time_block_id != existing.id:
                request.status = "scheduled"
                request.generated_time_block_id = existing.id
                request.updated_at = utc_now()
                session.add(request)
                session.commit()
                session.refresh(request)
            return existing

    before = request.model_dump()
    try:
        block = create_time_block_from_request_fields(
            session,
            request,
            target_date=target_date,
            start_time=start_time,
            end_time=end_time,
            source_schedule_request_id=request.id,
            commit=False,
            create_reminders=False,
        )

        if request.recurrence_rule:
            request.generated_time_block_id = request.generated_time_block_id or block.id
        else:
            request.status = "scheduled"
            request.generated_time_block_id = block.id
        request.updated_at = utc_now()
        session.add(request)
        session.commit()
    except Exception:
        session.rollback()
        raise

    session.refresh(request)
    session.refresh(block)
    try:
        from ..reminders.service import create_time_block_reminders

        create_time_block_reminders(session, block)
    except Exception:
        pass
    if request.source_module == "meals":
        try:
            from ..meals.scheduling_hooks import link_generated_time_block

            link_generated_time_block(session, request)
        except Exception:
            pass
    if request.source_module == "housework":
        try:
            from ..housework.scheduling_hooks import link_generated_time_block

            link_generated_time_block(session, request)
        except Exception:
            pass
    if request.source_module == "fitness":
        try:
            from ..fitness.scheduling_hooks import link_generated_time_block

            link_generated_time_block(session, request)
        except Exception:
            pass
    record_audit_log(
        session,
        actor="system",
        module=request.source_module,
        action="convert_schedule_request_to_time_block",
        object_type="schedule_request",
        object_id=request.id,
        before=before,
        after={"request": request.model_dump(), "time_block": block.model_dump()},
    )
    return block


def create_schedule_request_from_action(session: Session, action: ActionItem) -> ScheduleRequest:
    return create_schedule_request(
        session,
        ScheduleRequestCreate(
            title=action.title,
            description=action.description,
            source_module=action.source_module,
            source_object_type=action.source_object_type or "action_item",
            source_object_id=action.source_object_id or action.id,
            requested_category=action.source_module,
            estimated_minutes=action.estimated_minutes or 30,
            priority=action.priority,
            rigidity="flexible",
            latest_date=action.due_date,
            preferred_time_of_day=action.preferred_time_of_day,
            recurrence_rule=action.recurrence_rule,
        ),
        actor="system",
    )


def create_finance_review_request(session: Session, *, source_object_id: int | None = None, latest_date: date | None = None) -> ScheduleRequest:
    return create_schedule_request(
        session,
        ScheduleRequestCreate(
            title="Finance review",
            description="Review recent imports, bills, budgets, and uncategorized transactions.",
            source_module="finance",
            source_object_type="finance_review",
            source_object_id=source_object_id,
            requested_category="finance",
            estimated_minutes=30,
            priority="high",
            rigidity="anchored",
            latest_date=latest_date,
            preferred_time_of_day="evening",
        ),
        actor="system",
    )


def create_grocery_shopping_request(session: Session, *, source_object_id: int | None = None, earliest_date: date | None = None) -> ScheduleRequest:
    return create_schedule_request(
        session,
        ScheduleRequestCreate(
            title="Grocery shopping",
            description="Shop from the current grocery list.",
            source_module="meals",
            source_object_type="grocery_list",
            source_object_id=source_object_id,
            requested_category="meals",
            estimated_minutes=60,
            priority="high",
            rigidity="anchored",
            earliest_date=earliest_date,
            preferred_days="6",
            preferred_time_of_day="afternoon",
        ),
        actor="system",
    )


def create_meal_prep_request(session: Session, *, source_object_id: int | None = None, earliest_date: date | None = None) -> ScheduleRequest:
    return create_schedule_request(
        session,
        ScheduleRequestCreate(
            title="Meal prep",
            description="Prep meals for the week.",
            source_module="meals",
            source_object_type="meal_plan",
            source_object_id=source_object_id,
            requested_category="meals",
            estimated_minutes=90,
            priority="medium",
            rigidity="anchored",
            earliest_date=earliest_date,
            preferred_days="6",
            preferred_time_of_day="afternoon",
        ),
        actor="system",
    )


def create_housework_chunk_request(
    session: Session,
    *,
    title: str,
    source_object_id: int | None = None,
    estimated_minutes: int = 15,
    latest_date: date | None = None,
) -> ScheduleRequest:
    return create_schedule_request(
        session,
        ScheduleRequestCreate(
            title=title,
            source_module="housework",
            source_object_type="cleaning_job_chunk",
            source_object_id=source_object_id,
            requested_category="housework",
            estimated_minutes=estimated_minutes,
            priority="medium",
            rigidity="flexible",
            latest_date=latest_date,
            preferred_time_of_day="evening",
        ),
        actor="system",
    )


def create_workout_request(session: Session, *, title: str, source_object_id: int | None = None, latest_date: date | None = None) -> ScheduleRequest:
    return create_schedule_request(
        session,
        ScheduleRequestCreate(
            title=title,
            source_module="planner",
            source_object_type="workout",
            source_object_id=source_object_id,
            requested_category="fitness",
            estimated_minutes=60,
            priority="high",
            rigidity="anchored",
            latest_date=latest_date,
            preferred_time_of_day="evening",
        ),
        actor="system",
    )


def create_study_block_request(session: Session, *, title: str, source_object_id: int | None = None, latest_date: date | None = None) -> ScheduleRequest:
    return create_schedule_request(
        session,
        ScheduleRequestCreate(
            title=title,
            source_module="planner",
            source_object_type="study_block",
            source_object_id=source_object_id,
            requested_category="coding",
            estimated_minutes=90,
            priority="high",
            rigidity="flexible",
            latest_date=latest_date,
            preferred_time_of_day="afternoon",
        ),
        actor="system",
    )
