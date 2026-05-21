from __future__ import annotations

from datetime import time

from sqlmodel import Session, select

from ..models import MealPlanEntry, MealPrepSession, Recipe, ShoppingTrip, TimeBlock, utc_now
from ..reminders.service import create_time_block_reminders
from ..scheduling.schedule_requests import get_or_create_daily_plan, get_or_create_weekly_plan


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
    weekly_plan = get_or_create_weekly_plan(session, target_date)
    daily_plan = get_or_create_daily_plan(session, weekly_plan, target_date)
    if block is None:
        block = TimeBlock(
            weekly_plan_id=weekly_plan.id,
            daily_plan_id=daily_plan.id,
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
        block.weekly_plan_id = weekly_plan.id
        block.daily_plan_id = daily_plan.id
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


def default_meal_time(meal_slot: str) -> tuple[time, time]:
    normalized = meal_slot.lower().strip()
    if normalized == "breakfast":
        return time(7, 0), time(7, 30)
    if normalized == "lunch":
        return time(12, 0), time(12, 30)
    return time(18, 30), time(19, 30)


def create_meal_entry_block(session: Session, entry: MealPlanEntry) -> TimeBlock:
    if entry.recipe_id is None:
        raise ValueError("Meal plan entry has no recipe to schedule.")
    recipe = session.get(Recipe, entry.recipe_id)
    recipe_title = recipe.title if recipe is not None else "Planned meal"
    start, end = default_meal_time(entry.meal_slot)
    title = f"{entry.meal_slot.replace('_', ' ').title()}: {recipe_title}"
    block = create_or_update_meals_time_block(
        session,
        source_type="meal_plan_entry",
        source_id=entry.id or 0,
        title=title,
        target_date=entry.date,
        start_time=start,
        end_time=end,
        minutes=max(1, (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)),
    )
    if entry.status in {"made", "completed"}:
        block.status = "completed"
    elif entry.status in {"skipped", "cancelled"}:
        block.status = "skipped"
    else:
        block.status = "scheduled"
    session.add(block)
    session.commit()
    session.refresh(block)
    create_time_block_reminders(session, block)
    return block


def create_meal_entry_blocks_for_plan(session: Session, meal_plan_id: int) -> list[TimeBlock]:
    entries = list(session.exec(select(MealPlanEntry).where(MealPlanEntry.meal_plan_id == meal_plan_id).order_by(MealPlanEntry.date, MealPlanEntry.meal_slot)).all())
    return [create_meal_entry_block(session, entry) for entry in entries if entry.id is not None and entry.recipe_id is not None]


def complete_meal_entry_block(session: Session, entry: MealPlanEntry) -> TimeBlock | None:
    if entry.id is None:
        return None
    block = session.exec(select(TimeBlock).where(TimeBlock.source_type == "meal_plan_entry", TimeBlock.source_id == entry.id)).first()
    if block is None:
        block = create_meal_entry_block(session, entry)
    block.status = "completed"
    block.updated_at = utc_now()
    session.add(block)
    session.commit()
    session.refresh(block)
    return block
