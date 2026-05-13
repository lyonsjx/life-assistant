from __future__ import annotations

from datetime import date, time, timedelta


def minutes_from_time(value: time) -> int:
    return value.hour * 60 + value.minute


def time_from_minutes(value: int) -> time:
    value = max(0, min(value, 23 * 60 + 59))
    return time(hour=value // 60, minute=value % 60)


def week_start_for(value: date) -> date:
    return value - timedelta(days=value.weekday())


def week_dates(week_start: date) -> list[date]:
    return [week_start + timedelta(days=offset) for offset in range(7)]


def overlaps(start_a: time, end_a: time, start_b: time, end_b: time) -> bool:
    return minutes_from_time(start_a) < minutes_from_time(end_b) and minutes_from_time(end_a) > minutes_from_time(start_b)

