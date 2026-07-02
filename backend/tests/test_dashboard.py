from __future__ import annotations

from collections.abc import Generator
from datetime import date, datetime, time, timedelta, timezone

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.database import get_session
from app.main import app
from app.models import (
    ActionItem,
    BackupRun,
    DailyBriefingCache,
    FinanceImportRun,
    GroceryList,
    Habit,
    HabitLog,
    ImportedTransactionRaw,
    MealPlanEntry,
    Recipe,
    ReviewItem,
    ScheduleConflict,
    ScheduleRequest,
    TimeBlock,
    WeeklyReview,
)
from app.dashboard.daily_briefing import generate_daily_briefing, get_or_generate_daily_briefing
from app.scheduling.seed import seed_default_scheduling_data


@pytest.fixture
def session() -> Generator[Session, None, None]:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as db_session:
        seed_default_scheduling_data(db_session)
        yield db_session


@pytest.fixture
def client(session: Session) -> Generator[TestClient, None, None]:
    def get_test_session() -> Generator[Session, None, None]:
        yield session

    app.dependency_overrides[get_session] = get_test_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def add_time_block(
    session: Session,
    *,
    title: str,
    target_date: date = date(2026, 5, 11),
    start: time = time(10, 0),
    end: time = time(11, 0),
    category: str = "admin",
    status: str = "scheduled",
    rigidity: str = "anchored",
    google_sync_status: str = "not_synced",
) -> TimeBlock:
    block = TimeBlock(
        title=title,
        category=category,
        date=target_date,
        day_of_week=target_date.weekday(),
        start_time=start,
        end_time=end,
        estimated_minutes=(end.hour * 60 + end.minute) - (start.hour * 60 + start.minute),
        priority="medium",
        rigidity=rigidity,
        recurrence="none",
        status=status,
        google_sync_status=google_sync_status,
    )
    session.add(block)
    session.commit()
    session.refresh(block)
    return block


def test_today_dashboard_returns_time_blocks_and_review_items(client: TestClient, session: Session) -> None:
    target = date(2026, 5, 11)
    add_time_block(session, title="Morning planning", target_date=target)
    add_time_block(session, title="Already hidden", target_date=target, start=time(11, 0), end=time(12, 0), status="skipped")
    session.add(
        ReviewItem(
            source_module="finance",
            title="Finance transaction needs review",
            severity="warning",
            status="open",
        )
    )
    session.commit()

    response = client.get("/dashboard/today?date=2026-05-11")

    assert response.status_code == 200
    payload = response.json()
    assert payload["date"] == "2026-05-11"
    assert payload["today_time_blocks"][0]["title"] == "Morning planning"
    assert all(block["title"] != "Already hidden" for block in payload["today_time_blocks"])
    assert payload["open_review_items"][0]["title"] == "Finance transaction needs review"
    assert payload["daily_autopilot"]["needs_user_action"]
    assert "quiet_system_items" in payload["daily_autopilot"]
    assert payload["daily_briefing"] is None
    assert payload["meals_today"] == []
    assert payload["finance_reminders"] == []
    assert payload["housework_today"] == []
    assert payload["habit_streaks"] == []


def test_daily_briefing_schedule_sentence_in_isolation(session: Session) -> None:
    target = date(2026, 5, 11)
    add_time_block(session, title="Deep work", target_date=target, start=time(9, 0), end=time(11, 0))

    briefing = generate_daily_briefing(session, target)

    assert briefing.schedule_sentence == "Today you have 1 block; first up is 'Deep work' at 9 AM."
    assert briefing.closing_sentence is None


def test_daily_briefing_schedule_sentence_ignores_structural_blocks(session: Session) -> None:
    target = date(2026, 5, 11)
    add_time_block(session, title="Sleep", category="sleep", target_date=target, start=time(0, 0), end=time(8, 0))

    sleep_only = generate_daily_briefing(session, target)

    assert sleep_only.schedule_sentence is None

    add_time_block(session, title="Workout", category="fitness", target_date=target, start=time(9, 0), end=time(10, 0))

    with_workout = generate_daily_briefing(session, target)

    assert with_workout.schedule_sentence == "Today you have 1 block; first up is 'Workout' at 9 AM."


def test_daily_briefing_habit_sentence_uses_longest_streak(session: Session) -> None:
    today = date.today()
    habit = Habit(name="Reading", frequency="daily", area="mind")
    session.add(habit)
    session.commit()
    session.refresh(habit)
    for offset in range(4):
        session.add(HabitLog(habit_id=habit.id, log_date=today - timedelta(days=offset), completed=True))
    session.commit()

    briefing = generate_daily_briefing(session, today)

    assert briefing.habit_sentence == "Your Reading streak is at 4 days."


def test_daily_briefing_meals_sentence_with_ready_grocery_list(session: Session) -> None:
    target = date(2026, 5, 11)
    recipe = Recipe(title="Chicken curry", servings=4)
    session.add(recipe)
    session.commit()
    session.refresh(recipe)
    session.add(MealPlanEntry(meal_plan_id=1, recipe_id=recipe.id, date=target, meal_slot="dinner"))
    session.add(GroceryList(name="This week", week_start_date=target, status="active"))
    session.commit()

    briefing = generate_daily_briefing(session, target)

    assert briefing.meals_sentence == "Tonight's plan: Chicken curry. Grocery list is ready."


def test_daily_briefing_finance_sentence_skips_when_empty_and_counts_review_rows(session: Session) -> None:
    target = date(2026, 5, 11)
    assert generate_daily_briefing(session, target).finance_sentence is None
    run = FinanceImportRun(original_filename="demo.csv", file_extension=".csv", status="imported")
    session.add(run)
    session.commit()
    session.refresh(run)
    session.add(ImportedTransactionRaw(import_run_id=run.id, raw_text="[Demo] Coffee", parsed_amount=-4.5, status="needs_review"))
    session.commit()

    briefing = generate_daily_briefing(session, target)

    assert briefing.finance_sentence == "1 transaction waiting review."


def test_daily_briefing_closing_sentence_reflects_day_weight(session: Session) -> None:
    light = date(2026, 5, 11)
    heavy = date(2026, 5, 12)
    add_time_block(session, title="Short admin", target_date=light, start=time(10, 0), end=time(10, 45))
    add_time_block(session, title="Long focus", target_date=heavy, start=time(9, 0), end=time(16, 0))

    assert generate_daily_briefing(session, light).closing_sentence == "Lighter day than usual."
    assert generate_daily_briefing(session, heavy).closing_sentence == "Heavy day — pace yourself."


def test_daily_briefing_cache_returns_cached_version_and_force_refreshes(session: Session) -> None:
    target = date(2026, 5, 11)
    first = get_or_generate_daily_briefing(session, target)
    second = get_or_generate_daily_briefing(session, target)

    assert second.generated_at == first.generated_at
    assert len(session.exec(select(DailyBriefingCache)).all()) == 1

    refreshed = get_or_generate_daily_briefing(session, target, refresh=True)

    assert refreshed.generated_at >= first.generated_at
    assert len(session.exec(select(DailyBriefingCache)).all()) == 2


def test_daily_briefing_cache_expires_after_thirty_minutes(session: Session) -> None:
    target = date(2026, 5, 11)
    old = DailyBriefingCache(target_date=target, schedule_sentence="Old note.", generated_at=datetime.now(timezone.utc) - timedelta(minutes=31))
    session.add(old)
    session.commit()

    briefing = get_or_generate_daily_briefing(session, target)

    assert briefing.schedule_sentence != "Old note."
    assert len(session.exec(select(DailyBriefingCache)).all()) == 2


def test_daily_briefing_endpoint_force_refresh(client: TestClient, session: Session) -> None:
    target = date(2026, 5, 11)
    add_time_block(session, title="Deep work", target_date=target, start=time(9, 0), end=time(11, 0))

    first = client.get(f"/dashboard/daily-briefing?date={target.isoformat()}")
    second = client.get(f"/dashboard/daily-briefing?date={target.isoformat()}")
    refreshed = client.get(f"/dashboard/daily-briefing?date={target.isoformat()}&refresh=true")

    assert first.status_code == 200
    assert second.json()["generated_at"] == first.json()["generated_at"]
    assert refreshed.status_code == 200
    assert len(session.exec(select(DailyBriefingCache)).all()) == 2


def test_daily_check_in_create_and_update(client: TestClient) -> None:
    created = client.post(
        "/dashboard/daily-check-in",
        json={
            "date": "2026-05-11",
            "mood_score": 6,
            "energy_score": 7,
            "sleep_quality_score": 8,
            "focus_text": "Ship dashboard",
        },
    )

    assert created.status_code == 201
    updated = client.patch(f"/dashboard/daily-check-in/{created.json()['id']}", json={"energy_score": 9, "notes": "Felt better"})

    assert updated.status_code == 200
    assert updated.json()["energy_score"] == 9
    assert updated.json()["notes"] == "Felt better"


def test_daily_closeout_create_and_update(client: TestClient) -> None:
    created = client.post(
        "/dashboard/daily-closeout",
        json={
            "date": "2026-05-11",
            "went_well": "Focused block landed",
            "blockers": "Too many loose tasks",
        },
    )

    assert created.status_code == 201
    updated = client.patch(
        f"/dashboard/daily-closeout/{created.json()['id']}",
        json={"carried_forward_notes": "Move admin to tomorrow"},
    )

    assert updated.status_code == 200
    assert updated.json()["carried_forward_notes"] == "Move admin to tomorrow"


def test_weekly_review_aggregation(client: TestClient, session: Session) -> None:
    add_time_block(session, title="Completed coding", category="coding", status="completed")
    add_time_block(session, title="Skipped admin", start=time(12, 0), end=time(12, 30), category="admin", status="skipped")
    session.add(ActionItem(title="Done action", source_module="today", status="completed", priority="high"))
    session.commit()

    response = client.get("/dashboard/weekly-review?week_start=2026-05-11")

    assert response.status_code == 200
    payload = response.json()
    category_summary = {item["category"]: item for item in payload["scheduled_blocks_summary"]}
    assert category_summary["coding"]["completed_count"] == 1
    assert category_summary["admin"]["skipped_count"] == 1
    assert payload["completed_blocks"][0]["title"] == "Completed coding"
    assert payload["action_items_completed"][0]["title"] == "Done action"


def test_weekly_review_completion(client: TestClient) -> None:
    created = client.post(
        "/dashboard/weekly-review",
        json={
            "week_start": "2026-05-11",
            "reflection": "Solid week",
            "priorities_next_week": "Keep schedule lighter",
        },
    )

    assert created.status_code == 201
    completed = client.post(f"/dashboard/weekly-review/{created.json()['id']}/complete")

    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    assert completed.json()["completed_at"] is not None


def test_setup_next_week_processes_schedule_requests(client: TestClient, session: Session) -> None:
    request = ScheduleRequest(
        title="Next week coding block",
        source_module="today",
        requested_category="coding",
        estimated_minutes=60,
        priority="high",
        earliest_date=date(2026, 5, 18),
        latest_date=date(2026, 5, 18),
    )
    session.add(request)
    session.commit()
    session.refresh(request)

    response = client.post("/dashboard/weekly-review/setup-next-week", json={"week_start": "2026-05-11"})

    assert response.status_code == 200
    session.refresh(request)
    assert request.status == "scheduled"
    assert request.generated_time_block_id is not None
    assert response.json()["scheduled_requests"] >= 1


def test_setup_next_week_creates_review_items_for_conflicts(client: TestClient, session: Session) -> None:
    target = date(2026, 5, 18)
    add_time_block(session, title="Fixed one", target_date=target, start=time(10, 0), end=time(11, 0), rigidity="fixed")
    add_time_block(session, title="Fixed two", target_date=target, start=time(10, 30), end=time(11, 30), rigidity="fixed")

    response = client.post("/dashboard/weekly-review/setup-next-week", json={"week_start": "2026-05-11"})

    assert response.status_code == 200
    assert response.json()["critical_conflicts"] >= 1
    review = session.exec(select(ReviewItem).where(ReviewItem.source_module == "scheduling", ReviewItem.status == "open")).first()
    assert review is not None


def test_system_health_summary_counts_failed_imports_and_sync_errors(client: TestClient, session: Session) -> None:
    session.add(FinanceImportRun(original_filename="bad.csv", file_extension=".csv", status="failed"))
    session.add(BackupRun(status="failed", backup_type="database", error_message="disk full"))
    session.add(
        ScheduleConflict(
            date=date(2026, 5, 11),
            conflict_type="overlap",
            severity="critical",
            title="Critical overlap",
            source_module="scheduling",
            status="open",
        )
    )
    session.add(
        ScheduleRequest(
            title="Old pending request",
            source_module="today",
            requested_category="admin",
            estimated_minutes=30,
            created_at=date.today() - timedelta(days=30),
        )
    )
    session.commit()
    add_time_block(session, title="Calendar error", google_sync_status="error")

    response = client.get("/dashboard/today?date=2026-05-11")

    assert response.status_code == 200
    health = response.json()["system_health_summary"]
    assert health["failed_imports_count"] == 1
    assert health["calendar_sync_errors"] == 1
    assert health["backup_status"] == "failed"
    assert health["open_critical_schedule_conflicts"] == 1
