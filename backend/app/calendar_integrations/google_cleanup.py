from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlmodel import Field, SQLModel, Session, select

from ..core.audit_log import record_audit_log
from ..core.system_log import record_system_log
from ..models import GoogleBusyEvent, utc_now
from .google_busy_import import cancel_imported_blocks_for_google_event


VISIBLE_BUSY_STATUSES = {"confirmed", "opaque"}
IGNORED_STATUSES = {"ignored", "archived", "filtered", "cancelled"}


class GoogleCalendarCleanupSummary(SQLModel):
    stale_private_events_count: int = 0
    ignored_events_count: int = 0
    old_busy_events_count: int = 0
    visible_busy_events_count: int = 0
    last_checked_at: datetime = Field(default_factory=utc_now)


class GoogleCalendarCleanupResult(SQLModel):
    status: str = "ok"
    archived_private_events: int = 0
    ignored_events: int = 0
    unignored_events: int = 0
    summary: GoogleCalendarCleanupSummary


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _is_private_or_hidden(event: GoogleBusyEvent) -> bool:
    summary = (event.summary or "").strip().lower()
    raw = (event.raw_json or "").lower()
    return summary in {"private event", "private", "busy"} or "defaultvisibility" in raw or '"visibility": "private"' in raw or '"visibility":"private"' in raw


def _visible_events(session: Session) -> list[GoogleBusyEvent]:
    return list(session.exec(select(GoogleBusyEvent).where(GoogleBusyEvent.status.notin_(list(IGNORED_STATUSES)))).all())


def get_google_cleanup_summary(session: Session, *, private_days: int = 0, old_days: int = 60) -> GoogleCalendarCleanupSummary:
    now = utc_now()
    private_cutoff = now - timedelta(days=private_days)
    old_cutoff = now - timedelta(days=old_days)
    visible = _visible_events(session)
    ignored = list(session.exec(select(GoogleBusyEvent).where(GoogleBusyEvent.status.in_(["ignored", "archived"]))).all())
    stale_private = [
        event
        for event in visible
        if _is_private_or_hidden(event) and (_aware(event.start_time) or now) <= private_cutoff
    ]
    old_busy = [
        event
        for event in visible
        if (_aware(event.last_seen_at) or _aware(event.created_at) or now) < old_cutoff
    ]
    return GoogleCalendarCleanupSummary(
        stale_private_events_count=len(stale_private),
        ignored_events_count=len(ignored),
        old_busy_events_count=len(old_busy),
        visible_busy_events_count=len(visible),
        last_checked_at=now,
    )


def archive_stale_private_events(session: Session, *, private_days: int = 0) -> GoogleCalendarCleanupResult:
    now = utc_now()
    cutoff = now - timedelta(days=private_days)
    archived = 0
    for event in _visible_events(session):
        if not _is_private_or_hidden(event):
            continue
        if (_aware(event.start_time) or now) > cutoff:
            continue
        event.status = "archived"
        event.updated_at = now
        session.add(event)
        cancel_imported_blocks_for_google_event(
            session,
            event,
            status="archived",
            message="Hidden by Calendar Cleanup in Life Assistant. The Google event was not deleted.",
            now=now,
        )
        archived += 1
    session.commit()
    record_audit_log(session, actor="user", module="calendar", action="archive_stale_private_google_events", object_type="google_busy_event", after={"archived": archived})
    record_system_log(session, level="info", module="calendar", message="Calendar cleanup archived stale private Google events locally", details={"archived": archived})
    return GoogleCalendarCleanupResult(archived_private_events=archived, summary=get_google_cleanup_summary(session))


def ignore_google_busy_event(session: Session, event_id: int) -> GoogleCalendarCleanupResult:
    event = session.get(GoogleBusyEvent, event_id)
    if event is None:
        raise LookupError("Google busy event not found")
    now = utc_now()
    event.status = "ignored"
    event.updated_at = now
    session.add(event)
    cancel_imported_blocks_for_google_event(
        session,
        event,
        status="ignored",
        message="Ignored locally in Life Assistant. The Google event was not deleted.",
        now=now,
    )
    session.commit()
    record_audit_log(session, actor="user", module="calendar", action="ignore_google_busy_event", object_type="google_busy_event", object_id=event.id, after={"status": event.status})
    return GoogleCalendarCleanupResult(ignored_events=1, summary=get_google_cleanup_summary(session))


def unignore_google_busy_event(session: Session, event_id: int) -> GoogleCalendarCleanupResult:
    event = session.get(GoogleBusyEvent, event_id)
    if event is None:
        raise LookupError("Google busy event not found")
    event.status = "confirmed"
    event.updated_at = utc_now()
    session.add(event)
    session.commit()
    record_audit_log(session, actor="user", module="calendar", action="unignore_google_busy_event", object_type="google_busy_event", object_id=event.id, after={"status": event.status})
    return GoogleCalendarCleanupResult(unignored_events=1, summary=get_google_cleanup_summary(session))


def run_google_cleanup(session: Session) -> GoogleCalendarCleanupResult:
    return archive_stale_private_events(session)
