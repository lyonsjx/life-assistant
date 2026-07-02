from __future__ import annotations

from collections.abc import Generator
from datetime import date, timedelta
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.core.feature_flags import seed_default_feature_flags
from app.database import get_session
from app.fitness.garmin.client import set_garmin_client_factory
from app.fitness.seed import seed_default_fitness_data
from app.main import app, seed_default_finance_import_data, seed_default_schedule_data
from app.meals.seed import seed_default_meals_data
from app.housework.seed import seed_default_housework_data
from app.models import FeatureFlag
from app.scheduling.seed import seed_default_scheduling_data


class MockGarminClient:
    def login(self) -> None:
        return None

    def dump_session(self) -> dict:
        return {"mock": "session"}

    def get_activities_by_date(self, start: str, end: str) -> list[dict]:
        today = date.today().isoformat()
        return [
            {
                "activityId": "run-1",
                "activityType": {"typeKey": "running"},
                "activityName": "Morning Run",
                "startTimeLocal": f"{today}T08:00:00",
                "duration": 1800,
                "distance": 4828.032,
                "averageHR": 145,
                "maxHR": 172,
                "calories": 320,
                "averageRunningCadenceInStepsPerMinute": 170,
                "trainingEffect": 3.1,
                "vO2MaxValue": 50,
            },
            {
                "activityId": "ride-1",
                "activityType": {"typeKey": "cycling"},
                "activityName": "Easy Ride",
                "startTimeLocal": f"{today}T18:00:00",
                "duration": 2400,
                "distance": 10000,
            },
        ]

    def get_steps_data(self, target: str) -> dict:
        return {"totalSteps": 10000, "stepGoal": 8000, "activeKilocalories": 400}

    def get_user_summary(self, target: str) -> dict:
        return {"totalSteps": 10000, "stepGoal": 8000, "restingHeartRate": 48, "averageStressLevel": 22}

    def get_sleep_data(self, target: str) -> dict:
        return {"dailySleepDTO": {"sleepTimeSeconds": 27000, "sleepScores": {"overall": {"value": 82}}, "deepSleepSeconds": 5400}}

    def get_training_readiness(self, target: str) -> dict:
        return {"trainingReadinessScore": 35, "hrvStatus": "low", "recoveryTimeHours": 12}

    def get_hrv_data(self, target: str) -> dict:
        return {"lastNightAvg": 54, "weeklyAvg": 58, "status": "balanced"}

    def get_body_battery(self, target: str) -> list[dict]:
        return [{"bodyBatteryValue": 30}, {"bodyBatteryValue": 76}]

    def get_stress_data(self, target: str) -> dict:
        return {"avgStressLevel": 25, "maxStressLevel": 70}

    def get_body_composition(self, target: str) -> dict:
        return {"weight": 180, "bodyFat": 15, "bmi": 24}

    def get_devices(self) -> list[dict]:
        return [{"deviceId": "watch-1", "displayName": "Forerunner", "deviceType": "watch"}]

    def get_vo2max(self, start: str, end: str) -> list[dict]:
        return [{"calendarDate": date.today().isoformat(), "vo2Max": 51, "sport": "running"}]


class MissingMetricsClient(MockGarminClient):
    def get_steps_data(self, target: str) -> dict:
        return {}

    def get_user_summary(self, target: str) -> dict:
        return {}

    def get_vo2max(self, start: str, end: str) -> list[dict]:
        return []

    def get_activities_by_date(self, start: str, end: str) -> list[dict]:
        return []


class BucketStepsClient(MockGarminClient):
    def get_steps_data(self, target: str) -> list[dict]:
        return [
            {"startGMT": f"{target} 04:00:00", "endGMT": f"{target} 04:15:00", "steps": 49},
            {"startGMT": f"{target} 04:15:00", "endGMT": f"{target} 04:30:00", "steps": 134},
            {"startGMT": f"{target} 04:30:00", "endGMT": f"{target} 04:45:00", "steps": 6510},
        ]

    def get_user_summary(self, target: str) -> dict:
        return {}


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
        seed_default_feature_flags(session)
        flag = session.exec(select(FeatureFlag).where(FeatureFlag.key == "garmin_connect_import_enabled")).first()
        assert flag is not None
        flag.enabled = True
        session.add(flag)
        session.commit()

    def get_test_session() -> Generator[Session, None, None]:
        with Session(test_engine) as session:
            yield session

    app.dependency_overrides[get_session] = get_test_session
    set_garmin_client_factory(lambda **_: MockGarminClient())
    with TestClient(app) as test_client:
        yield test_client
    set_garmin_client_factory(None)
    app.dependency_overrides.clear()


def test_garmin_connection_status(client: TestClient) -> None:
    response = client.get("/fitness/garmin/status")

    assert response.status_code == 200
    assert response.json()["feature_enabled"] is True


def test_garmin_connect_stores_encrypted_credentials_and_sync_reuses_them(client: TestClient) -> None:
    auth_calls: list[tuple[str | None, str | None]] = []

    def factory(**kwargs):
        auth_calls.append((kwargs.get("email"), kwargs.get("password")))
        return MockGarminClient()

    set_garmin_client_factory(factory)

    connect_response = client.post("/fitness/garmin/connect", json={"email": "test@example.com", "password": "secret", "store_session": True})
    assert connect_response.status_code == 200
    payload = connect_response.json()
    assert payload["auth_storage_mode"] == "encrypted_credentials"
    assert "encrypted_password" not in payload

    sync_response = client.post("/fitness/garmin/sync", json={})

    assert sync_response.status_code == 200
    assert auth_calls[0] == ("test@example.com", "secret")
    assert auth_calls[-1] == ("test@example.com", "secret")
    audit_payload = json.dumps(client.get("/core/audit-log").json())
    assert "secret" not in audit_payload
    assert "encrypted_password" not in audit_payload


def test_sync_all_creates_sync_run_and_imports_core_metrics(client: TestClient) -> None:
    response = client.post("/fitness/garmin/sync", json={"email": "test@example.com", "password": "secret"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["sync_type"] == "all"
    assert payload["status"] == "completed"
    assert payload["activities_imported"] == 2
    assert payload["step_days_imported"] >= 1
    assert payload["vo2max_records_imported"] >= 1


def test_duplicate_activities_skipped(client: TestClient) -> None:
    first = client.post("/fitness/garmin/sync/activities", json={"email": "test@example.com", "password": "secret"}).json()
    second = client.post("/fitness/garmin/sync/activities", json={"email": "test@example.com", "password": "secret"}).json()

    assert first["activities_imported"] == 2
    assert second["activities_imported"] == 0


def test_running_activity_creates_run_log(client: TestClient) -> None:
    client.post("/fitness/garmin/sync/activities", json={"email": "test@example.com", "password": "secret"})

    logs = client.get("/fitness/running/logs").json()
    assert any(log["source"] == "garmin" and log["garmin_activity_id"] == "run-1" for log in logs)


def test_running_activity_matches_planned_workout(client: TestClient) -> None:
    client.post(
        "/fitness/running/workouts",
        json={
            "title": "Planned Garmin Run",
            "workout_type": "easy",
            "planned_date": date.today().isoformat(),
            "planned_distance": 3,
            "planned_distance_unit": "mi",
            "planned_duration_minutes": 30,
            "planned_intensity": "easy",
            "status": "planned",
        },
    )

    client.post("/fitness/garmin/sync/activities", json={"email": "test@example.com", "password": "secret"})

    workouts = client.get("/fitness/running/workouts").json()
    assert any(workout["title"] == "Planned Garmin Run" and workout["status"] == "completed" for workout in workouts)


def test_daily_steps_imported_and_deduped(client: TestClient) -> None:
    client.post("/fitness/garmin/sync/daily-steps", json={"email": "test@example.com", "password": "secret"})
    client.post("/fitness/garmin/sync/daily-steps", json={"email": "test@example.com", "password": "secret"})

    steps = client.get("/fitness/garmin/daily-steps").json()
    today_rows = [row for row in steps if row["date"] == date.today().isoformat()]
    assert len(today_rows) == 1
    assert today_rows[0]["steps"] == 10000
    assert today_rows[0]["step_goal_percent"] == 125


def test_daily_steps_bucket_list_is_summed(client: TestClient) -> None:
    set_garmin_client_factory(lambda **_: BucketStepsClient())

    response = client.post("/fitness/garmin/sync/daily-steps", json={"email": "test@example.com", "password": "secret"})

    assert response.status_code == 200
    steps = client.get("/fitness/garmin/daily-steps").json()
    today_rows = [row for row in steps if row["date"] == date.today().isoformat()]
    assert len(today_rows) == 1
    assert today_rows[0]["steps"] == 6693


def test_vo2max_imported_from_performance_and_activity(client: TestClient) -> None:
    client.post("/fitness/garmin/sync", json={"email": "test@example.com", "password": "secret"})

    values = client.get("/fitness/garmin/vo2max").json()
    assert any(value["vo2_max"] == 51 for value in values)
    assert any(value["vo2_max"] == 50 and value["source"] == "activity" for value in values)


def test_missing_daily_steps_and_vo2max_create_review_items(client: TestClient) -> None:
    set_garmin_client_factory(lambda **_: MissingMetricsClient())

    response = client.post("/fitness/garmin/sync", json={"email": "test@example.com", "password": "secret"})

    assert response.status_code == 200
    reviews = client.get("/core/review?status_filter=open").json()
    assert any("daily steps" in item["title"].lower() for item in reviews)
    assert any("vo2 max" in item["title"].lower() for item in reviews)


def test_recovery_conflict_created_for_low_readiness(client: TestClient) -> None:
    client.post("/fitness/garmin/sync/recovery", json={"email": "test@example.com", "password": "secret"})
    client.post(
        "/fitness/running/workouts",
        json={
            "title": "Hard Run",
            "workout_type": "tempo",
            "planned_date": date.today().isoformat(),
            "planned_distance": 6,
            "planned_distance_unit": "mi",
            "planned_duration_minutes": 50,
            "planned_intensity": "hard",
            "status": "planned",
        },
    )

    conflicts = client.post(
        "/scheduling/conflicts/detect",
        params={"start_date": date.today().isoformat(), "end_date": (date.today() + timedelta(days=1)).isoformat()},
    ).json()

    assert any("recovery metrics" in conflict["title"].lower() for conflict in conflicts)


@pytest.mark.skip(reason="Garmin metrics are retained in Fitness but hidden from simplified Today/weekly review surfaces.")
def test_today_and_weekly_review_include_garmin_metrics(client: TestClient) -> None:
    client.post("/fitness/garmin/sync", json={"email": "test@example.com", "password": "secret"})

    today = client.get(f"/dashboard/today?date={date.today().isoformat()}").json()
    weekly = client.get(f"/dashboard/weekly-review?week_start={date.today().isoformat()}").json()

    assert today["garmin_summary"]["latest_steps"]["steps"] == 10000
    assert today["garmin_summary"]["latest_vo2_max"]["vo2_max"] >= 50
    assert weekly["fitness_summary"]["weekly_steps_total"] >= 10000
    assert weekly["fitness_summary"]["vo2_max_latest"] >= 50


def test_fitness_dashboard_includes_garmin_summary(client: TestClient) -> None:
    client.post("/fitness/garmin/sync", json={"email": "test@example.com", "password": "secret"})

    dashboard = client.get(f"/fitness/dashboard?week_start={date.today().isoformat()}").json()

    assert dashboard["garmin_summary"]["latest_steps"]["steps"] == 10000
    assert dashboard["garmin_summary"]["latest_vo2_max"]["vo2_max"] >= 50
