from __future__ import annotations

from datetime import date, datetime, timezone
import json
import re
from typing import Any


def raw_json(value: Any) -> str:
    return json.dumps(value, default=str, sort_keys=True)


def as_dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def as_list(value: Any) -> list:
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        for key in ("values", "items", "data", "summaries", "allMetrics", "metrics"):
            nested = value.get(key)
            if isinstance(nested, list):
                return nested
        return [value]
    return []


def nested_get(data: dict, *paths: str) -> Any:
    for path in paths:
        current: Any = data
        for part in path.split("."):
            if isinstance(current, dict):
                current = current.get(part)
            else:
                current = None
            if current is None:
                break
        if current is not None:
            return current
    return None


def number_value(data: dict, *paths: str) -> float | None:
    value = nested_get(data, *paths)
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        match = re.search(r"-?\d+(?:\.\d+)?", value.replace(",", ""))
        if match:
            return float(match.group(0))
    return None


def int_value(data: dict, *paths: str) -> int | None:
    value = number_value(data, *paths)
    return int(round(value)) if value is not None else None


def str_value(data: dict, *paths: str) -> str | None:
    value = nested_get(data, *paths)
    if value is None:
        return None
    return str(value)


def parse_datetime_value(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, (int, float)):
        raw = float(value)
        if raw > 10_000_000_000:
            raw /= 1000
        return datetime.fromtimestamp(raw, tz=timezone.utc)
    if isinstance(value, str):
        cleaned = value.strip()
        if not cleaned:
            return None
        if cleaned.endswith("Z"):
            cleaned = cleaned[:-1] + "+00:00"
        try:
            return datetime.fromisoformat(cleaned)
        except ValueError:
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
                try:
                    return datetime.strptime(cleaned[: len(fmt)], fmt)
                except ValueError:
                    continue
    return None


def parse_date_value(value: Any) -> date | None:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    parsed = parse_datetime_value(value)
    return parsed.date() if parsed else None


def date_from_data(data: dict, *paths: str, default: date | None = None) -> date | None:
    value = nested_get(data, *paths)
    return parse_date_value(value) or default


def miles_from_garmin_distance(data: dict, *paths: str) -> tuple[float | None, str]:
    value = number_value(data, *paths)
    if value is None:
        return None, "mi"
    if value > 100:
        return round(value / 1609.344, 2), "mi"
    return round(value, 2), "mi"


def pace_from_distance_duration(distance_mi: float | None, duration_seconds: int | None) -> str | None:
    if not distance_mi or not duration_seconds:
        return None
    seconds_per_mile = int(round(duration_seconds / distance_mi))
    minutes, seconds = divmod(seconds_per_mile, 60)
    return f"{minutes}:{seconds:02d}/mi"


def step_goal_percent(steps: int | None, goal: int | None) -> float | None:
    if steps is None or not goal:
        return None
    return round((steps / goal) * 100, 1)

