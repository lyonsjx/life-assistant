from __future__ import annotations

from collections.abc import Generator
from datetime import date, time, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.database import get_session
from app.fitness.plan_import import ImportSummary, ParsedWorkoutTemplate, cleanup_duplicate_workouts, schedule_upcoming_workouts, strip_day_prefix
from app.fitness.scheduling_hooks import (
    create_lifting_schedule_request,
    create_next_week_fitness_requests,
    deduplicate_lifting_workout_time_blocks,
    materialize_missing_lifting_workouts,
    repair_lifting_planner_blocks,
)
from app.main import app, seed_default_finance_import_data, seed_default_schedule_data
from app.meals.seed import seed_default_meals_data
from app.housework.seed import seed_default_housework_data
from app.fitness.seed import seed_default_fitness_data
from app.models import LiftingWorkout, LiftingWorkoutTemplate, ScheduleRequest, TimeBlock
from app.scheduling.planner_engine import process_pending_requests
from app.scheduling.seed import seed_default_scheduling_data
from app.scheduling.time_utils import week_start_for


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        seed_default_schedule_data(session)
        seed_default_scheduling_data(session)
        seed_default_finance_import_data(session)
        seed_default_meals_data(session)
        seed_default_housework_data(session)
        seed_default_fitness_data(session)
    app.state.test_engine = test_engine

    def get_test_session() -> Generator[Session, None, None]:
        with Session(test_engine) as session:
            yield session

    app.dependency_overrides[get_session] = get_test_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Mon — Lower A", "Lower A"),
        ("Monday: Lower", "Lower"),
        ("Tue — Upper A", "Upper A"),
        ("Tuesday - Upper A", "Upper A"),
        ("wed - Push", "Push"),
        ("Wednesday: Push", "Push"),
        ("Thu — Lower B", "Lower B"),
        ("Thursday: Pull", "Pull"),
        ("Fri - Upper B", "Upper B"),
        ("Saturday: Conditioning", "Conditioning"),
        ("Sun — Mobility", "Mobility"),
        ("No Prefix", "No Prefix"),
    ],
)
def test_strip_day_prefix_handles_all_variants(title: str, expected: str) -> None:
    assert strip_day_prefix(title) == expected


def _create_template(client: TestClient, *, name: str, focus: str) -> dict:
    response = client.post(
        "/fitness/lifting/templates",
        json={"name": name, "focus": focus, "description": "Test template", "active": True},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_workout_from_template(client: TestClient, *, template_id: int, planned_date: date, start: str, end: str) -> dict:
    response = client.post(
        "/fitness/lifting/workouts/from-template",
        json={
            "workout_template_id": template_id,
            "planned_date": planned_date.isoformat(),
            "start_time": start,
            "end_time": end,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _blocks_for_date(client: TestClient, target_date: date) -> list[dict]:
    start = week_start_for(target_date)
    week = client.get(f"/schedule/week?week_start={start.isoformat()}").json()
    return [block for day in week["days"] for block in day["time_blocks"] if block["date"] == target_date.isoformat()]


def test_completed_lifting_workout_remains_visible_on_planner_and_today(client: TestClient) -> None:
    target_date = week_start_for(date.today() + timedelta(days=42))
    template = _create_template(client, name="Completed Legs", focus="legs")
    workout = _create_workout_from_template(client, template_id=template["id"], planned_date=target_date, start="10:00", end="11:00")

    response = client.post(f"/fitness/lifting/workouts/{workout['id']}/complete")
    assert response.status_code == 200, response.text

    with Session(client.app.state.test_engine) as session:
        completed_non_lifting_block = TimeBlock(
            title="Completed admin item",
            category="admin",
            date=target_date,
            day_of_week=target_date.weekday(),
            start_time=time(12, 0),
            end_time=time(13, 0),
            estimated_minutes=60,
            status="completed",
        )
        session.add(completed_non_lifting_block)
        session.commit()
        session.refresh(completed_non_lifting_block)
        non_lifting_block_id = completed_non_lifting_block.id

    planner_blocks = _blocks_for_date(client, target_date)
    completed_lifting_block = next(
        block
        for block in planner_blocks
        if block["source_type"] == "LiftingWorkout" and block["source_id"] == workout["id"]
    )
    assert completed_lifting_block["status"] == "completed"
    assert all(block["id"] != non_lifting_block_id for block in planner_blocks)

    today_response = client.get("/dashboard/today", params={"date": target_date.isoformat()})
    assert today_response.status_code == 200, today_response.text
    today_blocks = today_response.json()["today_time_blocks"]
    assert any(block["source_id"] == workout["id"] and block["status"] == "completed" for block in today_blocks)
    assert all(block["id"] != non_lifting_block_id for block in today_blocks)


def test_reschedule_keeps_same_focus_workouts_unless_replace(client: TestClient) -> None:
    target_date = date.today() + timedelta(days=35)
    target_week = week_start_for(target_date)
    target_date = target_week
    existing_template = _create_template(client, name="Upper A", focus="upper")
    moved_template = _create_template(client, name="Tue — Upper A", focus="upper")
    existing = _create_workout_from_template(client, template_id=existing_template["id"], planned_date=target_date, start="10:00", end="11:00")
    moved_workout = _create_workout_from_template(client, template_id=moved_template["id"], planned_date=target_date + timedelta(days=1), start="12:00", end="13:00")

    response = client.post(
        f"/fitness/lifting/workouts/{moved_workout['id']}/reschedule",
        json={"planned_date": target_date.isoformat(), "start_time": "11:15", "end_time": "12:15"},
    )

    assert response.status_code == 200, response.text
    moved = response.json()
    assert moved["planned_date"] == target_date.isoformat()
    assert moved["title"] == "Upper A"
    workouts = client.get("/fitness/lifting/workouts").json()
    existing_after = next(workout for workout in workouts if workout["id"] == existing["id"])
    moved_after = next(workout for workout in workouts if workout["id"] == moved_workout["id"])
    assert existing_after["status"] == "scheduled"
    assert moved_after["status"] == "scheduled"
    blocks = _blocks_for_date(client, target_date)
    assert {block["source_id"] for block in blocks if block["source_type"] == "LiftingWorkout"} >= {existing["id"], moved_workout["id"]}


def test_reschedule_can_swap_with_target_day_lift(client: TestClient) -> None:
    target_date = week_start_for(date.today() + timedelta(days=70))
    old_date = target_date + timedelta(days=1)
    lower_template = _create_template(client, name="Lower A", focus="lower")
    upper_template = _create_template(client, name="Upper A", focus="upper")
    lower = _create_workout_from_template(client, template_id=lower_template["id"], planned_date=target_date, start="10:00", end="11:00")
    upper = _create_workout_from_template(client, template_id=upper_template["id"], planned_date=old_date, start="12:00", end="13:00")

    response = client.post(
        f"/fitness/lifting/workouts/{upper['id']}/reschedule",
        json={
            "planned_date": target_date.isoformat(),
            "start_time": "10:00",
            "end_time": "11:00",
            "target_date_conflict_strategy": "swap",
            "swap_with_lifting_workout_id": lower["id"],
        },
    )

    assert response.status_code == 200, response.text
    moved = response.json()
    assert moved["planned_date"] == target_date.isoformat()
    workouts = client.get("/fitness/lifting/workouts").json()
    lower_after = next(workout for workout in workouts if workout["id"] == lower["id"])
    assert lower_after["planned_date"] == old_date.isoformat()
    assert lower_after["status"] == "scheduled"
    old_blocks = _blocks_for_date(client, old_date)
    lower_block = next(block for block in old_blocks if block["source_type"] == "LiftingWorkout" and block["source_id"] == lower["id"])
    assert lower_block["start_time"] == "12:00:00"
    assert lower_block["end_time"] == "13:00:00"


def test_reschedule_can_replace_target_day_lifts(client: TestClient) -> None:
    target_date = week_start_for(date.today() + timedelta(days=84))
    old_date = target_date + timedelta(days=1)
    lower_template = _create_template(client, name="Lower A", focus="lower")
    upper_template = _create_template(client, name="Upper A", focus="upper")
    lower = _create_workout_from_template(client, template_id=lower_template["id"], planned_date=target_date, start="10:00", end="11:00")
    upper = _create_workout_from_template(client, template_id=upper_template["id"], planned_date=old_date, start="12:00", end="13:00")

    response = client.post(
        f"/fitness/lifting/workouts/{upper['id']}/reschedule",
        json={
            "planned_date": target_date.isoformat(),
            "start_time": "10:00",
            "end_time": "11:00",
            "target_date_conflict_strategy": "replace",
        },
    )

    assert response.status_code == 200, response.text
    moved = response.json()
    assert moved["planned_date"] == target_date.isoformat()
    workouts = client.get("/fitness/lifting/workouts").json()
    lower_after = next(workout for workout in workouts if workout["id"] == lower["id"])
    assert lower_after["status"] == "skipped"
    with Session(client.app.state.test_engine) as session:
        lower_block = session.get(TimeBlock, lower["planner_time_block_id"])
        assert lower_block is not None
        assert lower_block.status == "skipped"


def test_reschedule_updates_block_title_to_clean_template_name(client: TestClient) -> None:
    template = _create_template(client, name="Mon — Upper A", focus="upper")
    original_date = week_start_for(date.today() + timedelta(days=63))
    new_date = original_date + timedelta(days=1)
    workout = _create_workout_from_template(client, template_id=template["id"], planned_date=original_date, start="10:00", end="11:00")

    with Session(client.app.state.test_engine) as session:
        block = session.get(TimeBlock, workout["planner_time_block_id"])
        assert block is not None
        block.title = "Mon — Upper A"
        session.add(block)
        session.commit()

    response = client.post(
        f"/fitness/lifting/workouts/{workout['id']}/reschedule",
        json={"planned_date": new_date.isoformat(), "start_time": "12:00", "end_time": "13:00"},
    )

    assert response.status_code == 200, response.text
    moved = response.json()
    assert moved["title"] == "Upper A"
    with Session(client.app.state.test_engine) as session:
        block = session.get(TimeBlock, moved["planner_time_block_id"])
        assert block is not None
        assert block.title == "Upper A"


def test_raw_time_block_patch_syncs_lifting_triplet(client: TestClient) -> None:
    template = _create_template(client, name="Upper", focus="upper")
    original_date = week_start_for(date.today() + timedelta(days=98))
    new_date = original_date + timedelta(days=2)
    workout = _create_workout_from_template(client, template_id=template["id"], planned_date=original_date, start="10:00", end="11:00")

    response = client.patch(
        f"/time-blocks/{workout['planner_time_block_id']}",
        json={"date": new_date.isoformat(), "start_time": "13:15", "end_time": "14:15"},
    )

    assert response.status_code == 200, response.text
    block_payload = response.json()
    assert block_payload["date"] == new_date.isoformat()
    assert block_payload["title"] == "Upper"
    with Session(client.app.state.test_engine) as session:
        synced_workout = session.get(LiftingWorkout, workout["id"])
        assert synced_workout is not None
        assert synced_workout.planned_date == new_date
        assert synced_workout.status == "scheduled"
        assert synced_workout.planner_time_block_id == workout["planner_time_block_id"]
        block = session.get(TimeBlock, workout["planner_time_block_id"])
        assert block is not None
        assert block.date == new_date
        assert block.day_of_week == new_date.weekday()
        assert block.start_time == time(13, 15)
        assert block.end_time == time(14, 15)
        request = session.get(ScheduleRequest, synced_workout.schedule_request_id)
        assert request is not None
        assert request.earliest_date == new_date
        assert request.latest_date == new_date
        assert request.preferred_days == str(new_date.weekday())
        assert request.generated_time_block_id == block.id


def test_cleanup_duplicate_workouts_syncs_block_titles() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        template = LiftingWorkoutTemplate(name="Upper A", focus="upper", active=True)
        session.add(template)
        session.commit()
        session.refresh(template)
        workout = LiftingWorkout(
            workout_template_id=template.id,
            title="Upper A",
            planned_date=date(2026, 6, 1),
            planned_duration_minutes=60,
            focus="upper",
            status="scheduled",
        )
        session.add(workout)
        session.commit()
        session.refresh(workout)
        block = TimeBlock(
            title="Tue — Upper A",
            category="fitness",
            date=workout.planned_date,
            day_of_week=workout.planned_date.weekday(),
            start_time=time(10, 0),
            end_time=time(11, 0),
            source_type="LiftingWorkout",
            source_id=workout.id,
        )
        session.add(block)
        session.commit()
        session.refresh(block)

        summary = cleanup_duplicate_workouts(session)

        session.refresh(block)
        assert summary["blocks_cleaned"] == 1
        assert block.title == "Upper A"


def test_cleanup_duplicate_workouts_syncs_workout_dates_from_blocks() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        template = LiftingWorkoutTemplate(name="Upper", focus="upper", active=True)
        session.add(template)
        session.commit()
        session.refresh(template)
        workout = LiftingWorkout(
            workout_template_id=template.id,
            title="Upper",
            planned_date=date(2026, 9, 11),
            planned_duration_minutes=60,
            focus="upper",
            status="scheduled",
        )
        session.add(workout)
        session.commit()
        session.refresh(workout)
        request = ScheduleRequest(
            title="Upper",
            source_module="fitness",
            source_object_type="LiftingWorkout",
            source_object_id=workout.id,
            requested_category="fitness",
            estimated_minutes=60,
            earliest_date=workout.planned_date,
            latest_date=workout.planned_date,
            preferred_days=str(workout.planned_date.weekday()),
            status="scheduled",
        )
        session.add(request)
        session.commit()
        session.refresh(request)
        block_date = date(2026, 9, 13)
        block = TimeBlock(
            title="Upper",
            category="fitness",
            date=block_date,
            day_of_week=block_date.weekday(),
            start_time=time(13, 0),
            end_time=time(14, 0),
            source_type="LiftingWorkout",
            source_id=workout.id,
            source_schedule_request_id=request.id,
            status="scheduled",
        )
        session.add(block)
        session.commit()
        session.refresh(block)
        workout.schedule_request_id = request.id
        workout.planner_time_block_id = block.id
        request.generated_time_block_id = block.id
        session.add(workout)
        session.add(request)
        session.commit()

        summary = cleanup_duplicate_workouts(session)

        session.refresh(workout)
        session.refresh(request)
        assert summary["blocks_cleaned"] == 1
        assert workout.planned_date == block_date
        assert request.earliest_date == block_date
        assert request.latest_date == block_date
        assert request.preferred_days == str(block_date.weekday())


def test_schedule_upcoming_workouts_dedups_by_focus_not_template_id() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        seed_default_schedule_data(session)
        first = LiftingWorkoutTemplate(name="Upper A", focus="upper", active=True)
        second = LiftingWorkoutTemplate(name="Upper A Duplicate", focus="upper", active=True)
        session.add(first)
        session.add(second)
        session.commit()
        session.refresh(first)
        session.refresh(second)
        parsed_templates = [
            ParsedWorkoutTemplate(name=first.name, weekday=0, focus=first.focus),
            ParsedWorkoutTemplate(name=second.name, weekday=1, focus=second.focus),
        ]
        summary = ImportSummary()

        schedule_upcoming_workouts(
            session,
            parsed_templates,
            {first.name: first, second.name: second},
            summary,
            today=date(2026, 6, 1),
        )

        workouts = session.exec(select(LiftingWorkout).where(LiftingWorkout.status.in_(["planned", "scheduled"]))).all()
        counts_by_week: dict[date, int] = {}
        for workout in workouts:
            counts_by_week[week_start_for(workout.planned_date)] = counts_by_week.get(week_start_for(workout.planned_date), 0) + 1
        assert summary.upcoming_workouts_scheduled == 4
        assert set(counts_by_week.values()) == {1}


def test_repair_lifting_planner_blocks_requeues_stale_scheduled_request() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        seed_default_schedule_data(session)
        seed_default_scheduling_data(session)
        target_date = week_start_for(date.today()) + timedelta(days=3)
        template = LiftingWorkoutTemplate(name="Lower B", focus="lower_b", active=True)
        session.add(template)
        session.commit()
        session.refresh(template)
        workout = LiftingWorkout(
            workout_template_id=template.id,
            title=template.name,
            planned_date=target_date,
            planned_duration_minutes=60,
            focus=template.focus,
            status="planned",
        )
        session.add(workout)
        session.commit()
        session.refresh(workout)
        request = create_lifting_schedule_request(session, workout)
        process_pending_requests(session, start_date=target_date, end_date=target_date)
        session.refresh(workout)
        session.refresh(request)
        stale_block = session.get(TimeBlock, request.generated_time_block_id)
        assert stale_block is not None
        stale_block.status = "cancelled"
        session.add(stale_block)
        session.commit()

        repaired = repair_lifting_planner_blocks(session, start=target_date, end=target_date)

        session.refresh(workout)
        request = session.get(ScheduleRequest, workout.schedule_request_id)
        assert repaired == 1
        assert request is not None
        assert request.status == "scheduled"
        assert request.generated_time_block_id is not None
        assert request.generated_time_block_id != stale_block.id
        repaired_block = session.get(TimeBlock, request.generated_time_block_id)
        assert repaired_block is not None
        assert repaired_block.status == "scheduled"
        assert repaired_block.source_type == "LiftingWorkout"
        assert repaired_block.source_id == workout.id


def test_deduplicate_lifting_blocks_keeps_completed_block_and_cancels_stale_copies() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        target_date = date(2026, 11, 3)
        template = LiftingWorkoutTemplate(name="Pull", focus="pull", active=True)
        session.add(template)
        session.commit()
        session.refresh(template)
        workout = LiftingWorkout(
            workout_template_id=template.id,
            title="Pull",
            planned_date=target_date,
            focus="pull",
            status="completed",
        )
        session.add(workout)
        session.commit()
        session.refresh(workout)
        request = ScheduleRequest(
            title="Pull",
            source_module="fitness",
            source_object_type="LiftingWorkout",
            source_object_id=workout.id,
            requested_category="fitness",
            earliest_date=target_date,
            latest_date=target_date,
            status="scheduled",
        )
        session.add(request)
        session.commit()
        session.refresh(request)
        stale_first = TimeBlock(
            title="Pull",
            category="fitness",
            date=target_date,
            day_of_week=target_date.weekday(),
            start_time=time(13, 0),
            end_time=time(14, 0),
            source_type="LiftingWorkout",
            source_id=workout.id,
            source_schedule_request_id=request.id,
            status="scheduled",
        )
        completed = TimeBlock(
            title="Pull",
            category="fitness",
            date=target_date,
            day_of_week=target_date.weekday(),
            start_time=time(13, 0),
            end_time=time(14, 0),
            source_type="LiftingWorkout",
            source_id=workout.id,
            source_schedule_request_id=request.id,
            status="completed",
        )
        stale_second = TimeBlock(
            title="Pull",
            category="fitness",
            date=target_date,
            day_of_week=target_date.weekday(),
            start_time=time(14, 0),
            end_time=time(15, 0),
            source_type="LiftingWorkout",
            source_id=workout.id,
            source_schedule_request_id=request.id,
            status="scheduled",
        )
        session.add_all([stale_first, completed, stale_second])
        session.commit()
        session.refresh(completed)
        workout.planner_time_block_id = completed.id
        workout.schedule_request_id = request.id
        request.generated_time_block_id = completed.id
        session.add(workout)
        session.add(request)
        session.commit()

        cancelled = deduplicate_lifting_workout_time_blocks(session)

        session.refresh(stale_first)
        session.refresh(completed)
        session.refresh(stale_second)
        session.refresh(workout)
        session.refresh(request)
        assert cancelled == 2
        assert stale_first.status == "cancelled"
        assert stale_second.status == "cancelled"
        assert completed.status == "completed"
        assert workout.planner_time_block_id == completed.id
        assert request.generated_time_block_id == completed.id
        assert request.status == "completed"


def test_repair_lifting_planner_blocks_materializes_missing_template_workout() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        seed_default_schedule_data(session)
        seed_default_scheduling_data(session)
        target_date = week_start_for(date.today()) + timedelta(days=3)
        template = LiftingWorkoutTemplate(name="Lower B (Deadlift)", focus="lower_b", active=True)
        session.add(template)
        session.commit()

        repaired = repair_lifting_planner_blocks(session, start=target_date, end=target_date)

        workout = session.exec(
            select(LiftingWorkout).where(
                LiftingWorkout.workout_template_id == template.id,
                LiftingWorkout.planned_date == target_date,
                LiftingWorkout.focus == "lower_b",
                LiftingWorkout.status == "scheduled",
            )
        ).one()
        assert repaired == 1
        assert workout.title == "Lower B (Deadlift)"
        assert workout.schedule_request_id is not None
        assert workout.planner_time_block_id is not None
        block = session.get(TimeBlock, workout.planner_time_block_id)
        assert block is not None
        assert block.status == "scheduled"
        assert block.source_type == "LiftingWorkout"
        assert block.source_id == workout.id


def test_materialize_missing_lifting_workouts_does_not_duplicate_active_focus_week() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        seed_default_schedule_data(session)
        seed_default_scheduling_data(session)
        target_date = week_start_for(date.today()) + timedelta(days=3)
        template = LiftingWorkoutTemplate(name="Lower B (Deadlift)", focus="lower_b", active=True)
        session.add(template)
        session.commit()
        existing = LiftingWorkout(
            workout_template_id=template.id,
            title=template.name,
            planned_date=target_date,
            focus=template.focus,
            status="scheduled",
        )
        session.add(existing)
        session.commit()

        created = materialize_missing_lifting_workouts(session, start=target_date, end=target_date)

        workouts = session.exec(
            select(LiftingWorkout).where(
                LiftingWorkout.planned_date == target_date,
                LiftingWorkout.focus == "lower_b",
            )
        ).all()
        assert created == 0
        assert len(workouts) == 1


def test_create_next_week_fitness_requests_materializes_all_powerlifting_days() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        seed_default_schedule_data(session)
        seed_default_scheduling_data(session)
        week_start = date(2026, 7, 27)
        templates = [
            LiftingWorkoutTemplate(name="Lower A (Squat)", focus="lower_a", active=True),
            LiftingWorkoutTemplate(name="Upper A (Bench + Quality Run)", focus="upper_a", active=True),
            LiftingWorkoutTemplate(name="Lower B (Deadlift)", focus="lower_b", active=True),
            LiftingWorkoutTemplate(name="Upper B (Bench Volume + Easy Run)", focus="upper_b", active=True),
        ]
        session.add_all(templates)
        session.commit()

        created = create_next_week_fitness_requests(session, week_start=week_start)
        process_pending_requests(session, start_date=week_start, end_date=week_start + timedelta(days=6))

        workouts = session.exec(
            select(LiftingWorkout)
            .where(
                LiftingWorkout.planned_date >= week_start,
                LiftingWorkout.planned_date <= week_start + timedelta(days=6),
                LiftingWorkout.status.in_(["planned", "scheduled"]),
            )
            .order_by(LiftingWorkout.planned_date)
        ).all()
        assert created == 4
        assert [(workout.planned_date, workout.title, workout.focus) for workout in workouts] == [
            (date(2026, 7, 27), "Lower A (Squat)", "lower_a"),
            (date(2026, 7, 28), "Upper A (Bench + Quality Run)", "upper_a"),
            (date(2026, 7, 30), "Lower B (Deadlift)", "lower_b"),
            (date(2026, 7, 31), "Upper B (Bench Volume + Easy Run)", "upper_b"),
        ]
        for workout in workouts:
            session.refresh(workout)
            assert workout.schedule_request_id is not None
            assert workout.planner_time_block_id is not None


def test_schedule_week_get_materializes_missing_imported_lifts(client: TestClient) -> None:
    week_start = week_start_for(date.today())
    with Session(client.app.state.test_engine) as session:
        for template in session.exec(select(LiftingWorkoutTemplate)).all():
            template.active = False
            session.add(template)
        session.add_all(
            [
                LiftingWorkoutTemplate(name="Lower A (Squat)", focus="lower_a", active=True),
                LiftingWorkoutTemplate(name="Upper A (Bench + Quality Run)", focus="upper_a", active=True),
                LiftingWorkoutTemplate(name="Lower B (Deadlift)", focus="lower_b", active=True),
                LiftingWorkoutTemplate(name="Upper B (Bench Volume + Easy Run)", focus="upper_b", active=True),
            ]
        )
        session.commit()

    response = client.get("/schedule/week", params={"week_start": week_start.isoformat()})

    assert response.status_code == 200
    blocks = [
        block
        for day in response.json()["days"]
        for block in day["time_blocks"]
        if block["source_type"] == "LiftingWorkout"
    ]
    assert [(block["date"], block["title"]) for block in blocks] == [
        ((week_start + timedelta(days=0)).isoformat(), "Lower A (Squat)"),
        ((week_start + timedelta(days=1)).isoformat(), "Upper A (Bench + Quality Run)"),
        ((week_start + timedelta(days=3)).isoformat(), "Lower B (Deadlift)"),
        ((week_start + timedelta(days=4)).isoformat(), "Upper B (Bench Volume + Easy Run)"),
    ]


def test_schedule_week_get_materializes_common_push_pull_legs_upper_split(client: TestClient) -> None:
    week_start = week_start_for(date.today())
    with Session(client.app.state.test_engine) as session:
        for template in session.exec(select(LiftingWorkoutTemplate)).all():
            template.active = False
            session.add(template)
        session.add_all(
            [
                LiftingWorkoutTemplate(name="Push", focus="push", active=True),
                LiftingWorkoutTemplate(name="Pull", focus="pull", active=True),
                LiftingWorkoutTemplate(name="Legs", focus="legs", active=True),
                LiftingWorkoutTemplate(name="Upper", focus="upper", active=True),
            ]
        )
        session.commit()

    response = client.get("/schedule/week", params={"week_start": week_start.isoformat()})

    assert response.status_code == 200
    blocks = [
        block
        for day in response.json()["days"]
        for block in day["time_blocks"]
        if block["source_type"] == "LiftingWorkout"
    ]
    assert [(block["date"], block["title"]) for block in blocks] == [
        ((week_start + timedelta(days=0)).isoformat(), "Push"),
        ((week_start + timedelta(days=1)).isoformat(), "Pull"),
        ((week_start + timedelta(days=3)).isoformat(), "Legs"),
        ((week_start + timedelta(days=4)).isoformat(), "Upper"),
    ]
