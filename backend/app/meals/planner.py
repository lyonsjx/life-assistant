from __future__ import annotations

from datetime import time

from sqlmodel import Session, select

from ..models import MealPrepSession, ShoppingTrip, TimeBlock, utc_now
from ..reminders.service import create_time_block_reminders


def create_or_update_meals_time_block(
    session: Session,
    *,
    source_type: str,
    source_id: int,
    title: str,
    target_date,
    start_time: time | None,
    end_time: time | None,
    minutes: int,
) -> TimeBlock:
    block = session.exec(select(TimeBlock).where(TimeBlock.source_type == source_type, TimeBlock.source_id == source_id)).first()
    start_value = start_time or time(15, 0)
    end_value = end_time or add_minutes(start_value, minutes)
    if block is None:
        block = TimeBlock(
            title=title,
            category="meals",
            day_of_week=target_date.weekday(),
            date=target_date,
            start_time=start_value,
            end_time=end_value,
            estimated_minutes=minutes,
            priority="medium",
            rigidity="anchored",
            recurrence="none",
            status="scheduled",
            source_type=source_type,
            source_id=source_id,
        )
    else:
        block.title = title
        block.category = "meals"
        block.day_of_week = target_date.weekday()
        block.date = target_date
        block.start_time = start_value
        block.end_time = end_value
        block.estimated_minutes = minutes
        block.status = "scheduled"
        block.updated_at = utc_now()
    session.add(block)
    session.flush()
    return block


def add_minutes(value: time, minutes: int) -> time:
    total = value.hour * 60 + value.minute + minutes
    total = max(0, min(total, 23 * 60 + 59))
    return time(hour=total // 60, minute=total % 60)


def create_shopping_trip_block(session: Session, trip: ShoppingTrip) -> TimeBlock:
    block = create_or_update_meals_time_block(
        session,
        source_type="shopping_trip",
        source_id=trip.id,
        title="Grocery Shopping",
        target_date=trip.planned_date,
        start_time=trip.planned_start_time,
        end_time=trip.planned_end_time,
        minutes=60,
    )
    trip.planner_time_block_id = block.id
    trip.updated_at = utc_now()
    session.add(trip)
    session.commit()
    session.refresh(block)
    create_time_block_reminders(session, block)
    return block


def create_meal_prep_block(session: Session, meal_prep: MealPrepSession) -> TimeBlock:
    block = create_or_update_meals_time_block(
        session,
        source_type="meal_prep",
        source_id=meal_prep.id,
        title="Meal Prep",
        target_date=meal_prep.planned_date,
        start_time=meal_prep.planned_start_time,
        end_time=meal_prep.planned_end_time,
        minutes=90,
    )
    meal_prep.planner_time_block_id = block.id
    meal_prep.updated_at = utc_now()
    session.add(meal_prep)
    session.commit()
    session.refresh(block)
    create_time_block_reminders(session, block)
    return block
