from __future__ import annotations

import json

from sqlalchemy import or_
from sqlmodel import Session, select

from ..models import CalendarSyncMapping, GoogleBusyEvent, GoogleCalendarImportFilter, ReviewItem, ScheduleConflict, TimeBlock, utc_now

INACTIVE_TIME_BLOCK_STATUSES = {"cancelled", "skipped", "completed", "archived"}


def _normalize(value: str | None) -> str:
    return (value or "").strip().casefold()


def _is_private_placeholder(value: str | None) -> bool:
    normalized = _normalize(value)
    return normalized == "private event" or normalized.startswith("private event:")


def matching_calendar_filters(
    session: Session,
    *,
    calendar_id: str | None,
    calendar_name: str | None,
) -> list[GoogleCalendarImportFilter]:
    normalized_id = _normalize(calendar_id)
    normalized_name = _normalize(calendar_name)
    filters = session.exec(select(GoogleCalendarImportFilter).where(GoogleCalendarImportFilter.enabled == True)).all()  # noqa: E712
    matched: list[GoogleCalendarImportFilter] = []
    for import_filter in filters:
        filter_id = _normalize(import_filter.calendar_id)
        filter_name = _normalize(import_filter.calendar_name)
        if filter_id and normalized_id and filter_id == normalized_id:
            matched.append(import_filter)
            continue
        if filter_name and normalized_name and filter_name == normalized_name:
            matched.append(import_filter)
    return matched


def google_event_allowed_by_import_filters(
    session: Session,
    *,
    calendar_id: str | None,
    calendar_name: str | None,
    summary: str | None,
) -> tuple[bool, str | None]:
    """Return whether an event should import under user-defined calendar filters.

    Calendars without matching filters are unrestricted. Once a calendar has one
    or more filters, an event title must match at least one filter.
    """
    normalized_summary = _normalize(summary)
    if _is_private_placeholder(summary):
        return False, "Private Google Calendar placeholder events are not imported as Planner blocks."

    filters = matching_calendar_filters(session, calendar_id=calendar_id, calendar_name=calendar_name)
    if not filters:
        return True, None

    for import_filter in filters:
        needle = _normalize(import_filter.title_contains)
        if needle and needle in normalized_summary:
            return True, None

    calendar_label = calendar_name or calendar_id or "Google Calendar"
    allowed_titles = ", ".join(f'"{item.title_contains}"' for item in filters if item.title_contains.strip())
    return False, f'{calendar_label} import filter only allows titles containing {allowed_titles or "a configured phrase"}.'


def google_busy_event_allowed_by_import_filters(session: Session, busy_event: GoogleBusyEvent) -> tuple[bool, str | None]:
    return google_event_allowed_by_import_filters(
        session,
        calendar_id=busy_event.google_calendar_id,
        calendar_name=busy_event.calendar_name,
        summary=busy_event.summary,
    )


def _raw_google_status(busy_event: GoogleBusyEvent) -> str:
    if not busy_event.raw_json:
        return "confirmed"
    try:
        payload = json.loads(busy_event.raw_json)
    except Exception:
        return "confirmed"
    if isinstance(payload, dict):
        return str(payload.get("status") or "confirmed")
    return "confirmed"


def _imported_blocks_for_busy_event(session: Session, busy_event: GoogleBusyEvent) -> list[TimeBlock]:
    clauses = [TimeBlock.google_calendar_event_id == busy_event.google_event_id]
    if busy_event.id is not None:
        clauses.append(TimeBlock.source_id == busy_event.id)
    statement = select(TimeBlock).where(
        TimeBlock.source_type == "google_calendar",
        or_(*clauses),
    )
    blocks = session.exec(statement).all()
    by_id: dict[int, TimeBlock] = {}
    for block in blocks:
        if block.id is not None:
            by_id[block.id] = block
    return list(by_id.values())


def _mappings_for_busy_event(session: Session, busy_event: GoogleBusyEvent) -> list[CalendarSyncMapping]:
    return list(
        session.exec(
            select(CalendarSyncMapping).where(
                CalendarSyncMapping.provider == "google",
                CalendarSyncMapping.google_calendar_id == busy_event.google_calendar_id,
                CalendarSyncMapping.google_event_id == busy_event.google_event_id,
                CalendarSyncMapping.sync_direction == "google_to_app",
                CalendarSyncMapping.local_object_type == "time_block",
            )
        ).all()
    )


def _resolve_conflicts_for_block(session: Session, block: TimeBlock) -> None:
    if block.id is None:
        return
    now = utc_now()
    conflicts = session.exec(
        select(ScheduleConflict).where(
            ScheduleConflict.status == "open",
            (ScheduleConflict.related_time_block_id == block.id)
            | ((ScheduleConflict.source_object_type == "time_block") & (ScheduleConflict.source_object_id == block.id)),
        )
    ).all()
    for conflict in conflicts:
        conflict.status = "resolved"
        conflict.resolved_at = now
        session.add(conflict)
        review = session.exec(
            select(ReviewItem).where(
                ReviewItem.source_module == "scheduling",
                ReviewItem.source_object_type == "schedule_conflict",
                ReviewItem.source_object_id == conflict.id,
                ReviewItem.status == "open",
            )
        ).first()
        if review is not None:
            review.status = "resolved"
            review.resolved_at = now
            session.add(review)


def resolve_conflicts_for_inactive_time_blocks(session: Session) -> int:
    resolved_count = 0
    conflicts = session.exec(
        select(ScheduleConflict).where(
            ScheduleConflict.status == "open",
            (ScheduleConflict.related_time_block_id != None) | (ScheduleConflict.source_object_type == "time_block"),  # noqa: E711
        )
    ).all()
    for conflict in conflicts:
        block: TimeBlock | None = None
        if conflict.related_time_block_id is not None:
            block = session.get(TimeBlock, conflict.related_time_block_id)
        if block is None and conflict.source_object_type == "time_block" and conflict.source_object_id is not None:
            block = session.get(TimeBlock, conflict.source_object_id)
        if block is None or block.status not in INACTIVE_TIME_BLOCK_STATUSES:
            continue
        _resolve_conflicts_for_block(session, block)
        resolved_count += 1
    return resolved_count


def retire_busy_event_for_filter(session: Session, busy_event: GoogleBusyEvent) -> int:
    now = utc_now()
    busy_event.status = "filtered"
    busy_event.updated_at = now
    session.add(busy_event)

    block_count = 0
    for block in _imported_blocks_for_busy_event(session, busy_event):
        if block.status != "cancelled":
            block_count += 1
        block.status = "cancelled"
        block.google_sync_status = "filtered"
        block.google_sync_error = "Filtered by Google Calendar import filter"
        block.updated_at = now
        session.add(block)
        _resolve_conflicts_for_block(session, block)

    for mapping in _mappings_for_busy_event(session, busy_event):
        mapping.status = "filtered"
        mapping.error_message = "Filtered by Google Calendar import filter"
        mapping.updated_at = now
        session.add(mapping)

    return block_count


def restore_busy_event_after_filter_change(session: Session, busy_event: GoogleBusyEvent) -> None:
    if busy_event.status != "filtered":
        return
    now = utc_now()
    busy_event.status = _raw_google_status(busy_event)
    busy_event.updated_at = now
    session.add(busy_event)

    for block in _imported_blocks_for_busy_event(session, busy_event):
        if block.google_sync_status != "filtered":
            continue
        block.status = "scheduled"
        block.google_sync_status = "imported"
        block.google_sync_error = None
        block.updated_at = now
        session.add(block)

    for mapping in _mappings_for_busy_event(session, busy_event):
        if mapping.status != "filtered":
            continue
        mapping.status = "imported"
        mapping.error_message = None
        mapping.updated_at = now
        session.add(mapping)


def apply_google_calendar_import_filters(session: Session) -> dict[str, int]:
    summary = {"events_filtered": 0, "blocks_cancelled": 0, "events_restored": 0, "conflicts_resolved": 0}
    busy_events = session.exec(select(GoogleBusyEvent)).all()
    for busy_event in busy_events:
        allowed, _ = google_busy_event_allowed_by_import_filters(session, busy_event)
        if allowed:
            if busy_event.status == "filtered":
                restore_busy_event_after_filter_change(session, busy_event)
                summary["events_restored"] += 1
            continue
        if busy_event.status != "filtered":
            summary["events_filtered"] += 1
        summary["blocks_cancelled"] += retire_busy_event_for_filter(session, busy_event)
    return summary


def retire_unwanted_google_import_blocks(session: Session) -> dict[str, int]:
    """Keep schedule reads free of Google placeholders and filtered leftovers.

    This is intentionally conservative: it only cancels imported Google
    TimeBlocks that are provably private placeholders, or blocks whose saved
    busy event now fails the configured import filters. It never deletes user
    data, and it leaves the source records/mappings available for audit.
    """
    summary = apply_google_calendar_import_filters(session)
    now = utc_now()
    orphaned_private_blocks = session.exec(
        select(TimeBlock).where(
            TimeBlock.status != "cancelled",
        )
    ).all()
    for block in orphaned_private_blocks:
        if not _is_private_placeholder(block.title):
            continue
        looks_like_imported_google_block = (
            block.source_type == "google_calendar"
            or block.google_sync_status in {"imported", "filtered", "stale", "hidden"}
            or (bool(block.google_calendar_event_id) and not block.sync_to_google_calendar)
        )
        if not looks_like_imported_google_block:
            continue
        block.status = "cancelled"
        block.google_sync_status = "filtered"
        block.google_sync_error = "Private Google Calendar placeholder events are hidden from Planner"
        block.updated_at = now
        session.add(block)
        _resolve_conflicts_for_block(session, block)
        summary["blocks_cancelled"] += 1

    summary["conflicts_resolved"] += resolve_conflicts_for_inactive_time_blocks(session)
    return summary
