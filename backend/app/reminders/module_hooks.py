from __future__ import annotations

from sqlmodel import Session

from ..models import Bill, Reminder, ReviewItem, ScheduleConflict, TimeBlock
from .service import (
    create_bill_reminders,
    create_or_update_reminder_for_object,
    create_review_item_reminder,
    create_time_block_reminders,
)


def create_time_block_reminders_for_module(session: Session, block: TimeBlock) -> list[Reminder]:
    return create_time_block_reminders(session, block)


def create_bill_due_reminders(session: Session, bill: Bill) -> list[Reminder]:
    return create_bill_reminders(session, bill)


def create_review_item_due_reminder(session: Session, item: ReviewItem) -> Reminder | None:
    return create_review_item_reminder(session, item)


def create_schedule_conflict_reminder(session: Session, conflict: ScheduleConflict) -> Reminder | None:
    if conflict.id is None or conflict.status != "open" or conflict.severity not in {"warning", "critical"}:
        return None
    return create_or_update_reminder_for_object(
        session,
        title=f"Schedule conflict: {conflict.title}",
        description=conflict.description,
        source_module="scheduling",
        source_object_type="ScheduleConflict",
        source_object_id=conflict.id,
        reminder_type="review",
        trigger_at=conflict.created_at,
        due_at=conflict.created_at,
        priority="high" if conflict.severity == "critical" else "medium",
        action_url="/planner",
        category="review",
    )


def create_meal_prep_reminder(session: Session, source_object_id: int, title: str = "Meal Prep") -> Reminder:
    return create_or_update_reminder_for_object(
        session,
        title=title,
        source_module="meals",
        source_object_type="MealPrepSession",
        source_object_id=source_object_id,
        category="meals",
    )


def create_grocery_shopping_reminder(session: Session, source_object_id: int, title: str = "Grocery Shopping") -> Reminder:
    return create_or_update_reminder_for_object(
        session,
        title=title,
        source_module="meals",
        source_object_type="ShoppingTrip",
        source_object_id=source_object_id,
        category="meals",
    )


def create_housework_reminder(session: Session, source_object_id: int, title: str = "Housework") -> Reminder:
    return create_or_update_reminder_for_object(
        session,
        title=title,
        source_module="housework",
        source_object_type="CleaningJobChunk",
        source_object_id=source_object_id,
        category="housework",
    )


def create_fitness_reminder(session: Session, source_object_type: str, source_object_id: int, title: str) -> Reminder:
    return create_or_update_reminder_for_object(
        session,
        title=title,
        source_module="fitness",
        source_object_type=source_object_type,
        source_object_id=source_object_id,
        category="fitness",
    )

