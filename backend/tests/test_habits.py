from __future__ import annotations

from collections.abc import Generator
from datetime import date, datetime, timedelta

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.core.habit_streaks import compute_habit_streak_state
from app.database import get_session
from app.main import app
from app.models import Habit, HabitLog


@pytest.fixture
def session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as db_session:
        yield db_session


@pytest.fixture
def client(session: Session) -> Generator[TestClient, None, None]:
    def get_test_session() -> Generator[Session, None, None]:
        yield session

    app.dependency_overrides[get_session] = get_test_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def create_habit(session: Session, name: str = "Yoga", *, frequency: str = "daily") -> Habit:
    habit = Habit(name=name, frequency=frequency, area="Health", is_active=True)
    session.add(habit)
    session.commit()
    session.refresh(habit)
    return habit


def add_log(session: Session, habit: Habit, log_date: date, completed: bool = True) -> HabitLog:
    assert habit.id is not None
    log = HabitLog(habit_id=habit.id, log_date=log_date, completed=completed)
    session.add(log)
    session.commit()
    session.refresh(log)
    return log


def test_never_logged_habit_has_empty_streak(session: Session) -> None:
    habit = create_habit(session)

    state = compute_habit_streak_state(session, habit, now=datetime(2026, 5, 20, 12, 0))

    assert state.current_streak == 0
    assert state.longest_streak == 0
    assert state.last_completed_on is None
    assert state.at_risk is False
    assert state.recent_completion_rate == 0


def test_today_only_habit_has_one_day_streak(session: Session) -> None:
    today = date(2026, 5, 20)
    habit = create_habit(session)
    add_log(session, habit, today)

    state = compute_habit_streak_state(session, habit, now=datetime(2026, 5, 20, 12, 0))

    assert state.current_streak == 1
    assert state.longest_streak == 1
    assert state.last_completed_on == today


def test_completed_false_today_breaks_yesterday_streak(session: Session) -> None:
    today = date(2026, 5, 20)
    habit = create_habit(session)
    for offset in range(1, 6):
        add_log(session, habit, today - timedelta(days=offset))
    add_log(session, habit, today, completed=False)

    state = compute_habit_streak_state(session, habit, now=datetime(2026, 5, 20, 19, 0))

    assert state.current_streak == 0
    assert state.longest_streak == 5
    assert state.last_completed_on == today - timedelta(days=1)
    assert state.at_risk is False


def test_seven_consecutive_days_ending_today(session: Session) -> None:
    today = date(2026, 5, 20)
    habit = create_habit(session)
    for offset in range(7):
        add_log(session, habit, today - timedelta(days=offset))

    state = compute_habit_streak_state(session, habit, now=datetime(2026, 5, 20, 12, 0))

    assert state.current_streak == 7
    assert state.longest_streak == 7
    assert state.last_completed_on == today


def test_at_risk_after_six_with_missing_today(session: Session) -> None:
    today = date(2026, 5, 20)
    habit = create_habit(session)
    for offset in range(1, 5):
        add_log(session, habit, today - timedelta(days=offset))

    before_six = compute_habit_streak_state(session, habit, now=datetime(2026, 5, 20, 17, 59))
    after_six = compute_habit_streak_state(session, habit, now=datetime(2026, 5, 20, 18, 0))

    assert before_six.current_streak == 4
    assert before_six.at_risk is False
    assert after_six.current_streak == 4
    assert after_six.at_risk is True


def test_recent_completion_rate_edges(session: Session) -> None:
    today = date(2026, 5, 20)
    empty = create_habit(session, "Empty")
    full = create_habit(session, "Full")
    half = create_habit(session, "Half")
    weekly = create_habit(session, "Weekly", frequency="weekly")
    for offset in range(28):
        add_log(session, full, today - timedelta(days=offset))
        if offset % 2 == 0:
            add_log(session, half, today - timedelta(days=offset))
            add_log(session, weekly, today - timedelta(days=offset))

    assert compute_habit_streak_state(session, empty, now=datetime(2026, 5, 20, 12, 0)).recent_completion_rate == 0
    assert compute_habit_streak_state(session, full, now=datetime(2026, 5, 20, 12, 0)).recent_completion_rate == 1
    assert compute_habit_streak_state(session, half, now=datetime(2026, 5, 20, 12, 0)).recent_completion_rate == 0.5
    assert compute_habit_streak_state(session, weekly, now=datetime(2026, 5, 20, 12, 0)).recent_completion_rate == 0


def test_habit_streak_endpoints(client: TestClient, session: Session) -> None:
    habit = create_habit(session)
    add_log(session, habit, date.today())

    summary = client.get("/habits/streak-summary")
    assert summary.status_code == 200
    assert summary.json()[0]["habit_name"] == "Yoga"

    detail = client.get(f"/habits/{habit.id}/streak")
    assert detail.status_code == 200
    assert detail.json()["current_streak"] == 1
