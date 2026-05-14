from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from sqlmodel import Session, select

from ..models import ActionItem, ActionItemCreate, ActionItemUpdate, utc_now
from .audit_log import record_audit_log


ACTIVE_ACTION_STATUSES = ["suggested", "approved", "scheduled"]


def create_action_item(session: Session, action: ActionItemCreate, *, actor: str = "user") -> ActionItem:
    db_action = ActionItem.model_validate(action)
    session.add(db_action)
    session.commit()
    session.refresh(db_action)
    record_audit_log(
        session,
        actor=actor,
        module=db_action.source_module,
        action="create_action_item",
        object_type="action_item",
        object_id=db_action.id,
        after=db_action.model_dump(),
    )
    if db_action.due_date is not None and db_action.id is not None:
        from ..reminders.service import create_or_update_reminder_for_object

        due_at = datetime.combine(db_action.due_date, time(9, 0), tzinfo=timezone.utc)
        create_or_update_reminder_for_object(
            session,
            title=f"Action due: {db_action.title}",
            description=db_action.description,
            source_module=db_action.source_module,
            source_object_type="ActionItem",
            source_object_id=db_action.id,
            reminder_type="due_date",
            trigger_at=due_at,
            due_at=due_at,
            priority=db_action.priority,
            action_url="/today",
            category=db_action.source_module,
        )
    return db_action


def create_action_item_from_module(
    session: Session,
    *,
    title: str,
    source_module: str,
    description: str | None = None,
    source_object_type: str | None = None,
    source_object_id: int | None = None,
    priority: str = "medium",
    estimated_minutes: int | None = None,
    status: str = "suggested",
) -> ActionItem:
    existing = None
    if source_object_type and source_object_id is not None:
        existing = session.exec(
            select(ActionItem).where(
                ActionItem.source_module == source_module,
                ActionItem.source_object_type == source_object_type,
                ActionItem.source_object_id == source_object_id,
                ActionItem.status.in_(["suggested", "approved", "scheduled"]),
            )
        ).first()
    if existing is not None:
        return existing

    return create_action_item(
        session,
        ActionItemCreate(
            title=title,
            description=description,
            source_module=source_module,
            source_object_type=source_object_type,
            source_object_id=source_object_id,
            priority=priority,
            estimated_minutes=estimated_minutes,
            status=status,
        ),
        actor="system",
    )


def _normalized_recurrence_rule(value: str | None) -> str | None:
    if not value:
        return None
    normalized = value.strip().lower()
    if normalized.startswith("rrule:"):
        normalized = normalized.removeprefix("rrule:")
    return normalized or None


def _add_month(value: date) -> date:
    next_month = value.month + 1
    next_year = value.year
    if next_month > 12:
        next_month = 1
        next_year += 1
    month_lengths = [31, 29 if next_year % 4 == 0 and (next_year % 100 != 0 or next_year % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return date(next_year, next_month, min(value.day, month_lengths[next_month - 1]))


def next_recurring_action_due_date(action_item: ActionItem) -> date | None:
    rule = _normalized_recurrence_rule(action_item.recurrence_rule)
    if not rule:
        return None
    base = action_item.due_date or utc_now().date()
    if rule in {"daily", "freq=daily"} or "freq=daily" in rule:
        return base + timedelta(days=1)
    if rule in {"weekday", "weekdays", "business_day", "business_days"}:
        candidate = base + timedelta(days=1)
        while candidate.weekday() >= 5:
            candidate += timedelta(days=1)
        return candidate
    if rule in {"weekly", "freq=weekly"} or "freq=weekly" in rule:
        return base + timedelta(days=7)
    if rule in {"monthly", "freq=monthly"} or "freq=monthly" in rule:
        return _add_month(base)
    return None


def _spawn_next_recurring_action_item(session: Session, action_item: ActionItem) -> ActionItem | None:
    next_due = next_recurring_action_due_date(action_item)
    if next_due is None:
        return None
    existing = session.exec(
        select(ActionItem).where(
            ActionItem.title == action_item.title,
            ActionItem.source_module == action_item.source_module,
            ActionItem.recurrence_rule == action_item.recurrence_rule,
            ActionItem.due_date == next_due,
            ActionItem.status.in_(ACTIVE_ACTION_STATUSES),
        )
    ).first()
    if existing is not None:
        return existing
    return create_action_item(
        session,
        ActionItemCreate(
            title=action_item.title,
            description=action_item.description,
            source_module=action_item.source_module,
            source_object_type=action_item.source_object_type,
            source_object_id=action_item.source_object_id,
            status="suggested",
            priority=action_item.priority,
            estimated_minutes=action_item.estimated_minutes,
            due_date=next_due,
            preferred_time_of_day=action_item.preferred_time_of_day,
            recurrence_rule=action_item.recurrence_rule,
        ),
        actor="system",
    )


def update_action_item(session: Session, action_item: ActionItem, update: ActionItemUpdate) -> ActionItem:
    before = action_item.model_dump()
    update_data = update.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(action_item, key, value)
    action_item.updated_at = utc_now()
    session.add(action_item)
    session.commit()
    session.refresh(action_item)
    record_audit_log(
        session,
        actor="user",
        module=action_item.source_module,
        action="update_action_item",
        object_type="action_item",
        object_id=action_item.id,
        before=before,
        after=action_item.model_dump(),
    )
    if action_item.id is not None:
        from ..reminders.service import complete_reminders_for_object, create_or_update_reminder_for_object, dismiss_reminders_for_object

        if action_item.status == "completed":
            complete_reminders_for_object(session, source_module=action_item.source_module, source_object_type="ActionItem", source_object_id=action_item.id)
        elif action_item.status in {"skipped", "archived"}:
            dismiss_reminders_for_object(session, source_module=action_item.source_module, source_object_type="ActionItem", source_object_id=action_item.id)
        elif action_item.due_date is not None:
            due_at = datetime.combine(action_item.due_date, time(9, 0), tzinfo=timezone.utc)
            create_or_update_reminder_for_object(
                session,
                title=f"Action due: {action_item.title}",
                description=action_item.description,
                source_module=action_item.source_module,
                source_object_type="ActionItem",
                source_object_id=action_item.id,
                reminder_type="due_date",
                trigger_at=due_at,
                due_at=due_at,
                priority=action_item.priority,
                action_url="/today",
                category=action_item.source_module,
            )
    if "status" in update_data and action_item.status in {"completed", "skipped"}:
        _spawn_next_recurring_action_item(session, action_item)
    return action_item


def complete_action_item(session: Session, action_item: ActionItem) -> ActionItem:
    return update_action_item(session, action_item, ActionItemUpdate(status="completed"))


def skip_action_item(session: Session, action_item: ActionItem) -> ActionItem:
    return update_action_item(session, action_item, ActionItemUpdate(status="skipped"))
