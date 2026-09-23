from __future__ import annotations

from collections.abc import Generator
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.database import get_session
from app.fitness.log_integrity import canonical_lifting_set_logs, duplicate_lifting_set_log_groups
from app.fitness.metrics import recalculate_weekly_metrics
from app.fitness.plan_import import import_parsed_plan, parse_workout_plan_xlsx
from app.fitness.progress import workout_summary
from app.fitness.seed import seed_default_fitness_data
from app.fitness.smoke import run_fitness_placement_smoke
from app.main import app, seed_default_finance_import_data, seed_default_schedule_data
from app.meals.seed import seed_default_meals_data
from app.housework.seed import seed_default_housework_data
from app.models import FitnessSettings, LiftingExerciseTemplate, LiftingPlanPrescription, LiftingSetLog, LiftingWorkout, LiftingWorkoutTemplate, ReviewItem, RunningWorkout, ScheduleConflict, ScheduleRequest, TimeBlock
from app.scheduling.conflict_detection import detect_schedule_conflicts
from app.scheduling.seed import seed_default_scheduling_data
from app.scheduling.time_utils import week_start_for

REFERENCE_XLSX = Path(__file__).resolve().parents[1] / "scripts" / "powerlifting_v2.0.xlsx"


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


def create_plan(client: TestClient) -> dict:
    response = client.post(
        "/fitness/plans",
        json={
            "name": "Test Hybrid",
            "plan_type": "hybrid",
            "start_date": date.today().isoformat(),
            "status": "active",
            "weekly_mileage_target": 20,
            "lifting_days_per_week": 4,
            "running_days_per_week": 4,
        },
    )
    assert response.status_code == 201
    return response.json()


def first_lifting_template(client: TestClient, *, skip_id: int | None = None) -> dict:
    templates = client.get("/fitness/lifting/templates").json()
    for template in templates:
        if template["id"] != skip_id:
            return template
    raise AssertionError("No lifting template available")


def create_adhoc_lift(client: TestClient, *, template_id: int, planned_date: date, start: str = "10:00", end: str = "11:00") -> dict:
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


def blocks_for_date(client: TestClient, target_date: date) -> list[dict]:
    start = week_start_for(target_date)
    week = client.get(f"/schedule/week?week_start={start.isoformat()}").json()
    return [block for day in week["days"] for block in day["time_blocks"] if block["date"] == target_date.isoformat()]


def test_creating_fitness_plan(client: TestClient) -> None:
    plan = create_plan(client)

    assert plan["name"] == "Test Hybrid"
    assert plan["weekly_mileage_target"] == 20


def test_fitness_settings_include_rest_timer_defaults(client: TestClient) -> None:
    response = client.get("/fitness/settings")

    assert response.status_code == 200
    payload = response.json()
    assert payload["rest_timer_enabled"] is True
    assert payload["rest_timer_audio_enabled"] is True
    assert payload["program_anchor_date"] is None

    updated = client.patch("/fitness/settings", json={"rest_timer_enabled": False, "rest_timer_audio_enabled": False, "program_anchor_date": date.today().isoformat()})

    assert updated.status_code == 200
    assert updated.json()["rest_timer_enabled"] is False
    assert updated.json()["rest_timer_audio_enabled"] is False
    assert updated.json()["program_anchor_date"] == date.today().isoformat()


def test_default_lifting_template_seed_sets_rest_defaults(client: TestClient) -> None:
    templates = client.get("/fitness/lifting/templates").json()
    lower = next(template for template in templates if "Squat" in template["name"])
    detail = client.get(f"/fitness/lifting/templates/{lower['id']}").json()

    squat = next(exercise for exercise in detail["exercises"] if exercise["exercise_name"] == "Back Squat")
    accessory = next(exercise for exercise in detail["exercises"] if exercise["exercise_name"] == "Calf Raise")
    assert squat["default_rest_seconds"] == 180
    assert accessory["default_rest_seconds"] == 90


def test_reschedule_lifting_workout_updates_triplet(client: TestClient) -> None:
    template = first_lifting_template(client)
    original_date = date.today() + timedelta(days=40)
    new_date = original_date + timedelta(days=1)
    workout = create_adhoc_lift(client, template_id=template["id"], planned_date=original_date)

    response = client.post(
        f"/fitness/lifting/workouts/{workout['id']}/reschedule",
        json={
            "planned_date": new_date.isoformat(),
            "start_time": "12:00",
            "end_time": "13:00",
            "notes_for_change": "Moved in test.",
        },
    )

    assert response.status_code == 200, response.text
    moved = response.json()
    assert moved["planned_date"] == new_date.isoformat()
    assert moved["status"] == "scheduled"
    request = client.get(f"/scheduling/requests/{moved['schedule_request_id']}").json()
    assert request["earliest_date"] == new_date.isoformat()
    assert request["latest_date"] == new_date.isoformat()
    blocks = blocks_for_date(client, new_date)
    moved_block = next(block for block in blocks if block["id"] == moved["planner_time_block_id"])
    assert moved_block["date"] == new_date.isoformat()
    assert moved_block["start_time"] == "12:00:00"
    assert moved_block["end_time"] == "13:00:00"


def test_reschedule_lifting_workout_overlap_returns_409(client: TestClient) -> None:
    first_response = client.post("/fitness/lifting/templates", json={"name": "Conflict Lower", "focus": "lower"})
    second_response = client.post("/fitness/lifting/templates", json={"name": "Conflict Upper", "focus": "upper"})
    assert first_response.status_code == 201
    assert second_response.status_code == 201
    first_template = first_response.json()
    second_template = second_response.json()
    target_date = date.today() + timedelta(days=45)
    create_adhoc_lift(client, template_id=first_template["id"], planned_date=target_date, start="10:00", end="11:00")
    workout = create_adhoc_lift(client, template_id=second_template["id"], planned_date=target_date + timedelta(days=1), start="12:00", end="13:00")

    response = client.post(
        f"/fitness/lifting/workouts/{workout['id']}/reschedule",
        json={"planned_date": target_date.isoformat(), "start_time": "10:30", "end_time": "11:30"},
    )

    assert response.status_code == 409
    assert "Time block overlaps" in response.json()["detail"]


def test_reschedule_completed_lifting_workout_rejected(client: TestClient) -> None:
    template = first_lifting_template(client)
    workout = create_adhoc_lift(client, template_id=template["id"], planned_date=date.today() + timedelta(days=50))
    completed = client.post(f"/fitness/lifting/workouts/{workout['id']}/complete")
    assert completed.status_code == 200

    response = client.post(
        f"/fitness/lifting/workouts/{workout['id']}/reschedule",
        json={"planned_date": (date.today() + timedelta(days=51)).isoformat(), "start_time": "10:00", "end_time": "11:00"},
    )

    assert response.status_code == 400
    assert "Completed workouts cannot be moved" in response.json()["detail"]


def test_adhoc_lifting_workout_from_template_creates_triplet_and_is_idempotent(client: TestClient) -> None:
    template = first_lifting_template(client)
    planned_date = date.today() + timedelta(days=55)

    first = create_adhoc_lift(client, template_id=template["id"], planned_date=planned_date, start="09:00", end="10:00")
    second = create_adhoc_lift(client, template_id=template["id"], planned_date=planned_date, start="09:00", end="10:00")

    assert second["id"] == first["id"]
    assert first["schedule_request_id"] is not None
    assert first["planner_time_block_id"] is not None
    request = client.get(f"/scheduling/requests/{first['schedule_request_id']}").json()
    blocks = blocks_for_date(client, planned_date)
    block = next(item for item in blocks if item["id"] == first["planner_time_block_id"])
    assert request["source_object_type"] == "LiftingWorkout"
    assert block["source_type"] == "LiftingWorkout"
    assert block["source_id"] == first["id"]


def test_planned_lifts_include_today_and_tomorrow(client: TestClient) -> None:
    template = first_lifting_template(client)
    today = date.today()
    tomorrow = today + timedelta(days=1)
    today_workout = create_adhoc_lift(client, template_id=template["id"], planned_date=today, start="07:00", end="08:00")
    tomorrow_workout = create_adhoc_lift(client, template_id=template["id"], planned_date=tomorrow, start="07:00", end="08:00")

    dashboard = client.get("/fitness/dashboard").json()
    workouts = client.get("/fitness/lifting/workouts").json()

    assert dashboard["next_lifting_workout"]["id"] == today_workout["id"]
    workout_ids = {workout["id"] for workout in workouts}
    assert today_workout["id"] in workout_ids
    assert tomorrow_workout["id"] in workout_ids


def test_importer_does_not_recreate_moved_workout_in_same_iso_week() -> None:
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(test_engine)
    parsed = parse_workout_plan_xlsx(REFERENCE_XLSX)
    with Session(test_engine) as session:
        seed_default_schedule_data(session)
        first = import_parsed_plan(session, parsed)
        assert first.upcoming_workouts_scheduled == 16
        workout = session.exec(
            select(LiftingWorkout)
            .where(LiftingWorkout.status.in_(["planned", "scheduled"]))
            .order_by(LiftingWorkout.planned_date)
        ).first()
        assert workout is not None
        workout.planned_date = workout.planned_date + timedelta(days=1)
        session.add(workout)
        session.commit()

        second = import_parsed_plan(session, parsed)

        assert second.upcoming_workouts_scheduled == 0


def test_lifting_workout_detail_applies_prescription_by_program_anchor_and_curve_end() -> None:
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(test_engine)
    anchor = date(2026, 1, 5)
    with Session(test_engine) as session:
        seed_default_schedule_data(session)
        seed_default_fitness_data(session)
        settings = session.exec(select(FitnessSettings)).one()
        settings.program_anchor_date = anchor
        session.add(settings)
        template = session.exec(select(LiftingWorkoutTemplate).where(LiftingWorkoutTemplate.name.contains("Squat"))).one()
        squat = session.exec(
            select(LiftingExerciseTemplate).where(
                LiftingExerciseTemplate.workout_template_id == template.id,
                LiftingExerciseTemplate.exercise_name == "Back Squat",
            )
        ).one()
        session.add(
            LiftingPlanPrescription(
                workout_template_id=template.id,
                exercise_template_id=squat.id,
                lift_name="Back Squat (3x3)",
                weight_unit="lb",
                week_loads_json={"1": 250, "7": 260, "8": 262.5},
            )
        )
        week_seven = LiftingWorkout(
            workout_template_id=template.id,
            title="Week 7 Squat",
            planned_date=anchor + timedelta(days=42),
            planned_duration_minutes=60,
            focus="strength",
            status="planned",
        )
        beyond_curve = LiftingWorkout(
            workout_template_id=template.id,
            title="Week 11 Squat",
            planned_date=anchor + timedelta(days=70),
            planned_duration_minutes=60,
            focus="strength",
            status="planned",
        )
        session.add(week_seven)
        session.add(beyond_curve)
        session.commit()
        session.refresh(week_seven)
        session.refresh(beyond_curve)
        squat_id = squat.id
        week_seven_id = week_seven.id
        beyond_curve_id = beyond_curve.id

    def get_test_session() -> Generator[Session, None, None]:
        with Session(test_engine) as session:
            yield session

    app.dependency_overrides[get_session] = get_test_session
    try:
        with TestClient(app) as test_client:
            week_seven_payload = test_client.get(f"/fitness/lifting/workouts/{week_seven_id}").json()
            beyond_payload = test_client.get(f"/fitness/lifting/workouts/{beyond_curve_id}").json()
    finally:
        app.dependency_overrides.clear()

    assert week_seven_payload["prescription_week"] == 7
    assert week_seven_payload["prescribed_weights"][str(squat_id)] == 260
    assert week_seven_payload["prescription_warnings"] == []
    assert beyond_payload["prescription_week"] == 11
    assert beyond_payload["prescribed_weights"][str(squat_id)] == 262.5
    assert "Beyond program week 8" in beyond_payload["prescription_warnings"][0]


def create_lifting_template_with_exercise(
    client: TestClient,
    *,
    template_name: str,
    focus: str,
    exercise_name: str,
    category: str,
    default_sets: int,
    default_reps: int,
    default_weight: float,
) -> tuple[dict, dict]:
    template_response = client.post("/fitness/lifting/templates", json={"name": template_name, "focus": focus})
    assert template_response.status_code == 201, template_response.text
    template = template_response.json()
    exercise_response = client.post(
        f"/fitness/lifting/templates/{template['id']}/exercises",
        json={
            "workout_template_id": template["id"],
            "exercise_name": exercise_name,
            "category": category,
            "default_sets": default_sets,
            "default_reps": default_reps,
            "default_weight": default_weight,
            "default_weight_unit": "lb",
            "sequence_order": 1,
        },
    )
    assert exercise_response.status_code == 201, exercise_response.text
    return template, exercise_response.json()


def create_completed_lift_with_sets(
    client: TestClient,
    *,
    template: dict,
    exercise_name: str,
    planned_date: date,
    reps_by_set: list[int],
    weight: float,
) -> dict:
    workout = client.post(
        "/fitness/lifting/workouts",
        json={
            "workout_template_id": template["id"],
            "title": template["name"],
            "planned_date": planned_date.isoformat(),
            "planned_duration_minutes": 60,
            "focus": template["focus"],
            "status": "completed",
        },
    ).json()
    for index, reps in enumerate(reps_by_set, start=1):
        response = client.post(
            "/fitness/lifting/logs",
            json={
                "lifting_workout_id": workout["id"],
                "exercise_name": exercise_name,
                "set_number": index,
                "reps": reps,
                "weight": weight,
                "weight_unit": "lb",
                "completed": True,
            },
        )
        assert response.status_code == 201, response.text
    return workout


def create_future_lift_for_template(client: TestClient, *, template: dict, planned_date: date) -> dict:
    response = client.post(
        "/fitness/lifting/workouts",
        json={
            "workout_template_id": template["id"],
            "title": template["name"],
            "planned_date": planned_date.isoformat(),
            "planned_duration_minutes": 60,
            "focus": template["focus"],
            "status": "draft",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_lifting_workout_detail_auto_progresses_after_completed_target_sets(client: TestClient) -> None:
    template, exercise = create_lifting_template_with_exercise(
        client,
        template_name="Auto Progress Lower",
        focus="lower",
        exercise_name="Auto Progress Back Squat",
        category="compound",
        default_sets=3,
        default_reps=3,
        default_weight=250,
    )
    future_date = date.today() + timedelta(days=70)
    create_completed_lift_with_sets(
        client,
        template=template,
        exercise_name=exercise["exercise_name"],
        planned_date=future_date - timedelta(days=7),
        reps_by_set=[3, 3, 3],
        weight=250,
    )
    future = create_future_lift_for_template(client, template=template, planned_date=future_date)

    payload = client.get(f"/fitness/lifting/workouts/{future['id']}").json()

    assert payload["prescribed_weights"][str(exercise["id"])] == 255
    suggestion = payload["progression_suggestions"][str(exercise["id"])]
    assert suggestion["source"] == "auto_progression"
    assert suggestion["decision"] == "increase"
    assert suggestion["previous_weight"] == 250
    assert "Completed 3x3" in suggestion["reason"]


def test_lifting_workout_detail_holds_after_partial_target_volume(client: TestClient) -> None:
    template, exercise = create_lifting_template_with_exercise(
        client,
        template_name="Auto Progress Upper Hold",
        focus="upper",
        exercise_name="Auto Progress Bench Press",
        category="compound",
        default_sets=3,
        default_reps=5,
        default_weight=135,
    )
    future_date = date.today() + timedelta(days=77)
    create_completed_lift_with_sets(
        client,
        template=template,
        exercise_name=exercise["exercise_name"],
        planned_date=future_date - timedelta(days=7),
        reps_by_set=[5, 5, 3],
        weight=135,
    )
    future = create_future_lift_for_template(client, template=template, planned_date=future_date)

    payload = client.get(f"/fitness/lifting/workouts/{future['id']}").json()

    assert payload["prescribed_weights"][str(exercise["id"])] == 135
    suggestion = payload["progression_suggestions"][str(exercise["id"])]
    assert suggestion["decision"] == "hold"
    assert suggestion["increment_lbs"] == 2.5


def test_lifting_workout_detail_backs_off_after_low_target_volume(client: TestClient) -> None:
    template, exercise = create_lifting_template_with_exercise(
        client,
        template_name="Auto Progress Upper Backoff",
        focus="upper",
        exercise_name="Auto Progress Overhead Press",
        category="compound",
        default_sets=3,
        default_reps=5,
        default_weight=95,
    )
    future_date = date.today() + timedelta(days=84)
    create_completed_lift_with_sets(
        client,
        template=template,
        exercise_name=exercise["exercise_name"],
        planned_date=future_date - timedelta(days=7),
        reps_by_set=[5, 2, 2],
        weight=95,
    )
    future = create_future_lift_for_template(client, template=template, planned_date=future_date)

    payload = client.get(f"/fitness/lifting/workouts/{future['id']}").json()

    assert payload["prescribed_weights"][str(exercise["id"])] == 92.5
    suggestion = payload["progression_suggestions"][str(exercise["id"])]
    assert suggestion["decision"] == "decrease"
    assert "target volume" in suggestion["reason"]


def test_generating_default_hybrid_plan(client: TestClient) -> None:
    response = client.post("/fitness/plans/generate-default-hybrid", json={"week_start_date": date.today().isoformat()})

    assert response.status_code == 201
    plan = response.json()
    runs = client.get("/fitness/running/workouts").json()
    lifts = client.get("/fitness/lifting/workouts").json()
    week = client.get(f"/schedule/week?week_start={plan['start_date']}").json()
    planner_workouts = [block for day in week["days"] for block in day["time_blocks"] if block["category"] == "fitness"]
    assert plan["status"] == "active"
    assert len([run for run in runs if run["fitness_plan_id"] == plan["id"]]) == 4
    assert len([lift for lift in lifts if lift["fitness_plan_id"] == plan["id"]]) == 4
    assert planner_workouts
    assert all(workout["schedule_request_id"] is not None for workout in runs + lifts if workout["fitness_plan_id"] == plan["id"])


def test_fitness_demo_workout_seed_is_local_and_idempotent(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "local")

    first = client.post("/fitness/demo-data/workout")
    second = client.post("/fitness/demo-data/workout")

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    assert first.json()["title"].startswith("[Demo]")
    workouts = client.get("/fitness/running/workouts").json()
    demo_workouts = [workout for workout in workouts if workout["title"] == first.json()["title"]]
    assert len(demo_workouts) == 1
    assert demo_workouts[0]["status"] == "planned"


def test_fitness_demo_workout_rejected_in_production(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("AUTH_REQUIRED", "false")

    response = client.post("/fitness/demo-data/workout")

    assert response.status_code == 403


def test_fitness_placement_smoke_valid_chain_returns_ok() -> None:
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(test_engine)
    start = week_start_for(date.today())
    with Session(test_engine) as session:
        block = TimeBlock(
            title="Smoke Run",
            category="fitness",
            date=start,
            day_of_week=start.weekday(),
            start_time=time(6, 0),
            end_time=time(6, 40),
            estimated_minutes=40,
            priority="medium",
            rigidity="flexible",
            recurrence="none",
            status="scheduled",
        )
        session.add(block)
        session.commit()
        session.refresh(block)
        request = ScheduleRequest(
            title="Smoke Run",
            source_module="fitness",
            source_object_type="RunningWorkout",
            source_object_id=1,
            requested_category="fitness",
            estimated_minutes=40,
            status="scheduled",
            generated_time_block_id=block.id,
        )
        workout = RunningWorkout(
            id=1,
            title="Smoke Run",
            workout_type="easy",
            planned_date=start,
            planned_duration_minutes=40,
            planned_intensity="easy",
            status="scheduled",
            schedule_request_id=None,
            planner_time_block_id=block.id,
        )
        session.add(request)
        session.add(workout)
        session.commit()
        request.source_object_id = workout.id
        workout.schedule_request_id = request.id
        session.add(request)
        session.add(workout)
        session.commit()

        result = run_fitness_placement_smoke(session)

        assert result.status == "ok"
        assert result.planned_workouts_count == 1
        assert result.schedule_requests_count == 1
        assert result.time_blocks_count == 1


def test_fitness_placement_smoke_warns_for_missing_schedule_request() -> None:
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(test_engine)
    start = week_start_for(date.today())
    with Session(test_engine) as session:
        session.add(
            RunningWorkout(
                title="Unschedule Me",
                workout_type="easy",
                planned_date=start,
                planned_duration_minutes=40,
                planned_intensity="easy",
                status="planned",
            )
        )
        session.commit()

        result = run_fitness_placement_smoke(session, create_reviews=True)

        assert result.status == "warning"
        assert "no ScheduleRequest" in result.warnings[0]
        assert session.exec(select(ReviewItem).where(ReviewItem.source_object_type == "fitness_placement_smoke")).first() is not None


def test_fitness_placement_smoke_endpoint_does_not_create_duplicate_workouts(client: TestClient) -> None:
    before = len(client.get("/fitness/running/workouts").json()) + len(client.get("/fitness/lifting/workouts").json())

    response = client.post("/fitness/smoke/placement/run")
    after = len(client.get("/fitness/running/workouts").json()) + len(client.get("/fitness/lifting/workouts").json())

    assert response.status_code == 200
    assert after == before


def test_creating_running_workout(client: TestClient) -> None:
    response = client.post(
        "/fitness/running/workouts",
        json={
            "fitness_plan_id": None,
            "title": "Easy Run",
            "workout_type": "easy",
            "planned_date": date.today().isoformat(),
            "planned_distance": 4,
            "planned_distance_unit": "mi",
            "planned_duration_minutes": 40,
            "planned_intensity": "easy",
            "status": "planned",
        },
    )

    assert response.status_code == 201
    assert response.json()["title"] == "Easy Run"
    assert response.json()["schedule_request_id"] is not None


def test_creating_running_workout_places_time_block(client: TestClient) -> None:
    target = date.today()
    response = client.post(
        "/fitness/running/workouts",
        json={
            "fitness_plan_id": None,
            "title": "Planner Easy Run",
            "workout_type": "easy",
            "planned_date": target.isoformat(),
            "planned_distance": 4,
            "planned_distance_unit": "mi",
            "planned_duration_minutes": 40,
            "planned_intensity": "easy",
            "status": "planned",
        },
    )

    assert response.status_code == 201
    workout = response.json()
    week = client.get(f"/schedule/week?week_start={target.isoformat()}").json()
    matching_blocks = [block for day in week["days"] for block in day["time_blocks"] if block["source_schedule_request_id"] == workout["schedule_request_id"]]
    assert matching_blocks
    assert matching_blocks[0]["category"] == "fitness"


def test_creating_lifting_workout_from_template(client: TestClient) -> None:
    template = client.get("/fitness/lifting/templates").json()[0]
    response = client.post(
        "/fitness/lifting/workouts",
        json={
            "fitness_plan_id": None,
            "workout_template_id": template["id"],
            "title": template["name"],
            "planned_date": date.today().isoformat(),
            "planned_duration_minutes": 60,
            "focus": template["focus"],
            "status": "planned",
        },
    )

    assert response.status_code == 201
    assert response.json()["workout_template_id"] == template["id"]
    assert response.json()["schedule_request_id"] is not None


def test_scheduling_run_creates_schedule_request(client: TestClient) -> None:
    run = client.post(
        "/fitness/running/workouts",
        json={
            "title": "Quality Run",
            "workout_type": "tempo",
            "planned_date": date.today().isoformat(),
            "planned_distance": 5,
            "planned_distance_unit": "mi",
            "planned_duration_minutes": 50,
            "planned_intensity": "hard",
            "status": "planned",
        },
    ).json()

    request = client.post(f"/fitness/running/workouts/{run['id']}/request-schedule")

    assert request.status_code == 200
    payload = request.json()
    assert payload["source_module"] == "fitness"
    assert payload["source_object_type"] == "RunningWorkout"
    assert payload["requested_category"] == "fitness"


def test_scheduling_lift_creates_schedule_request(client: TestClient) -> None:
    lift = client.post(
        "/fitness/lifting/workouts",
        json={"title": "Lower A - Squat", "planned_date": date.today().isoformat(), "planned_duration_minutes": 60, "focus": "lower", "status": "planned"},
    ).json()

    request = client.post(f"/fitness/lifting/workouts/{lift['id']}/request-schedule")

    assert request.status_code == 200
    assert request.json()["source_object_type"] == "LiftingWorkout"


def test_logging_run_completes_linked_workout(client: TestClient) -> None:
    run = client.post(
        "/fitness/running/workouts",
        json={"title": "Manual Easy Run", "workout_type": "easy", "planned_date": date.today().isoformat(), "planned_distance": 3, "planned_distance_unit": "mi", "planned_duration_minutes": 30, "planned_intensity": "easy", "status": "planned"},
    ).json()
    log = client.post(
        "/fitness/running/logs",
        json={"running_workout_id": run["id"], "date": date.today().isoformat(), "distance": 3, "distance_unit": "mi", "duration_minutes": 30, "source": "manual"},
    )

    assert log.status_code == 201
    updated = client.get(f"/fitness/running/workouts/{run['id']}").json()
    assert updated["status"] == "completed"


def test_logging_lift_sets_and_completing_workout(client: TestClient) -> None:
    lift = client.post(
        "/fitness/lifting/workouts",
        json={"title": "Upper A", "planned_date": date.today().isoformat(), "planned_duration_minutes": 60, "focus": "upper", "status": "planned"},
    ).json()
    log = client.post(
        "/fitness/lifting/logs",
        json={"lifting_workout_id": lift["id"], "exercise_name": "Bench Press", "set_number": 1, "reps": 5, "weight": 135, "weight_unit": "lb", "completed": True},
    )
    completed = client.post(f"/fitness/lifting/workouts/{lift['id']}/complete")

    assert log.status_code == 201
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"


def test_lifting_set_log_retry_is_idempotent_and_preserves_first_values(client: TestClient) -> None:
    lift = client.post(
        "/fitness/lifting/workouts",
        json={"title": "Retry-safe Upper", "planned_date": date.today().isoformat(), "planned_duration_minutes": 60, "focus": "upper", "status": "planned"},
    ).json()
    payload = {
        "lifting_workout_id": lift["id"],
        "exercise_name": "Bench Press",
        "set_number": 1,
        "reps": 5,
        "weight": 145,
        "weight_unit": "lb",
        "completed": True,
    }

    first = client.post("/fitness/lifting/logs", json=payload)
    retry = client.post("/fitness/lifting/logs", json={**payload, "weight": 135, "reps": 8})
    logs = client.get(f"/fitness/lifting/logs?lifting_workout_id={lift['id']}")

    assert first.status_code == 201
    assert retry.status_code == 200
    assert retry.json()["id"] == first.json()["id"]
    assert retry.json()["weight"] == 145
    assert retry.json()["reps"] == 5
    assert len(logs.json()) == 1


def test_canonical_lifting_logs_keep_first_retry_and_report_duplicates() -> None:
    first = LiftingSetLog(
        id=1,
        lifting_workout_id=44,
        exercise_name="Back Squat",
        set_number=1,
        reps=5,
        weight=225,
        created_at=datetime(2026, 9, 23, 15, 0, tzinfo=timezone.utc),
    )
    retry = LiftingSetLog(
        id=2,
        lifting_workout_id=44,
        exercise_name=" back squat ",
        set_number=1,
        reps=8,
        weight=205,
        created_at=datetime(2026, 9, 23, 15, 5, tzinfo=timezone.utc),
    )
    distinct = LiftingSetLog(
        id=3,
        lifting_workout_id=44,
        exercise_name="Back Squat",
        set_number=2,
        reps=5,
        weight=225,
        created_at=datetime(2026, 9, 23, 15, 6, tzinfo=timezone.utc),
    )

    assert [log.id for log in canonical_lifting_set_logs([retry, distinct, first])] == [1, 3]
    duplicate_groups = duplicate_lifting_set_log_groups([retry, distinct, first])
    assert len(duplicate_groups) == 1
    assert duplicate_groups[0].canonical_log.id == first.id
    assert [log.id for log in duplicate_groups[0].duplicate_logs] == [retry.id]


def test_lifting_metrics_and_summary_ignore_historical_retry_duplicates() -> None:
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        workout = LiftingWorkout(
            title="Completed Legs",
            planned_date=date.today(),
            planned_duration_minutes=60,
            focus="lower",
            status="completed",
            updated_at=datetime(2026, 9, 23, 16, 0, tzinfo=timezone.utc),
        )
        session.add(workout)
        session.commit()
        session.refresh(workout)
        assert workout.id is not None
        session.add_all(
            [
                LiftingSetLog(
                    lifting_workout_id=workout.id,
                    exercise_name="Back Squat",
                    set_number=1,
                    reps=5,
                    weight=225,
                    created_at=datetime(2026, 9, 23, 15, 0, tzinfo=timezone.utc),
                ),
                LiftingSetLog(
                    lifting_workout_id=workout.id,
                    exercise_name="Back Squat",
                    set_number=1,
                    reps=8,
                    weight=205,
                    created_at=datetime(2026, 9, 23, 15, 5, tzinfo=timezone.utc),
                ),
                LiftingSetLog(
                    lifting_workout_id=workout.id,
                    exercise_name="Back Squat",
                    set_number=2,
                    reps=5,
                    weight=225,
                    created_at=datetime(2026, 9, 23, 15, 6, tzinfo=timezone.utc),
                ),
            ]
        )
        session.commit()

        metrics = recalculate_weekly_metrics(session, date.today())
        summary = workout_summary(session, workout.id)

    assert metrics.total_lifting_volume == 2250
    assert summary.set_count == 2
    assert summary.total_tonnage == 2250


def test_lifting_logs_can_filter_to_one_workout(client: TestClient) -> None:
    first = client.post(
        "/fitness/lifting/workouts",
        json={"title": "Upper A", "planned_date": date.today().isoformat(), "planned_duration_minutes": 60, "focus": "upper", "status": "planned"},
    ).json()
    second = client.post(
        "/fitness/lifting/workouts",
        json={"title": "Lower A", "planned_date": date.today().isoformat(), "planned_duration_minutes": 60, "focus": "lower", "status": "planned"},
    ).json()
    first_log = client.post(
        "/fitness/lifting/logs",
        json={"lifting_workout_id": first["id"], "exercise_name": "Bench Press", "set_number": 1, "reps": 5, "weight": 135, "weight_unit": "lb", "completed": True},
    )
    second_log = client.post(
        "/fitness/lifting/logs",
        json={"lifting_workout_id": second["id"], "exercise_name": "Back Squat", "set_number": 1, "reps": 5, "weight": 225, "weight_unit": "lb", "completed": True},
    )

    response = client.get(f"/fitness/lifting/logs?lifting_workout_id={first['id']}")

    assert first_log.status_code == 201
    assert second_log.status_code == 201
    assert response.status_code == 200
    assert [log["lifting_workout_id"] for log in response.json()] == [first["id"]]


def test_lifting_workout_summary_volume_top_sets_and_pr_detection(client: TestClient) -> None:
    previous = client.post(
        "/fitness/lifting/workouts",
        json={"title": "Previous Lower", "planned_date": (date.today() - timedelta(days=7)).isoformat(), "planned_duration_minutes": 60, "focus": "lower", "status": "completed"},
    ).json()
    client.post("/fitness/lifting/logs", json={"lifting_workout_id": previous["id"], "exercise_name": "Back Squat", "set_number": 1, "reps": 5, "weight": 225, "weight_unit": "lb", "completed": True})
    client.post("/fitness/lifting/logs", json={"lifting_workout_id": previous["id"], "exercise_name": "RDL", "set_number": 1, "reps": 6, "weight": 185, "weight_unit": "lb", "completed": True})

    template = client.get("/fitness/lifting/templates").json()[0]
    current = client.post(
        "/fitness/lifting/workouts",
        json={"title": "Current Lower", "workout_template_id": template["id"], "planned_date": date.today().isoformat(), "planned_duration_minutes": 60, "focus": "lower", "status": "planned"},
    ).json()
    client.post("/fitness/lifting/logs", json={"lifting_workout_id": current["id"], "exercise_name": "Back Squat", "set_number": 1, "reps": 3, "weight": 235, "weight_unit": "lb", "completed": True})
    client.post("/fitness/lifting/logs", json={"lifting_workout_id": current["id"], "exercise_name": "Back Squat", "set_number": 2, "reps": 3, "weight": 245, "weight_unit": "lb", "completed": True})
    client.post("/fitness/lifting/logs", json={"lifting_workout_id": current["id"], "exercise_name": "Romanian Deadlift", "set_number": 1, "reps": 8, "weight": 155, "weight_unit": "lb", "completed": True})
    client.post(f"/fitness/lifting/workouts/{current['id']}/complete")

    response = client.get(f"/fitness/lifting/workouts/{current['id']}/summary")

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_volume"] == 235 * 3 + 245 * 3 + 155 * 8
    assert payload["set_count"] == 3
    assert payload["exercise_count"] == 2
    assert payload["top_sets"][0] == {"exercise_name": "Back Squat", "reps": 3, "weight": 245.0, "weight_unit": "lb"}
    assert "Back Squat" in payload["pr_hits"]
    assert payload["elapsed_seconds"] >= 0


def test_lifting_progress_groups_top_sets_by_week(client: TestClient) -> None:
    start = week_start_for(date.today())
    older = start - timedelta(days=14)
    latest = start - timedelta(days=7)
    old_workout = client.post(
        "/fitness/lifting/workouts",
        json={"title": "Old Squat", "planned_date": older.isoformat(), "planned_duration_minutes": 60, "focus": "lower", "status": "completed"},
    ).json()
    new_workout = client.post(
        "/fitness/lifting/workouts",
        json={"title": "New Squat", "planned_date": latest.isoformat(), "planned_duration_minutes": 60, "focus": "lower", "status": "completed"},
    ).json()
    client.post("/fitness/lifting/logs", json={"lifting_workout_id": old_workout["id"], "exercise_name": "Back Squat", "set_number": 1, "reps": 5, "weight": 225, "weight_unit": "lb", "completed": True})
    client.post("/fitness/lifting/logs", json={"lifting_workout_id": old_workout["id"], "exercise_name": "Back Squat", "set_number": 2, "reps": 3, "weight": 235, "weight_unit": "lb", "completed": True})
    client.post("/fitness/lifting/logs", json={"lifting_workout_id": new_workout["id"], "exercise_name": "Back Squat", "set_number": 1, "reps": 4, "weight": 245, "weight_unit": "lb", "completed": True})

    response = client.get("/fitness/lifting/progress?weeks=4&exercises=Back%20Squat")

    assert response.status_code == 200
    payload = response.json()
    assert payload[0]["exercise_name"] == "Back Squat"
    weekly = {item["week_start"]: item for item in payload[0]["weekly"]}
    assert weekly[older.isoformat()]["top_weight"] == 235.0
    assert weekly[older.isoformat()]["top_reps"] == 3
    assert weekly[latest.isoformat()]["top_weight"] == 245.0
    assert weekly[latest.isoformat()]["top_reps"] == 4


def test_calculating_weekly_mileage(client: TestClient) -> None:
    client.post("/fitness/running/logs", json={"date": date.today().isoformat(), "distance": 5, "distance_unit": "mi", "duration_minutes": 45, "source": "manual"})
    client.post("/fitness/running/logs", json={"date": date.today().isoformat(), "distance": 5, "distance_unit": "km", "duration_minutes": 30, "source": "manual"})

    metrics = client.get(f"/fitness/metrics/week?week_start={date.today().isoformat()}").json()

    assert metrics["total_running_distance"] == pytest.approx(8.11, abs=0.01)


def test_calculating_lifting_volume_where_possible(client: TestClient) -> None:
    lift = client.post(
        "/fitness/lifting/workouts",
        json={"title": "Volume Lift", "planned_date": date.today().isoformat(), "planned_duration_minutes": 60, "focus": "upper", "status": "completed"},
    ).json()
    client.post("/fitness/lifting/logs", json={"lifting_workout_id": lift["id"], "exercise_name": "Row", "set_number": 1, "reps": 10, "weight": 100, "weight_unit": "lb", "completed": True})
    client.post("/fitness/lifting/logs", json={"lifting_workout_id": lift["id"], "exercise_name": "Carry", "set_number": 1, "duration_seconds": 45, "completed": True})

    metrics = client.post(f"/fitness/metrics/recalculate?week_start={date.today().isoformat()}").json()

    assert metrics["total_lifting_volume"] == 1000


def test_detecting_hard_workout_conflicts(client: TestClient) -> None:
    start = date.today() - timedelta(days=date.today().weekday())
    client.patch("/fitness/settings", json={"max_hard_workouts_per_week": 1})
    client.post("/fitness/running/workouts", json={"title": "Tempo", "workout_type": "tempo", "planned_date": start.isoformat(), "planned_distance": 5, "planned_distance_unit": "mi", "planned_duration_minutes": 50, "planned_intensity": "hard", "status": "planned"})
    client.post("/fitness/lifting/workouts", json={"title": "Lower A", "planned_date": start.isoformat(), "planned_duration_minutes": 60, "focus": "lower", "status": "planned"})

    conflicts = client.post(
        "/scheduling/conflicts/detect",
        params={"start_date": start.isoformat(), "end_date": (start + timedelta(days=6)).isoformat()},
    ).json()

    assert any("hard workout load" in conflict["title"].lower() for conflict in conflicts)
    assert any("hard run and lower-body lift" in conflict["title"].lower() for conflict in conflicts)


def test_detecting_long_run_near_lower_body_lift(client: TestClient) -> None:
    start = date.today() - timedelta(days=date.today().weekday())
    client.post("/fitness/running/workouts", json={"title": "Long Run", "workout_type": "long_run", "planned_date": (start + timedelta(days=5)).isoformat(), "planned_distance": 8, "planned_distance_unit": "mi", "planned_duration_minutes": 80, "planned_intensity": "moderate", "status": "planned"})
    client.post("/fitness/lifting/workouts", json={"title": "Lower B", "planned_date": (start + timedelta(days=4)).isoformat(), "planned_duration_minutes": 60, "focus": "lower", "status": "planned"})

    conflicts = client.post(
        "/scheduling/conflicts/detect",
        params={"start_date": start.isoformat(), "end_date": (start + timedelta(days=6)).isoformat()},
    ).json()

    assert any("long run is close" in conflict["title"].lower() for conflict in conflicts)


def test_weekly_review_includes_fitness_metrics(client: TestClient) -> None:
    start = date.today() - timedelta(days=date.today().weekday())
    client.post("/fitness/running/logs", json={"date": start.isoformat(), "distance": 4, "distance_unit": "mi", "duration_minutes": 40, "source": "manual"})

    response = client.get(f"/dashboard/weekly-review?week_start={start.isoformat()}")

    assert response.status_code == 200
    summary = response.json()["fitness_summary"]
    assert summary["total_mileage"] == 4


def test_today_dashboard_includes_today_fitness_items(client: TestClient) -> None:
    client.post("/fitness/running/workouts", json={"title": "Today Run", "workout_type": "easy", "planned_date": date.today().isoformat(), "planned_distance": 3, "planned_distance_unit": "mi", "planned_duration_minutes": 30, "planned_intensity": "easy", "status": "planned"})

    response = client.get(f"/dashboard/today?date={date.today().isoformat()}")

    assert response.status_code == 200
    assert any(item["title"] == "Today Run" for item in response.json()["fitness_today"])


def test_google_calendar_sync_eligibility_for_fitness_time_blocks(client: TestClient) -> None:
    run = client.post(
        "/fitness/running/workouts",
        json={"title": "Calendar Run", "workout_type": "easy", "planned_date": date.today().isoformat(), "planned_distance": 4, "planned_distance_unit": "mi", "planned_duration_minutes": 40, "planned_intensity": "easy", "status": "planned"},
    ).json()
    client.post(f"/fitness/running/workouts/{run['id']}/request-schedule")
    client.post("/scheduling/requests/process-pending")
    week = client.get(f"/schedule/week?week_start={date.today().isoformat()}").json()
    blocks = [block for day in week["days"] for block in day["time_blocks"] if block["category"] == "fitness"]

    assert blocks
    assert blocks[0]["sync_to_google_calendar"] is True


def test_process_pending_can_place_future_fitness_workout_in_requested_range(client: TestClient) -> None:
    target = date.today() + timedelta(days=21)
    run = client.post(
        "/fitness/running/workouts",
        json={
            "title": "Future Quality Run",
            "workout_type": "tempo",
            "planned_date": target.isoformat(),
            "planned_distance": 5,
            "planned_distance_unit": "mi",
            "planned_duration_minutes": 50,
            "planned_intensity": "hard",
            "status": "planned",
        },
    ).json()

    client.post(f"/fitness/running/workouts/{run['id']}/request-schedule")
    response = client.post(f"/scheduling/requests/process-pending?start_date={target.isoformat()}&end_date={target.isoformat()}")

    assert response.status_code == 200
    week = client.get(f"/schedule/week?week_start={target.isoformat()}").json()
    blocks = [block for day in week["days"] for block in day["time_blocks"]]
    assert any(block["title"] == "Future Quality Run" and block["category"] == "fitness" for block in blocks)
