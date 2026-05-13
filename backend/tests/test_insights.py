from __future__ import annotations

from collections.abc import Generator
from datetime import date, datetime, time, timedelta

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.core.feature_flags import seed_default_feature_flags
from app.database import get_session
from app.housework.seed import seed_default_housework_data
from app.insights.rules import seed_default_insight_rules
from app.main import app, seed_default_finance_import_data, seed_default_schedule_data
from app.meals.seed import seed_default_meals_data
from app.models import (
    ActionItem,
    BackupRun,
    CleaningJob,
    FinanceImportRun,
    GarminDailyStepMetric,
    GarminRecoveryMetric,
    GarminSleepMetric,
    GarminVO2MaxMetric,
    Insight,
    ReviewItem,
    RunLog,
    RunningWorkout,
    ScheduleConflict,
    TimeBlock,
    utc_now,
)
from app.scheduling.seed import seed_default_scheduling_data


TODAY = date(2026, 5, 12)


@pytest.fixture
def session() -> Generator[Session, None, None]:
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as db_session:
        seed_default_schedule_data(db_session)
        seed_default_scheduling_data(db_session)
        seed_default_finance_import_data(db_session)
        seed_default_meals_data(db_session)
        seed_default_housework_data(db_session)
        seed_default_feature_flags(db_session)
        seed_default_insight_rules(db_session)
        yield db_session


@pytest.fixture
def client(session: Session) -> Generator[TestClient, None, None]:
    def get_test_session() -> Generator[Session, None, None]:
        yield session

    app.dependency_overrides[get_session] = get_test_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def add_time_block(session: Session, *, target_date: date = TODAY, start: time = time(9, 0), minutes: int = 60, category: str = "admin", title: str = "Block") -> TimeBlock:
    end_minute = start.hour * 60 + start.minute + minutes
    block = TimeBlock(
        title=title,
        category=category,
        date=target_date,
        day_of_week=target_date.weekday(),
        start_time=start,
        end_time=time(hour=min(23, end_minute // 60), minute=end_minute % 60),
        estimated_minutes=minutes,
        status="scheduled",
        rigidity="anchored",
    )
    session.add(block)
    session.commit()
    session.refresh(block)
    return block


def add_hard_run_with_recovery_context(session: Session) -> RunningWorkout:
    workout = RunningWorkout(
        title="Interval Run",
        workout_type="intervals",
        planned_date=TODAY,
        planned_distance=5,
        planned_distance_unit="mi",
        planned_duration_minutes=45,
        planned_intensity="hard",
        status="planned",
    )
    session.add(workout)
    session.add(GarminSleepMetric(sleep_date=TODAY, duration_seconds=5 * 3600, sleep_score=58))
    session.add(GarminRecoveryMetric(date=TODAY, training_readiness=25, body_battery_morning=28))
    session.commit()
    session.refresh(workout)
    return workout


def test_run_today_creates_low_sleep_and_readiness_insights(client: TestClient, session: Session) -> None:
    add_hard_run_with_recovery_context(session)

    response = client.post(f"/insights/run-today?date={TODAY.isoformat()}")

    assert response.status_code == 201
    payload = response.json()
    assert payload["status"] == "completed"
    titles = [item["title"] for item in client.get("/insights/active").json()]
    assert any("sleep" in title.lower() for title in titles)
    assert any("readiness" in title.lower() for title in titles)
    review = session.exec(select(ReviewItem).where(ReviewItem.source_module == "insights", ReviewItem.status == "open")).first()
    assert review is not None


def test_duplicate_active_insights_and_cooldown(client: TestClient, session: Session) -> None:
    add_hard_run_with_recovery_context(session)
    client.post(f"/insights/run-today?date={TODAY.isoformat()}")
    first_count = len(client.get("/insights/active").json())

    client.post(f"/insights/run-today?date={TODAY.isoformat()}")
    second_count = len(client.get("/insights/active").json())
    assert second_count == first_count

    sleep_insight = session.exec(select(Insight).where(Insight.related_object_type == "low_sleep_hard_workout")).first()
    assert sleep_insight is not None
    dismissed = client.post(f"/insights/{sleep_insight.id}/dismiss")
    assert dismissed.status_code == 200

    client.post(f"/insights/run-today?date={TODAY.isoformat()}")
    active_sleep = session.exec(
        select(Insight).where(Insight.related_object_type == "low_sleep_hard_workout", Insight.status == "active")
    ).first()
    assert active_sleep is None


def test_vo2_max_and_daily_steps_insights(client: TestClient, session: Session) -> None:
    session.add(GarminVO2MaxMetric(date=TODAY - timedelta(days=7), vo2_max=51, sport="running", source="performance_stats"))
    session.add(GarminVO2MaxMetric(date=TODAY, vo2_max=49, sport="running", source="performance_stats"))
    for offset, steps in enumerate([300, 500, 700], start=1):
        session.add(GarminDailyStepMetric(date=TODAY - timedelta(days=offset), steps=steps, step_goal=8000))
    session.commit()

    response = client.post(f"/insights/run-weekly?week_start={TODAY.isoformat()}")

    assert response.status_code == 201
    insights = client.get("/insights/active").json()
    assert any("VO2 max" in insight["title"] for insight in insights)
    assert any("Steps have been low" in insight["title"] for insight in insights)


def test_missing_meal_plan_finance_housework_schedule_and_backup_insights(client: TestClient, session: Session) -> None:
    for index in range(10):
        add_time_block(session, start=time(8 + index, 0), minutes=60, title=f"Packed block {index}")
    session.add(CleaningJob(title="Clean sink", job_type="clean", priority="high", estimated_minutes=15, due_date=TODAY - timedelta(days=1), status="approved"))
    session.add(FinanceImportRun(original_filename="bad.csv", file_extension=".csv", status="failed", started_at=utc_now()))
    session.commit()

    response = client.post(f"/insights/run-weekly?week_start={TODAY.isoformat()}")

    assert response.status_code == 201
    titles = {insight["title"] for insight in client.get("/insights/active").json()}
    assert "Next week's meal plan is not set" in titles
    assert any("import is stale" in title for title in titles)
    assert "Housework jobs are overdue" in titles
    assert any("overpacked" in title for title in titles)
    assert "No recent successful backup" in titles


def test_insight_action_creation(client: TestClient, session: Session) -> None:
    session.add(BackupRun(status="failed", backup_type="database", started_at=utc_now(), finished_at=utc_now()))
    session.commit()
    client.post(f"/insights/run-weekly?week_start={TODAY.isoformat()}")
    insight = session.exec(select(Insight).where(Insight.related_object_type == "backup_stale")).first()
    assert insight is not None

    response = client.post(f"/insights/{insight.id}/create-action")

    assert response.status_code == 200
    assert response.json()["source_module"] == "insights"
    action = session.exec(select(ActionItem).where(ActionItem.source_object_id == insight.id)).first()
    assert action is not None


def test_today_dashboard_includes_top_insights(client: TestClient, session: Session) -> None:
    add_hard_run_with_recovery_context(session)
    client.post(f"/insights/run-today?date={TODAY.isoformat()}")

    response = client.get(f"/dashboard/today?date={TODAY.isoformat()}")

    assert response.status_code == 200
    assert response.json()["top_insights"]


def test_weekly_review_includes_weekly_insights(client: TestClient, session: Session) -> None:
    session.add(GarminVO2MaxMetric(date=TODAY - timedelta(days=7), vo2_max=48, sport="running"))
    session.add(GarminVO2MaxMetric(date=TODAY, vo2_max=50, sport="running"))
    session.commit()
    client.post(f"/insights/run-weekly?week_start={TODAY.isoformat()}")

    response = client.get(f"/dashboard/weekly-review?week_start={TODAY.isoformat()}")

    assert response.status_code == 200
    assert response.json()["weekly_insights"]


def test_trend_metric_recalculation(client: TestClient, session: Session) -> None:
    session.add(GarminDailyStepMetric(date=TODAY, steps=6693, step_goal=8000, step_goal_percent=83.66))
    session.add(RunLog(date=TODAY, distance=3, distance_unit="mi", duration_minutes=30, source="manual"))
    session.commit()

    response = client.post("/insights/trends/recalculate")

    assert response.status_code == 200
    metrics = response.json()
    assert any(metric["metric_key"] == "daily_steps" and metric["value"] == 6693 for metric in metrics)
    assert any(metric["metric_key"] == "weekly_running_mileage" for metric in metrics)


def test_critical_schedule_conflict_creates_critical_insight(client: TestClient, session: Session) -> None:
    session.add(
        ScheduleConflict(
            date=TODAY,
            conflict_type="overlap",
            severity="critical",
            title="Fixed blocks overlap",
            description="Two fixed blocks overlap.",
            source_module="planner",
            status="open",
        )
    )
    session.commit()

    response = client.post(f"/insights/run-today?date={TODAY.isoformat()}")

    assert response.status_code == 201
    insight = session.exec(select(Insight).where(Insight.related_object_type == "critical_conflicts_open")).first()
    assert insight is not None
    assert insight.severity == "critical"
    assert insight.created_review_item_id is not None
