from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlmodel import Session, select

from ..models import Habit, HabitLog, HabitStreakState


def _log_state_by_date(logs: list[HabitLog]) -> dict[date, bool]:
    state: dict[date, bool] = {}
    for log in sorted(logs, key=lambda item: (item.log_date, item.created_at)):
        state[log.log_date] = log.completed
    return state


def _completed_streak_ending_on(completed_dates: set[date], anchor: date) -> int:
    streak = 0
    current = anchor
    while current in completed_dates:
        streak += 1
        current -= timedelta(days=1)
    return streak


def _longest_completed_streak(completed_dates: set[date]) -> int:
    longest = 0
    current = 0
    previous: date | None = None
    for completed_date in sorted(completed_dates):
        if previous is not None and completed_date == previous + timedelta(days=1):
            current += 1
        else:
            current = 1
        longest = max(longest, current)
        previous = completed_date
    return longest


def _recent_completion_rate(habit: Habit, completed_dates: set[date], today: date) -> float:
    if habit.frequency.lower() != "daily":
        return 0
    window_start = today - timedelta(days=27)
    completed = sum(1 for completed_date in completed_dates if window_start <= completed_date <= today)
    return round(completed / 28, 4)


def compute_habit_streak_state(session: Session, habit: Habit, *, now: datetime | None = None) -> HabitStreakState:
    current_time = now or datetime.now().astimezone()
    today = current_time.date()
    logs = list(session.exec(select(HabitLog).where(HabitLog.habit_id == habit.id)).all()) if habit.id is not None else []
    state_by_date = _log_state_by_date(logs)
    completed_dates = {log_date for log_date, completed in state_by_date.items() if completed}
    today_state = state_by_date.get(today)

    if today_state is True:
        current_streak = _completed_streak_ending_on(completed_dates, today)
    elif today_state is False:
        current_streak = 0
    else:
        current_streak = _completed_streak_ending_on(completed_dates, today - timedelta(days=1))

    last_completed_on = max(completed_dates) if completed_dates else None
    at_risk = current_streak >= 3 and today_state is None and current_time.hour >= 18
    return HabitStreakState(
        habit_id=habit.id or 0,
        habit_name=habit.name,
        current_streak=current_streak,
        longest_streak=_longest_completed_streak(completed_dates),
        last_completed_on=last_completed_on,
        at_risk=at_risk,
        recent_completion_rate=_recent_completion_rate(habit, completed_dates, today),
    )


def compute_active_habit_streaks(session: Session, *, now: datetime | None = None) -> list[HabitStreakState]:
    habits = list(session.exec(select(Habit).where(Habit.is_active == True).order_by(Habit.created_at.desc())).all())  # noqa: E712
    return [compute_habit_streak_state(session, habit, now=now) for habit in habits]
