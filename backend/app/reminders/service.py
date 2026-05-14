from __future__ import annotations

import calendar
from datetime import date, datetime, time, timedelta, timezone

from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..core.system_log import record_system_log
from ..models import (
    Bill,
    NotificationEvent,
    Reminder,
    ReminderCreate,
    ReminderSettings,
    ReminderSettingsUpdate,
    ReminderUpdate,
    ReviewItem,
    TimeBlock,
    utc_now,
)
from .hygiene import should_show_on_today
from .rules import matching_rules


ACTIVE_REMINDER_STATUSES = {"pending", "triggered", "snoozed"}


def ensure_aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def get_reminder_settings(session: Session) -> ReminderSettings:
    settings = session.exec(select(ReminderSettings).order_by(ReminderSettings.id)).first()
    if settings is None:
        settings = ReminderSettings()
        session.add(settings)
        session.commit()
        session.refresh(settings)
    return settings


def update_reminder_settings(session: Session, update: ReminderSettingsUpdate) -> ReminderSettings:
    settings = get_reminder_settings(session)
    before = settings.model_dump()
    for key, value in update.model_dump(exclude_unset=True).items():
        setattr(settings, key, value)
    settings.updated_at = utc_now()
    session.add(settings)
    session.commit()
    session.refresh(settings)
    record_audit_log(
        session,
        actor="user",
        module="reminders",
        action="update_reminder_settings",
        object_type="reminder_settings",
        object_id=settings.id,
        before=before,
        after=settings.model_dump(),
    )
    return settings


def create_notification_event(
    session: Session,
    reminder: Reminder,
    *,
    event_type: str,
    status: str = "delivered",
    message: str | None = None,
    error_message: str | None = None,
) -> NotificationEvent:
    event = NotificationEvent(
        reminder_id=reminder.id,
        event_type=event_type,
        channel="in_app",
        status=status,
        message=message or reminder.title,
        error_message=error_message,
        delivered_at=utc_now() if status == "delivered" else None,
    )
    session.add(event)
    session.commit()
    session.refresh(event)
    return event


def create_reminder(session: Session, reminder: ReminderCreate, *, actor: str = "user") -> Reminder:
    db_reminder = Reminder.model_validate(reminder)
    session.add(db_reminder)
    session.commit()
    session.refresh(db_reminder)
    create_notification_event(session, db_reminder, event_type="created", message=f"Reminder created: {db_reminder.title}")
    record_audit_log(
        session,
        actor=actor,
        module=db_reminder.source_module,
        action="create_reminder",
        object_type="reminder",
        object_id=db_reminder.id,
        after=db_reminder.model_dump(),
    )
    return db_reminder


def update_reminder(session: Session, reminder: Reminder, update: ReminderUpdate, *, actor: str = "user") -> Reminder:
    before = reminder.model_dump()
    for key, value in update.model_dump(exclude_unset=True).items():
        setattr(reminder, key, value)
    reminder.updated_at = utc_now()
    if reminder.status == "completed" and reminder.completed_at is None:
        reminder.completed_at = utc_now()
    session.add(reminder)
    session.commit()
    session.refresh(reminder)
    record_audit_log(
        session,
        actor=actor,
        module=reminder.source_module,
        action="update_reminder",
        object_type="reminder",
        object_id=reminder.id,
        before=before,
        after=reminder.model_dump(),
    )
    return reminder


def create_or_update_reminder_for_object(
    session: Session,
    *,
    title: str,
    source_module: str,
    source_object_type: str,
    source_object_id: int,
    reminder_type: str = "time_based",
    trigger_at: datetime | None = None,
    due_at: datetime | None = None,
    description: str | None = None,
    recurrence_rule: str | None = None,
    priority: str = "medium",
    action_url: str | None = None,
    category: str | None = None,
) -> Reminder:
    existing = session.exec(
        select(Reminder).where(
            Reminder.source_module == source_module,
            Reminder.source_object_type == source_object_type,
            Reminder.source_object_id == source_object_id,
            Reminder.title == title,
            Reminder.status.in_(list(ACTIVE_REMINDER_STATUSES)),
        )
    ).first()
    payload = ReminderCreate(
        title=title,
        description=description,
        source_module=source_module,
        source_object_type=source_object_type,
        source_object_id=source_object_id,
        reminder_type=reminder_type,
        trigger_at=trigger_at,
        due_at=due_at,
        recurrence_rule=recurrence_rule,
        priority=priority,
        action_url=action_url,
        category=category,
    )
    if existing is None:
        return create_reminder(session, payload, actor="system")

    return update_reminder(
        session,
        existing,
        ReminderUpdate(
            description=description,
            reminder_type=reminder_type,
            trigger_at=trigger_at,
            due_at=due_at,
            recurrence_rule=recurrence_rule,
            priority=priority,
            action_url=action_url,
            category=category,
            status="pending" if existing.status == "triggered" else existing.status,
        ),
        actor="system",
    )


def notification_event_exists(session: Session, reminder: Reminder, event_type: str) -> bool:
    if reminder.id is None:
        return False
    return (
        session.exec(
            select(NotificationEvent).where(
                NotificationEvent.reminder_id == reminder.id,
                NotificationEvent.event_type == event_type,
                NotificationEvent.status == "delivered",
            )
        ).first()
        is not None
    )


def _next_recurrence_time(reminder: Reminder) -> tuple[datetime | None, datetime | None]:
    if not reminder.recurrence_rule:
        return None, None
    rule = reminder.recurrence_rule.upper()
    if "DAILY" in rule or rule == "DAILY":
        delta = timedelta(days=1)
    elif "WEEKLY" in rule or rule == "WEEKLY":
        delta = timedelta(days=7)
    else:
        return None, None
    return (
        reminder.trigger_at + delta if reminder.trigger_at else None,
        reminder.due_at + delta if reminder.due_at else None,
    )


def _spawn_next_recurring_reminder(session: Session, reminder: Reminder) -> Reminder | None:
    next_trigger, next_due = _next_recurrence_time(reminder)
    if next_trigger is None and next_due is None:
        return None
    if reminder.source_object_id is None:
        return None
    return create_or_update_reminder_for_object(
        session,
        title=reminder.title,
        description=reminder.description,
        source_module=reminder.source_module,
        source_object_type=reminder.source_object_type or "Reminder",
        source_object_id=reminder.source_object_id,
        reminder_type=reminder.reminder_type,
        trigger_at=next_trigger,
        due_at=next_due,
        recurrence_rule=reminder.recurrence_rule,
        priority=reminder.priority,
        action_url=reminder.action_url,
        category=reminder.category,
    )


def trigger_due_reminders(session: Session, now: datetime | None = None) -> list[Reminder]:
    settings = get_reminder_settings(session)
    if not settings.in_app_enabled:
        return []
    now = ensure_aware(now or utc_now())
    due = list(
        session.exec(
            select(Reminder)
            .where(Reminder.status.in_(["pending", "snoozed"]))
            .order_by(Reminder.priority.desc(), Reminder.trigger_at)
        ).all()
    )
    triggered: list[Reminder] = []
    failures = 0
    for reminder in due:
        try:
            trigger_at = reminder.snoozed_until if reminder.status == "snoozed" and reminder.snoozed_until else reminder.trigger_at
            if trigger_at is None or ensure_aware(trigger_at) > now:
                continue
            reminder.status = "triggered"
            reminder.triggered_at = now
            reminder.updated_at = now
            session.add(reminder)
            session.commit()
            session.refresh(reminder)
            if not notification_event_exists(session, reminder, "triggered"):
                create_notification_event(session, reminder, event_type="triggered", message=reminder.title)
            record_audit_log(
                session,
                actor="system",
                module=reminder.source_module,
                action="trigger_reminder",
                object_type="reminder",
                object_id=reminder.id,
                after=reminder.model_dump(),
            )
            triggered.append(reminder)
        except Exception as exc:  # pragma: no cover - defensive guard around background-style work.
            failures += 1
            record_system_log(
                session,
                level="error",
                module="reminders",
                message="Reminder trigger failed",
                details={"reminder_id": reminder.id, "error": str(exc)},
            )
    record_system_log(
        session,
        level="warning" if failures else "info",
        module="reminders",
        message="Reminder trigger check completed",
        details={"triggered": len(triggered), "failures": failures},
    )
    return triggered


def snooze_reminder(session: Session, reminder: Reminder, *, minutes: int | None = None, snoozed_until: datetime | None = None) -> Reminder:
    settings = get_reminder_settings(session)
    until = snoozed_until or (utc_now() + timedelta(minutes=minutes or settings.default_snooze_minutes))
    updated = update_reminder(session, reminder, ReminderUpdate(status="snoozed", snoozed_until=until), actor="user")
    create_notification_event(session, updated, event_type="snoozed", message=f"Snoozed until {until.isoformat()}")
    return updated


def dismiss_reminder(session: Session, reminder: Reminder) -> Reminder:
    updated = update_reminder(session, reminder, ReminderUpdate(status="dismissed"), actor="user")
    create_notification_event(session, updated, event_type="dismissed", message=f"Dismissed: {updated.title}")
    _spawn_next_recurring_reminder(session, updated)
    return updated


def complete_reminder(session: Session, reminder: Reminder) -> Reminder:
    updated = update_reminder(session, reminder, ReminderUpdate(status="completed"), actor="user")
    create_notification_event(session, updated, event_type="completed", message=f"Completed: {updated.title}")
    _spawn_next_recurring_reminder(session, updated)
    return updated


def expire_old_reminders(session: Session, now: datetime | None = None) -> list[Reminder]:
    settings = get_reminder_settings(session)
    now = ensure_aware(now or utc_now())
    cutoff = now - timedelta(minutes=settings.overdue_grace_minutes)
    expired: list[Reminder] = []
    for reminder in session.exec(select(Reminder).where(Reminder.status.in_(["pending", "triggered", "snoozed"]))).all():
        if reminder.due_at is not None and ensure_aware(reminder.due_at) < cutoff and reminder.status == "pending":
            reminder.status = "expired"
            reminder.updated_at = now
            session.add(reminder)
            expired.append(reminder)
    session.commit()
    for reminder in expired:
        create_notification_event(session, reminder, event_type="expired", message=f"Expired: {reminder.title}")
    return expired


def get_today_reminders(session: Session, target_date: date | None = None) -> list[Reminder]:
    target_date = target_date or date.today()
    start = datetime.combine(target_date, time.min, tzinfo=timezone.utc)
    end = datetime.combine(target_date, time.max, tzinfo=timezone.utc)
    rows = list(
        session.exec(
            select(Reminder)
            .where(
                Reminder.status.in_(["pending", "triggered", "snoozed"]),
                ((Reminder.trigger_at >= start) & (Reminder.trigger_at <= end))
                | ((Reminder.due_at >= start) & (Reminder.due_at <= end))
                | ((Reminder.triggered_at >= start) & (Reminder.triggered_at <= end)),
            )
            .order_by(Reminder.trigger_at, Reminder.due_at, Reminder.priority.desc())
        ).all()
    )
    return [reminder for reminder in rows if should_show_on_today(reminder)]


def get_overdue_reminders(session: Session, now: datetime | None = None) -> list[Reminder]:
    settings = get_reminder_settings(session)
    cutoff = ensure_aware(now or utc_now()) - timedelta(minutes=settings.overdue_grace_minutes)
    return list(
        session.exec(
            select(Reminder)
            .where(
                Reminder.status.in_(["pending", "triggered", "snoozed"]),
                Reminder.due_at != None,  # noqa: E711
                Reminder.due_at < cutoff,
            )
            .order_by(Reminder.due_at, Reminder.priority.desc())
        ).all()
    )


def get_upcoming_reminders(session: Session, *, now: datetime | None = None, limit: int = 50) -> list[Reminder]:
    now = ensure_aware(now or utc_now())
    return list(
        session.exec(
            select(Reminder)
            .where(Reminder.status.in_(["pending", "snoozed"]), Reminder.trigger_at != None, Reminder.trigger_at >= now)  # noqa: E711
            .order_by(Reminder.trigger_at)
            .limit(limit)
        ).all()
    )


def complete_reminders_for_object(session: Session, *, source_module: str, source_object_type: str, source_object_id: int) -> list[Reminder]:
    reminders = list(
        session.exec(
            select(Reminder).where(
                Reminder.source_module == source_module,
                Reminder.source_object_type == source_object_type,
                Reminder.source_object_id == source_object_id,
                Reminder.status.in_(list(ACTIVE_REMINDER_STATUSES)),
            )
        ).all()
    )
    return [complete_reminder(session, reminder) for reminder in reminders]


def dismiss_reminders_for_object(session: Session, *, source_module: str, source_object_type: str, source_object_id: int) -> list[Reminder]:
    reminders = list(
        session.exec(
            select(Reminder).where(
                Reminder.source_module == source_module,
                Reminder.source_object_type == source_object_type,
                Reminder.source_object_id == source_object_id,
                Reminder.status.in_(list(ACTIVE_REMINDER_STATUSES)),
            )
        ).all()
    )
    return [dismiss_reminder(session, reminder) for reminder in reminders]


def source_module_for_time_block(block: TimeBlock) -> str:
    if block.category in {"fitness", "housework", "finance", "finances", "meals"}:
        return "finance" if block.category == "finances" else block.category
    if "weekly review" in block.title.lower():
        return "review"
    return "planner"


def time_block_start(block: TimeBlock) -> datetime:
    return datetime.combine(block.date, block.start_time, tzinfo=timezone.utc)


def create_time_block_reminders(session: Session, block: TimeBlock) -> list[Reminder]:
    if block.id is None or block.status in {"completed", "skipped", "cancelled", "archived"}:
        return []
    source_module = source_module_for_time_block(block)
    if block.category == "housework" and block.estimated_minutes < 15:
        return []
    rules = matching_rules(session, source_module=source_module, source_object_type="TimeBlock", category=block.category)
    if not rules and source_module != "planner":
        rules = matching_rules(session, source_module="planner", source_object_type="TimeBlock", category=None)
    start_at = time_block_start(block)
    reminders: list[Reminder] = []
    for rule in rules:
        trigger_at = start_at - timedelta(minutes=rule.offset_minutes) if rule.offset_direction == "before" else start_at + timedelta(minutes=rule.offset_minutes)
        reminders.append(
            create_or_update_reminder_for_object(
                session,
                title=f"{block.title} ({rule.offset_minutes} min {rule.offset_direction})",
                description=f"Reminder for scheduled block: {block.title}",
                source_module=source_module,
                source_object_type="TimeBlock",
                source_object_id=block.id,
                reminder_type="time_based",
                trigger_at=trigger_at,
                due_at=start_at,
                priority=rule.default_priority,
                action_url="/planner",
                category=block.category,
            )
        )
    return reminders


def complete_time_block_reminders(session: Session, block: TimeBlock) -> list[Reminder]:
    return complete_reminders_for_object(
        session,
        source_module=source_module_for_time_block(block),
        source_object_type="TimeBlock",
        source_object_id=block.id or 0,
    )


def dismiss_time_block_reminders(session: Session, block: TimeBlock) -> list[Reminder]:
    return dismiss_reminders_for_object(
        session,
        source_module=source_module_for_time_block(block),
        source_object_type="TimeBlock",
        source_object_id=block.id or 0,
    )


def bill_due_datetime(bill: Bill, today: date | None = None) -> datetime:
    today = today or date.today()
    if bill.due_date is not None and bill.due_date >= today:
        due = bill.due_date
    else:
        last_day = calendar.monthrange(today.year, today.month)[1]
        due = date(today.year, today.month, min(bill.due_day, last_day))
        if due < today:
            next_month_year = today.year + (1 if today.month == 12 else 0)
            next_month = 1 if today.month == 12 else today.month + 1
            last_day = calendar.monthrange(next_month_year, next_month)[1]
            due = date(next_month_year, next_month, min(bill.due_day, last_day))
    return datetime.combine(due, time(9, 0), tzinfo=timezone.utc)


def create_bill_reminders(session: Session, bill: Bill) -> list[Reminder]:
    if bill.id is None or not bill.active:
        return []
    due_at = bill_due_datetime(bill)
    rules = matching_rules(session, source_module="finance", source_object_type="Bill", category="finance")
    reminders: list[Reminder] = []
    for rule in rules:
        trigger_at = due_at - timedelta(minutes=rule.offset_minutes) if rule.offset_direction == "before" else due_at + timedelta(minutes=rule.offset_minutes)
        reminders.append(
            create_or_update_reminder_for_object(
                session,
                title=f"{bill.name} due ({rule.offset_minutes // 1440 if rule.offset_minutes >= 1440 else rule.offset_minutes} {'days' if rule.offset_minutes >= 1440 else 'min'} {rule.offset_direction})",
                description=f"{bill.name} is due for {bill.amount}.",
                source_module="finance",
                source_object_type="Bill",
                source_object_id=bill.id,
                reminder_type="due_date",
                trigger_at=trigger_at,
                due_at=due_at,
                priority=rule.default_priority,
                action_url="/finances/bills",
                category="finance",
            )
        )
    return reminders


def create_review_item_reminder(session: Session, item: ReviewItem) -> Reminder | None:
    if item.id is None or item.status != "open" or item.severity not in {"warning", "important", "critical"}:
        return None
    now = utc_now()
    return create_or_update_reminder_for_object(
        session,
        title=f"Review: {item.title}",
        description=item.description,
        source_module=item.source_module,
        source_object_type="ReviewItem",
        source_object_id=item.id,
        reminder_type="review",
        trigger_at=now,
        due_at=now + timedelta(days=1),
        recurrence_rule="DAILY",
        priority="high" if item.severity in {"important", "critical"} else "medium",
        action_url=item.action_url or "/system",
        category="review",
    )
