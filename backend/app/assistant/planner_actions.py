from __future__ import annotations

from datetime import date, time
from typing import Any

from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..models import TimeBlock, utc_now
from ..scheduling.time_utils import minutes_from_time, overlaps, time_from_minutes


WINDOWS: dict[str, tuple[time, time]] = {
    "morning": (time(7, 0), time(12, 0)),
    "afternoon": (time(12, 0), time(17, 0)),
    "evening": (time(17, 0), time(21, 0)),
    "night": (time(21, 0), time(23, 59)),
}


def find_matching_time_blocks(
    session: Session,
    *,
    start_date: date,
    end_date: date,
    category: str | None = None,
    query: str | None = None,
) -> list[TimeBlock]:
    rows = list(
        session.exec(
            select(TimeBlock)
            .where(
                TimeBlock.date >= start_date,
                TimeBlock.date <= end_date,
                TimeBlock.status.notin_(["cancelled", "skipped", "completed", "archived"]),
            )
            .order_by(TimeBlock.date, TimeBlock.start_time)
        ).all()
    )
    normalized_category = (category or "").strip().lower()
    normalized_query = (query or "").strip().lower()
    if normalized_query in {"gym", "workout", "workouts", "training"} and not normalized_category:
        normalized_category = "fitness"
    matches: list[TimeBlock] = []
    for block in rows:
        block_category = (block.category or "").lower()
        block_title = (block.title or "").lower()
        if normalized_category and normalized_category not in block_category and normalized_category not in block_title:
            continue
        if normalized_query and normalized_query not in block_title and normalized_query not in block_category:
            if not (normalized_query in {"gym", "workout", "workouts", "training"} and block_category == "fitness"):
                continue
        matches.append(block)
    return matches


def _overlap_exists(session: Session, block: TimeBlock, start_time: time, end_time: time, moving_ids: set[int]) -> bool:
    rows = session.exec(
        select(TimeBlock).where(
            TimeBlock.date == block.date,
            TimeBlock.status.notin_(["cancelled", "skipped", "completed", "archived"]),
        )
    ).all()
    for other in rows:
        if other.id in moving_ids:
            continue
        if overlaps(start_time, end_time, other.start_time, other.end_time):
            return True
    return False


def _next_slot_for_block(session: Session, block: TimeBlock, window: tuple[time, time], moving_ids: set[int], extra_occupied: list[tuple[time, time]] | None = None) -> tuple[time, time] | None:
    duration = max(1, block.estimated_minutes)
    cursor = minutes_from_time(window[0])
    end_limit = minutes_from_time(window[1])
    rows = sorted(
        (
            other
            for other in session.exec(
                select(TimeBlock).where(
                    TimeBlock.date == block.date,
                    TimeBlock.status.notin_(["cancelled", "skipped", "completed", "archived"]),
                )
            ).all()
            if other.id not in moving_ids
        ),
        key=lambda item: item.start_time,
    )
    occupied = [(other.start_time, other.end_time) for other in rows] + list(extra_occupied or [])
    occupied.sort(key=lambda item: item[0])
    for other_start_time, other_end_time in occupied:
        other_start = minutes_from_time(other_start_time)
        other_end = minutes_from_time(other_end_time)
        if other_end <= cursor:
            continue
        if other_start - cursor >= duration:
            return time_from_minutes(cursor), time_from_minutes(cursor + duration)
        cursor = max(cursor, other_end)
    if end_limit - cursor >= duration:
        return time_from_minutes(cursor), time_from_minutes(cursor + duration)
    return None


def reschedule_blocks_to_window(session: Session, *, time_block_ids: list[int], target_window: str) -> dict[str, Any]:
    window_key = target_window.strip().lower()
    if window_key not in WINDOWS:
        raise ValueError("target_window must be morning, afternoon, evening, or night.")
    moving_ids = {int(value) for value in time_block_ids}
    if not moving_ids:
        raise ValueError("At least one time block is required.")
    blocks = [session.get(TimeBlock, block_id) for block_id in sorted(moving_ids)]
    resolved = [block for block in blocks if block is not None]
    if len(resolved) != len(moving_ids):
        raise ValueError("One or more time blocks could not be found.")

    window = WINDOWS[window_key]
    updated: list[dict[str, Any]] = []
    placed_by_date: dict[date, list[tuple[time, time]]] = {}
    for block in resolved:
        before = block.model_dump()
        slot = _next_slot_for_block(session, block, window, moving_ids, placed_by_date.get(block.date))
        if slot is None:
            raise ValueError(f"No {window_key} slot fits {block.title} on {block.date}.")
        start_time, end_time = slot
        if _overlap_exists(session, block, start_time, end_time, moving_ids):
            raise ValueError(f"Moving {block.title} would overlap another block.")
        block.start_time = start_time
        block.end_time = end_time
        block.updated_at = utc_now()
        session.add(block)
        session.flush()
        placed_by_date.setdefault(block.date, []).append((start_time, end_time))
        updated.append({"id": block.id, "title": block.title, "date": block.date.isoformat(), "start_time": block.start_time.isoformat(timespec="minutes"), "end_time": block.end_time.isoformat(timespec="minutes")})
        record_audit_log(session, actor="assistant", module="planner", action="reschedule_time_block_to_window", object_type="time_block", object_id=block.id, before=before, after=block.model_dump())
    session.commit()
    return {"updated": updated, "target_window": window_key}
