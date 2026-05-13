from __future__ import annotations

from datetime import time

from sqlmodel import Session, select

from ..models import MealPrepSession, ScheduleRequest, ScheduleRequestCreate, ShoppingTrip, TimeBlock, utc_now
from ..scheduling.schedule_requests import create_schedule_request


def minutes_between(start: time | None, end: time | None, fallback: int) -> int:
    if start is None or end is None:
        return fallback
    minutes = (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
    return minutes if minutes > 0 else fallback


def existing_request(session: Session, source_object_type: str, source_object_id: int | None) -> ScheduleRequest | None:
    if source_object_id is None:
        return None
    return session.exec(
        select(ScheduleRequest).where(
            ScheduleRequest.source_module == "meals",
            ScheduleRequest.source_object_type == source_object_type,
            ScheduleRequest.source_object_id == source_object_id,
            ScheduleRequest.status.in_(["pending", "scheduled"]),
        )
    ).first()


def link_generated_time_block(session: Session, request: ScheduleRequest) -> None:
    if request.generated_time_block_id is None:
        return
    if request.source_object_type == "ShoppingTrip" and request.source_object_id is not None:
        trip = session.get(ShoppingTrip, request.source_object_id)
        if trip is not None:
            trip.schedule_request_id = request.id
            trip.planner_time_block_id = request.generated_time_block_id
            trip.updated_at = utc_now()
            session.add(trip)
    if request.source_object_type == "MealPrepSession" and request.source_object_id is not None:
        meal_prep = session.get(MealPrepSession, request.source_object_id)
        if meal_prep is not None:
            meal_prep.schedule_request_id = request.id
            meal_prep.planner_time_block_id = request.generated_time_block_id
            meal_prep.updated_at = utc_now()
            session.add(meal_prep)
    session.commit()


def create_grocery_shopping_request(session: Session, trip: ShoppingTrip) -> ScheduleRequest:
    existing = existing_request(session, "ShoppingTrip", trip.id)
    if existing is not None:
        trip.schedule_request_id = existing.id
        if existing.generated_time_block_id is not None:
            trip.planner_time_block_id = existing.generated_time_block_id
        trip.updated_at = utc_now()
        session.add(trip)
        session.commit()
        return existing

    request = create_schedule_request(
        session,
        ScheduleRequestCreate(
            title="Grocery Shopping",
            description="Shop for the active grocery list.",
            source_module="meals",
            source_object_type="ShoppingTrip",
            source_object_id=trip.id,
            requested_category="meals",
            estimated_minutes=minutes_between(trip.planned_start_time, trip.planned_end_time, 60),
            priority="medium",
            rigidity="anchored",
            earliest_date=trip.planned_date,
            latest_date=trip.planned_date,
            preferred_time_of_day="afternoon",
            status="pending",
        ),
        actor="system",
    )
    trip.schedule_request_id = request.id
    trip.updated_at = utc_now()
    session.add(trip)
    session.commit()
    return request


def create_meal_prep_request(session: Session, meal_prep: MealPrepSession) -> ScheduleRequest:
    existing = existing_request(session, "MealPrepSession", meal_prep.id)
    if existing is not None:
        meal_prep.schedule_request_id = existing.id
        if existing.generated_time_block_id is not None:
            meal_prep.planner_time_block_id = existing.generated_time_block_id
        meal_prep.updated_at = utc_now()
        session.add(meal_prep)
        session.commit()
        return existing

    request = create_schedule_request(
        session,
        ScheduleRequestCreate(
            title="Meal Prep",
            description="Prep planned meals for the week.",
            source_module="meals",
            source_object_type="MealPrepSession",
            source_object_id=meal_prep.id,
            requested_category="meals",
            estimated_minutes=minutes_between(meal_prep.planned_start_time, meal_prep.planned_end_time, 90),
            priority="medium",
            rigidity="anchored",
            earliest_date=meal_prep.planned_date,
            latest_date=meal_prep.planned_date,
            preferred_time_of_day="afternoon",
            status="pending",
        ),
        actor="system",
    )
    meal_prep.schedule_request_id = request.id
    meal_prep.updated_at = utc_now()
    session.add(meal_prep)
    session.commit()
    return request


def link_meal_schedule_request_to_block(session: Session, block: TimeBlock) -> None:
    if block.source_schedule_request_id is None:
        return
    request = session.get(ScheduleRequest, block.source_schedule_request_id)
    if request is None or request.source_module != "meals":
        return
    link_generated_time_block(session, request)
