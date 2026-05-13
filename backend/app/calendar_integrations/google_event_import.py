from __future__ import annotations

from datetime import datetime, time
import json
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..core.system_log import record_system_log
from ..models import CalendarSyncMapping, GoogleBusyEvent, GooglePlannerImportResult, TimeBlock, TimeBlockRead, utc_now
from .event_mapping import remote_event_hash
from .google_sync import get_google_integration
from .import_filters import google_busy_event_allowed_by_import_filters


DEFAULT_TIMEZONE = "America/Toronto"


def _to_local(value: datetime, timezone_name: str = DEFAULT_TIMEZONE) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(ZoneInfo(timezone_name))


def _minutes_between(start: datetime, end: datetime) -> int:
    minutes = round((end - start).total_seconds() / 60)
    return min(1440, max(1, minutes))


def _existing_imported_block(session: Session, busy_event: GoogleBusyEvent) -> TimeBlock | None:
    if busy_event.id is not None:
        direct = session.exec(
            select(TimeBlock).where(
                TimeBlock.source_type == "google_calendar",
                TimeBlock.source_id == busy_event.id,
            )
        ).first()
        if direct is not None:
            return direct

    mapping = session.exec(
        select(CalendarSyncMapping).where(
            CalendarSyncMapping.provider == "google",
            CalendarSyncMapping.google_calendar_id == busy_event.google_calendar_id,
            CalendarSyncMapping.google_event_id == busy_event.google_event_id,
            CalendarSyncMapping.sync_direction == "google_to_app",
            CalendarSyncMapping.local_object_type == "time_block",
            CalendarSyncMapping.status.in_(["imported", "active"]),
        )
    ).first()
    if mapping is None:
        return None
    return session.get(TimeBlock, mapping.local_object_id)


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


def busy_event_to_time_block(
    session: Session,
    busy_event: GoogleBusyEvent,
    *,
    timezone_name: str = DEFAULT_TIMEZONE,
) -> TimeBlock:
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
    if busy_event.all_day:
        block_start = time(0, 0)
        block_end = time(23, 59)
        estimated_minutes = 1440
    elif end.date() != start.date() or end <= start:
        block_start = start.time().replace(second=0, microsecond=0)
        block_end = time(23, 59)
        estimated_minutes = _minutes_between(start, start.replace(hour=23, minute=59, second=0, microsecond=0))
    else:
        block_start = start.time().replace(second=0, microsecond=0)
        block_end = end.time().replace(second=0, microsecond=0)
        estimated_minutes = _minutes_between(start, end)

    existing = _existing_imported_block(session, busy_event)
    now = utc_now()
    if existing is None:
        block = TimeBlock(
            title=busy_event.summary or "Google calendar event",
            category="calendar",
            day_of_week=start.date().weekday(),
            date=start.date(),
            start_time=block_start,
            end_time=block_end,
            estimated_minutes=estimated_minutes,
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
        session.add(block)
        session.commit()
        session.refresh(block)
    else:
        block = existing
        block.title = busy_event.summary or block.title
        block.category = block.category or "calendar"
        block.day_of_week = start.date().weekday()
        block.date = start.date()
        block.start_time = block_start
        block.end_time = block_end
        block.estimated_minutes = estimated_minutes
        block.rigidity = "fixed"
        block.source_type = "google_calendar"
        block.source_id = busy_event.id
        block.sync_to_google_calendar = False
        block.google_sync_status = "imported"
        block.google_calendar_event_id = busy_event.google_event_id
        block.last_google_sync_at = busy_event.last_seen_at
        if block.status == "cancelled":
            block.status = "scheduled"
        block.updated_at = now
        session.add(block)
        session.commit()
        session.refresh(block)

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
    session.commit()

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
        details={"time_block_id": block.id, "busy_event_id": busy_event.id, "google_event_id": busy_event.google_event_id},
    )
    return block


def import_busy_event_as_time_block(session: Session, busy_event_id: int) -> TimeBlock:
    busy_event = session.get(GoogleBusyEvent, busy_event_id)
    if busy_event is None:
        raise LookupError("Google busy event not found")
    return busy_event_to_time_block(session, busy_event)


def import_all_busy_events_as_time_blocks(session: Session) -> GooglePlannerImportResult:
    result = GooglePlannerImportResult()
    busy_events = session.exec(
        select(GoogleBusyEvent)
        .where(GoogleBusyEvent.status.notin_(["cancelled", "filtered"]))
        .order_by(GoogleBusyEvent.start_time.asc(), GoogleBusyEvent.created_at.asc())
    ).all()

    for busy_event in busy_events:
        existing = _existing_imported_block(session, busy_event)
        try:
            block = busy_event_to_time_block(session, busy_event)
        except ValueError as exc:
            result.skipped += 1
            result.errors.append(f"{busy_event.summary or busy_event.google_event_id}: {exc}")
            continue
        except Exception as exc:
            result.skipped += 1
            result.errors.append(f"{busy_event.summary or busy_event.google_event_id}: {exc}")
            continue

        if existing is None:
            result.imported += 1
        else:
            result.updated += 1
        result.time_blocks.append(TimeBlockRead.model_validate(block))

    record_system_log(
        session,
        level="warning" if result.errors else "info",
        module="calendar",
        message="Google busy events imported into Planner",
        details=result.model_dump(),
    )
    return result
