from __future__ import annotations

from datetime import datetime, time, timedelta
import json
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..core.system_log import record_system_log
from ..models import CalendarSyncMapping, GoogleBusyEvent, GooglePlannerImportResult, TimeBlock, TimeBlockRead, utc_now
from .event_mapping import remote_event_hash
from .google_sync import get_google_integration
from .import_filters import google_busy_event_allowed_by_import_filters, retire_busy_event_for_filter


DEFAULT_TIMEZONE = "America/Toronto"
HIDDEN_GOOGLE_EVENT_MESSAGE = "Google event is hidden in Life Assistant."


def _to_local(value: datetime, timezone_name: str = DEFAULT_TIMEZONE) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(ZoneInfo(timezone_name))


def _minutes_between(start: datetime, end: datetime) -> int:
    minutes = round((end - start).total_seconds() / 60)
    return min(1440, max(1, minutes))


def _existing_imported_blocks(session: Session, busy_event: GoogleBusyEvent) -> list[TimeBlock]:
    blocks: dict[int, TimeBlock] = {}
    if busy_event.id is not None:
        direct_blocks = session.exec(
            select(TimeBlock).where(
                TimeBlock.source_type == "google_calendar",
                TimeBlock.source_id == busy_event.id,
            )
        ).all()
        for block in direct_blocks:
            if block.id is not None:
                blocks[block.id] = block

    mappings = session.exec(
        select(CalendarSyncMapping).where(
            CalendarSyncMapping.provider == "google",
            CalendarSyncMapping.google_calendar_id == busy_event.google_calendar_id,
            CalendarSyncMapping.google_event_id == busy_event.google_event_id,
            CalendarSyncMapping.sync_direction == "google_to_app",
            CalendarSyncMapping.local_object_type == "time_block",
            CalendarSyncMapping.status.in_(["imported", "active"]),
        )
    ).all()
    for mapping in mappings:
        block = session.get(TimeBlock, mapping.local_object_id)
        if block is not None and block.id is not None:
            blocks[block.id] = block
    return sorted(blocks.values(), key=lambda item: (item.date, item.start_time, item.id or 0))


def _event_hidden_by_user(blocks: list[TimeBlock]) -> bool:
    visible_or_restorable = [
        block
        for block in blocks
        if not (block.status in {"cancelled", "skipped"} and block.google_sync_status == "hidden")
    ]
    return bool(blocks) and not visible_or_restorable


def _raw_event_hash(busy_event: GoogleBusyEvent) -> str | None:
    if not busy_event.raw_json:
        return None
    try:
        raw = json.loads(busy_event.raw_json)
        if not isinstance(raw, dict):
            return None
        return remote_event_hash(raw)
    except Exception:
        return None


def _raw_event(busy_event: GoogleBusyEvent) -> dict:
    if not busy_event.raw_json:
        return {}
    try:
        parsed = json.loads(busy_event.raw_json)
    except Exception:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _is_holiday_or_birthday_calendar_event(busy_event: GoogleBusyEvent) -> bool:
    calendar_id = busy_event.google_calendar_id.lower()
    calendar_name = (busy_event.calendar_name or "").lower()
    raw = _raw_event(busy_event)
    event_type = str(raw.get("eventType") or "").lower()
    if event_type in {"birthday"}:
        return True
    if "#holiday@" in calendar_id or "holiday@group.v.calendar.google.com" in calendar_id:
        return True
    if "#contacts@" in calendar_id or "birthday" in calendar_name:
        return True
    return "holiday" in calendar_name or "holidays" in calendar_name


def _segment_title(busy_event: GoogleBusyEvent) -> str:
    return busy_event.summary or "Google calendar event"


def _time_without_seconds(value: datetime) -> time:
    return value.time().replace(second=0, microsecond=0)


def _busy_event_segments(busy_event: GoogleBusyEvent, start: datetime, end: datetime) -> list[dict]:
    title = _segment_title(busy_event)
    if busy_event.all_day:
        return [
            {
                "title": title,
                "date": start.date(),
                "start_time": time(0, 0),
                "end_time": time(23, 59),
                "estimated_minutes": 1440,
            }
        ]

    if end <= start:
        end = end + timedelta(days=1)

    if end.date() == start.date():
        return [
            {
                "title": title,
                "date": start.date(),
                "start_time": _time_without_seconds(start),
                "end_time": _time_without_seconds(end),
                "estimated_minutes": _minutes_between(start, end),
            }
        ]

    segments: list[dict] = []
    first_end = datetime.combine(start.date(), time(23, 59))
    segments.append(
        {
            "title": title,
            "date": start.date(),
            "start_time": _time_without_seconds(start),
            "end_time": time(23, 59),
            "estimated_minutes": _minutes_between(start, first_end),
        }
    )

    cursor_date = start.date() + timedelta(days=1)
    while cursor_date < end.date():
        segments.append(
            {
                "title": title,
                "date": cursor_date,
                "start_time": time(0, 0),
                "end_time": time(23, 59),
                "estimated_minutes": 1440,
            }
        )
        cursor_date += timedelta(days=1)

    if end.time().replace(second=0, microsecond=0) != time(0, 0):
        final_start = datetime.combine(end.date(), time(0, 0))
        segments.append(
            {
                "title": title,
                "date": end.date(),
                "start_time": time(0, 0),
                "end_time": _time_without_seconds(end),
                "estimated_minutes": _minutes_between(final_start, end),
            }
        )
    return segments


def _upsert_import_mapping(session: Session, block: TimeBlock, busy_event: GoogleBusyEvent, now: datetime) -> None:
    mapping = session.exec(
        select(CalendarSyncMapping).where(
            CalendarSyncMapping.provider == "google",
            CalendarSyncMapping.local_object_type == "time_block",
            CalendarSyncMapping.local_object_id == block.id,
            CalendarSyncMapping.sync_direction == "google_to_app",
        )
    ).first()
    if mapping is None:
        mapping = CalendarSyncMapping(
            provider="google",
            local_object_type="time_block",
            local_object_id=block.id,
            sync_direction="google_to_app",
        )
    mapping.google_calendar_id = busy_event.google_calendar_id
    mapping.google_event_id = busy_event.google_event_id
    mapping.status = "imported"
    mapping.last_synced_at = now
    mapping.last_remote_hash = _raw_event_hash(busy_event)
    mapping.error_message = None
    mapping.updated_at = now
    session.add(mapping)


def busy_event_to_time_blocks(
    session: Session,
    busy_event: GoogleBusyEvent,
    *,
    timezone_name: str = DEFAULT_TIMEZONE,
) -> list[TimeBlock]:
    integration = get_google_integration(session)
    if integration and busy_event.google_calendar_id == integration.life_assistant_calendar_id:
        raise ValueError("Events from the Life Assistant Google Calendar cannot be imported back into Planner.")
    if busy_event.status == "cancelled":
        raise ValueError("Cancelled Google events cannot be imported into Planner.")
    if busy_event.transparency == "transparent" and _is_holiday_or_birthday_calendar_event(busy_event):
        raise ValueError("Holiday/birthday calendar events marked free are not imported as Planner blocks.")
    allowed, reason = google_busy_event_allowed_by_import_filters(session, busy_event)
    if not allowed:
        raise ValueError(reason or "Google event is filtered out by calendar import rules.")

    start = _to_local(busy_event.start_time, timezone_name)
    end = _to_local(busy_event.end_time, timezone_name)
    segments = _busy_event_segments(busy_event, start, end)
    existing_blocks = _existing_imported_blocks(session, busy_event)
    if _event_hidden_by_user(existing_blocks):
        raise ValueError(HIDDEN_GOOGLE_EVENT_MESSAGE)
    now = utc_now()
    blocks: list[TimeBlock] = []
    for index, segment in enumerate(segments):
        existing = existing_blocks[index] if index < len(existing_blocks) else None
        if existing is None:
            block = TimeBlock(
                title=segment["title"],
                category="calendar",
                day_of_week=segment["date"].weekday(),
                date=segment["date"],
                start_time=segment["start_time"],
                end_time=segment["end_time"],
                estimated_minutes=segment["estimated_minutes"],
                priority="medium",
                rigidity="fixed",
                recurrence="none",
                status="scheduled",
                source_type="google_calendar",
                source_id=busy_event.id,
                sync_to_google_calendar=False,
                google_sync_status="imported",
                google_calendar_event_id=busy_event.google_event_id,
                last_google_sync_at=busy_event.last_seen_at,
            )
        else:
            block = existing
            block.title = segment["title"]
            block.updated_at = now
        block.category = block.category or "calendar"
        block.day_of_week = segment["date"].weekday()
        block.date = segment["date"]
        block.start_time = segment["start_time"]
        block.end_time = segment["end_time"]
        block.estimated_minutes = segment["estimated_minutes"]
        block.rigidity = "fixed"
        block.source_type = "google_calendar"
        block.source_id = busy_event.id
        block.sync_to_google_calendar = False
        block.google_sync_status = "imported"
        block.google_calendar_event_id = busy_event.google_event_id
        block.last_google_sync_at = busy_event.last_seen_at
        if block.status == "cancelled":
            block.status = "scheduled"
        session.add(block)
        blocks.append(block)

    for stale_block in existing_blocks[len(segments):]:
        stale_block.status = "cancelled"
        stale_block.google_sync_status = "stale"
        stale_block.google_sync_error = "Google calendar event no longer needs this continuation segment"
        stale_block.updated_at = now
        session.add(stale_block)

    session.commit()
    for block in blocks:
        session.refresh(block)
        _upsert_import_mapping(session, block, busy_event, now)
    session.commit()

    for block in blocks:
        record_audit_log(
            session,
            actor="user",
            module="calendar",
            action="import_google_event_to_planner",
            object_type="time_block",
            object_id=block.id,
            after={
                "google_calendar_id": busy_event.google_calendar_id,
                "google_event_id": busy_event.google_event_id,
                "busy_event_id": busy_event.id,
                "title": block.title,
            },
        )
    record_system_log(
        session,
        level="info",
        module="calendar",
        message="Google event imported into Planner",
        details={"time_block_ids": [block.id for block in blocks], "busy_event_id": busy_event.id, "google_event_id": busy_event.google_event_id},
    )
    return blocks


def busy_event_to_time_block(
    session: Session,
    busy_event: GoogleBusyEvent,
    *,
    timezone_name: str = DEFAULT_TIMEZONE,
) -> TimeBlock:
    blocks = busy_event_to_time_blocks(session, busy_event, timezone_name=timezone_name)
    return blocks[0]


def import_busy_event_as_time_block(session: Session, busy_event_id: int) -> TimeBlock:
    busy_event = session.get(GoogleBusyEvent, busy_event_id)
    if busy_event is None:
        raise LookupError("Google busy event not found")
    return busy_event_to_time_block(session, busy_event)


def import_all_busy_events_as_time_blocks(session: Session) -> GooglePlannerImportResult:
    result = GooglePlannerImportResult()
    busy_events = session.exec(
        select(GoogleBusyEvent)
        .where(GoogleBusyEvent.status.notin_(["cancelled", "filtered", "ignored", "archived"]))
        .order_by(GoogleBusyEvent.start_time.asc(), GoogleBusyEvent.created_at.asc())
    ).all()

    for busy_event in busy_events:
        existing_count = len(_existing_imported_blocks(session, busy_event))
        try:
            blocks = busy_event_to_time_blocks(session, busy_event)
        except ValueError as exc:
            result.skipped += 1
            if str(exc) == HIDDEN_GOOGLE_EVENT_MESSAGE:
                continue
            if existing_count:
                result.updated += retire_busy_event_for_filter(session, busy_event)
                session.commit()
            result.errors.append(f"{busy_event.summary or busy_event.google_event_id}: {exc}")
            continue
        except Exception as exc:
            result.skipped += 1
            result.errors.append(f"{busy_event.summary or busy_event.google_event_id}: {exc}")
            continue

        result.imported += max(0, len(blocks) - existing_count)
        result.updated += min(existing_count, len(blocks))
        result.time_blocks.extend(TimeBlockRead.model_validate(block) for block in blocks)

    record_system_log(
        session,
        level="warning" if result.errors else "info",
        module="calendar",
        message="Google busy events imported into Planner",
        details=result.model_dump(),
    )
    return result
