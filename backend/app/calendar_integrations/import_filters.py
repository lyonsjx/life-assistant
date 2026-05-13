from __future__ import annotations

from sqlmodel import Session, select

from ..models import GoogleBusyEvent, GoogleCalendarImportFilter


def _normalize(value: str | None) -> str:
    return (value or "").strip().casefold()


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
    filters = matching_calendar_filters(session, calendar_id=calendar_id, calendar_name=calendar_name)
    if not filters:
        return True, None

    normalized_summary = _normalize(summary)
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
