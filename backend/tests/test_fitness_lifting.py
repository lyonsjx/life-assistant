from __future__ import annotations

from collections.abc import Generator
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.database import get_session
from app.fitness.plan_import import ImportSummary, ParsedWorkoutTemplate, schedule_upcoming_workouts, strip_day_prefix
from app.main import app, seed_default_finance_import_data, seed_default_schedule_data
from app.meals.seed import seed_default_meals_data
from app.housework.seed import seed_default_housework_data
from app.fitness.seed import seed_default_fitness_data
from app.models import LiftingWorkout, LiftingWorkoutTemplate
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


def test_reschedule_cleans_up_dupes_in_target_week(client: TestClient) -> None:
    target_date = date.today() + timedelta(days=35)
    target_week = week_start_for(target_date)
    target_date = target_week
    loser_template = _create_template(client, name="Upper A", focus="upper")
    keeper_template = _create_template(client, name="Tue — Upper A", focus="upper")
    loser = _create_workout_from_template(client, template_id=loser_template["id"], planned_date=target_date, start="10:00", end="11:00")
    keeper = _create_workout_from_template(client, template_id=keeper_template["id"], planned_date=target_date + timedelta(days=1), start="12:00", end="13:00")

    response = client.post(
        f"/fitness/lifting/workouts/{keeper['id']}/reschedule",
        json={"planned_date": target_date.isoformat(), "start_time": "10:30", "end_time": "11:30"},
    )

    assert response.status_code == 200, response.text
    moved = response.json()
    assert moved["planned_date"] == target_date.isoformat()
    assert moved["title"] == "Upper A"
    workouts = client.get("/fitness/lifting/workouts").json()
    loser_after = next(workout for workout in workouts if workout["id"] == loser["id"])
    assert loser_after["status"] == "cancelled"
    assert "dedup_cleanup_2026_05" in (loser_after["notes"] or "")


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
