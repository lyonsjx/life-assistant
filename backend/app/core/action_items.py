from __future__ import annotations

from datetime import datetime, time, timezone

from sqlmodel import Session, select

from ..models import ActionItem, ActionItemCreate, ActionItemUpdate, utc_now
from .audit_log import record_audit_log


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


def update_action_item(session: Session, action_item: ActionItem, update: ActionItemUpdate) -> ActionItem:
    before = action_item.model_dump()
    for key, value in update.model_dump(exclude_unset=True).items():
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
    return action_item


def complete_action_item(session: Session, action_item: ActionItem) -> ActionItem:
    return update_action_item(session, action_item, ActionItemUpdate(status="completed"))


def skip_action_item(session: Session, action_item: ActionItem) -> ActionItem:
    return update_action_item(session, action_item, ActionItemUpdate(status="skipped"))
