from __future__ import annotations

from collections.abc import Generator
from datetime import date, datetime, time, timedelta, timezone

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.calendar_integrations.event_mapping import time_block_to_google_event
from app.calendar_integrations.google_busy_import import import_google_busy_events, parse_google_datetime
from app.calendar_integrations.google_client import GoogleCalendarClient
from app.calendar_integrations.google_event_import import import_all_busy_events_as_time_blocks, import_busy_event_as_time_block
from app.calendar_integrations.google_cleanup import archive_stale_private_events, get_google_cleanup_summary
from app.calendar_integrations.google_oauth import decrypt_token, encrypt_token, get_google_oauth_config
from app.calendar_integrations.routes import cleanup_google_calendar_imported_blocks, delete_google_calendar_import_filter
from app.calendar_integrations.google_sync import delete_google_event_for_time_block, sync_selected_time_blocks, sync_time_block_to_google
from app.calendar_integrations.import_filters import apply_google_calendar_import_filters
from app.models import CalendarIntegration, CalendarSyncMapping, GoogleBusyEvent, GoogleCalendarImportFilter, ReviewItem, ScheduleConflict, SystemLog, TimeBlock
from app.scheduling.conflict_detection import detect_schedule_conflicts


class FakeGoogleCalendarClient:
    def __init__(
        self,
        fail: bool = False,
        missing_update: bool = False,
        missing_delete: bool = False,
        events_payload: dict | None = None,
        events_pages: dict[str | None, dict] | None = None,
        sync_token_error_once: bool = False,
        calendars: list[dict] | None = None,
        fail_event_calendar_ids: set[str] | None = None,
    ) -> None:
        self.fail = fail
        self.missing_update = missing_update
        self.missing_delete = missing_delete
        self.events_payload = events_payload or {"items": [], "nextSyncToken": "sync-next"}
        self.events_pages = events_pages
        self.sync_token_error_once = sync_token_error_once
        self.calendars = calendars
        self.fail_event_calendar_ids = fail_event_calendar_ids or set()
        self.list_event_calls: list[tuple[str, str | None]] = []
        self.list_event_page_calls: list[tuple[str, str | None, str | None]] = []
        self.created: list[dict] = []
        self.updated: list[tuple[str, str, dict]] = []
        self.deleted: list[tuple[str, str]] = []
        self.refreshed = False

    def create_event(self, calendar_id: str, event: dict) -> dict:
        if self.fail:
            raise RuntimeError("google unavailable")
        self.created.append(event)
        return {"id": f"event-{len(self.created)}", **event}

    def update_event(self, calendar_id: str, event_id: str, event: dict) -> dict:
        if self.fail:
            raise RuntimeError("google unavailable")
        if self.missing_update:
            self.missing_update = False
            raise RuntimeError("404 not found")
        self.updated.append((calendar_id, event_id, event))
        return {"id": event_id, **event}

    def delete_event(self, calendar_id: str, event_id: str) -> None:
        if self.fail:
            raise RuntimeError("google unavailable")
        if self.missing_delete:
            raise RuntimeError("404 not found")
        self.deleted.append((calendar_id, event_id))

    def refresh_access_token(self, refresh_token: str) -> dict:
        self.refreshed = True
        return {"access_token": "refreshed-access", "expires_in": 3600}

    def list_calendars(self) -> list[dict]:
        return self.calendars or [
            {"id": "primary", "summary": "Personal"},
            {"id": "life-calendar", "summary": "Life Assistant"},
        ]

    def list_events(
        self,
        calendar_id: str,
        *,
        time_min: datetime | None = None,
        time_max: datetime | None = None,
        sync_token: str | None = None,
        page_token: str | None = None,
    ) -> dict:
        self.list_event_calls.append((calendar_id, sync_token))
        self.list_event_page_calls.append((calendar_id, sync_token, page_token))
        if calendar_id in self.fail_event_calendar_ids:
            raise RuntimeError('{"error": {"code": 404, "message": "Not Found"}}')
        if sync_token and self.sync_token_error_once:
            self.sync_token_error_once = False
            raise RuntimeError("410 Gone")
        if self.events_pages is not None:
            return self.events_pages[page_token]
        return self.events_payload


@pytest.fixture
def session(monkeypatch: pytest.MonkeyPatch) -> Generator[Session, None, None]:
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "client-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "client-secret")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", "http://localhost:8000/calendar/google/callback")
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as db_session:
        db_session.add(
            CalendarIntegration(
                provider="google",
                status="connected",
                google_account_email="person@example.com",
                access_token_encrypted=encrypt_token("access-token"),
                refresh_token_encrypted=encrypt_token("refresh-token"),
                life_assistant_calendar_id="life-calendar",
            )
        )
        db_session.commit()
        yield db_session


def add_time_block(session: Session, *, title: str = "Lower A") -> TimeBlock:
    block = TimeBlock(
        title=title,
        category="training",
        date=date(2026, 5, 11),
        start_time=time(18, 0),
        end_time=time(19, 0),
        estimated_minutes=60,
        priority="high",
        rigidity="anchored",
        recurrence="none",
        status="scheduled",
        sync_to_google_calendar=True,
    )
    session.add(block)
    session.commit()
    session.refresh(block)
    return block


def test_mapping_time_block_to_google_event_payload(session: Session) -> None:
    block = add_time_block(session, title="Quality run")
    payload = time_block_to_google_event(block, timezone_name="America/Toronto")

    assert payload["summary"] == "Quality run"
    assert payload["start"]["dateTime"].startswith("2026-05-11T18:00:00")
    assert payload["end"]["dateTime"].startswith("2026-05-11T19:00:00")
    assert payload["extendedProperties"]["private"]["life_assistant_object_type"] == "time_block"
    assert payload["extendedProperties"]["private"]["life_assistant_object_id"] == str(block.id)
    assert payload["extendedProperties"]["private"]["life_assistant_source_module"] == "training"
    assert "Generated by Life Assistant" in payload["description"]
    assert payload["transparency"] == "opaque"


def test_google_client_url_encodes_calendar_ids(session: Session) -> None:
    client = GoogleCalendarClient("access-token")

    url = client._calendar_url("en.canadian#holiday@group.v.calendar.google.com", "/events")

    assert "%23" in url
    assert "%40" in url
    assert "#holiday" not in url


def test_google_client_lists_hidden_paginated_calendars() -> None:
    client = GoogleCalendarClient("access-token")
    calls: list[dict] = []

    def fake_request(method: str, url: str, **kwargs: object) -> dict:
        calls.append(kwargs.get("params") or {})
        if len(calls) == 1:
            return {"items": [{"id": "primary"}], "nextPageToken": "page-2"}
        return {"items": [{"id": "hidden", "hidden": True}]}

    client._request = fake_request  # type: ignore[method-assign]

    calendars = client.list_calendars()

    assert [calendar["id"] for calendar in calendars] == ["primary", "hidden"]
    assert calls[0]["showHidden"] == "true"
    assert calls[1]["pageToken"] == "page-2"


def test_google_token_decrypts_legacy_client_secret_after_stable_key_added(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "client-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "legacy-client-secret")
    monkeypatch.setenv("CALENDAR_TOKEN_ENCRYPTION_KEY", "")
    monkeypatch.setenv("LIFE_ASSISTANT_TOKEN_KEY", "")
    monkeypatch.setenv("ENCRYPTION_KEY", "")
    legacy_config = get_google_oauth_config()
    encrypted = encrypt_token("refresh-token", legacy_config)

    monkeypatch.setenv("ENCRYPTION_KEY", "stable-production-key")
    new_config = get_google_oauth_config()

    assert new_config.encryption_secret == "stable-production-key"
    assert decrypt_token(encrypted, new_config) == "refresh-token"


def test_sync_avoids_duplicate_events(session: Session) -> None:
    block = add_time_block(session)
    fake_client = FakeGoogleCalendarClient()

    first = sync_time_block_to_google(session, block, client=fake_client)
    second = sync_time_block_to_google(session, block, client=fake_client)

    assert first.google_event_id == second.google_event_id
    assert len(fake_client.created) == 1
    assert len(fake_client.updated) == 0
    mappings = session.exec(select(CalendarSyncMapping)).all()
    assert len(mappings) == 1


def test_sync_updates_existing_mapped_event(session: Session) -> None:
    block = add_time_block(session)
    fake_client = FakeGoogleCalendarClient()

    sync_time_block_to_google(session, block, client=fake_client)
    block.title = "Lower A updated"
    session.add(block)
    session.commit()
    sync_time_block_to_google(session, block, client=fake_client)

    assert len(fake_client.created) == 1
    assert len(fake_client.updated) == 1
    assert fake_client.updated[0][2]["summary"] == "Lower A updated"


def test_sync_recreates_missing_mapped_google_event(session: Session) -> None:
    block = add_time_block(session)
    fake_client = FakeGoogleCalendarClient()
    sync_time_block_to_google(session, block, client=fake_client)
    block.title = "Lower A recreated"
    session.add(block)
    session.commit()
    fake_client.missing_update = True

    sync_time_block_to_google(session, block, client=fake_client)

    mapping = session.exec(select(CalendarSyncMapping).where(CalendarSyncMapping.local_object_id == block.id)).first()
    assert mapping is not None
    assert mapping.google_event_id == "event-2"
    assert len(fake_client.created) == 2


def test_sync_error_marks_local_status(session: Session) -> None:
    block = add_time_block(session)
    fake_client = FakeGoogleCalendarClient(fail=True)

    with pytest.raises(RuntimeError):
        sync_time_block_to_google(session, block, client=fake_client)

    session.refresh(block)
    integration = session.exec(select(CalendarIntegration).where(CalendarIntegration.provider == "google")).first()
    assert block.google_sync_status == "error"
    assert integration is not None
    assert integration.status == "connected"
    assert integration.last_sync_status == "error"
    assert "google unavailable" in (integration.last_error or "")
    log = session.exec(select(SystemLog).where(SystemLog.module == "calendar", SystemLog.level == "error")).first()
    assert log is not None


def test_repeated_sync_failure_creates_review_item(session: Session) -> None:
    block = add_time_block(session)
    fake_client = FakeGoogleCalendarClient(fail=True)

    for _ in range(2):
        with pytest.raises(RuntimeError):
            sync_time_block_to_google(session, block, client=fake_client)

    review = session.exec(select(ReviewItem).where(ReviewItem.source_module == "calendar", ReviewItem.status == "open")).first()
    assert review is not None
    assert review.source_object_id == block.id


def test_token_refresh_path_is_used(session: Session) -> None:
    integration = session.exec(select(CalendarIntegration).where(CalendarIntegration.provider == "google")).one()
    integration.token_expiry = datetime.now(timezone.utc) - timedelta(minutes=1)
    session.add(integration)
    session.commit()
    block = add_time_block(session)
    fake_client = FakeGoogleCalendarClient()

    sync_time_block_to_google(session, block, client=fake_client)

    session.refresh(integration)
    assert fake_client.refreshed is True
    assert decrypt_token(integration.access_token_encrypted) == "refreshed-access"


def test_delete_mapped_event(session: Session) -> None:
    block = add_time_block(session)
    fake_client = FakeGoogleCalendarClient()
    sync_time_block_to_google(session, block, client=fake_client)

    deleted = delete_google_event_for_time_block(session, block, client=fake_client)

    mapping = session.exec(select(CalendarSyncMapping).where(CalendarSyncMapping.local_object_id == block.id)).first()
    session.refresh(block)
    assert deleted is True
    assert fake_client.deleted == [("life-calendar", "event-1")]
    assert mapping is not None
    assert mapping.status == "deleted"
    assert block.google_calendar_event_id is None
    assert block.google_sync_status == "not_synced"


def test_delete_missing_mapped_event_marks_mapping_deleted(session: Session) -> None:
    block = add_time_block(session)
    fake_client = FakeGoogleCalendarClient()
    sync_time_block_to_google(session, block, client=fake_client)
    fake_client.missing_delete = True

    deleted = delete_google_event_for_time_block(session, block, client=fake_client)

    mapping = session.exec(select(CalendarSyncMapping).where(CalendarSyncMapping.local_object_id == block.id)).first()
    assert deleted is True
    assert mapping is not None
    assert mapping.status == "deleted"


def test_google_sync_preserves_local_source_of_truth(session: Session) -> None:
    block = add_time_block(session, title="Study block")
    fake_client = FakeGoogleCalendarClient()
    sync_time_block_to_google(session, block, client=fake_client)
    fake_client.updated.clear()

    block.title = "Study block from Life Assistant"
    session.add(block)
    session.commit()
    result = sync_selected_time_blocks(session, client=fake_client)

    session.refresh(block)
    assert result.synced == 1
    assert block.title == "Study block from Life Assistant"
    assert fake_client.updated[0][2]["summary"] == "Study block from Life Assistant"


def google_event_payload(*, transparency: str = "opaque", event_id: str = "busy-1") -> dict:
    return {
        "items": [
            {
                "id": event_id,
                "summary": "External appointment",
                "status": "confirmed",
                "transparency": transparency,
                "start": {"dateTime": "2026-05-11T18:30:00-04:00"},
                "end": {"dateTime": "2026-05-11T19:30:00-04:00"},
            }
        ],
        "nextSyncToken": "sync-next",
    }


def google_all_day_event_payload() -> dict:
    return {
        "items": [
            {
                "id": "all-day-1",
                "summary": "All-day thing",
                "status": "confirmed",
                "start": {"date": "2026-05-11"},
                "end": {"date": "2026-05-12"},
            }
        ],
        "nextSyncToken": "sync-next",
    }


def test_google_datetime_is_stored_as_local_wall_clock_time() -> None:
    parsed, all_day = parse_google_datetime({"start": {"dateTime": "2026-05-11T18:30:00-04:00"}}, "start")
    parsed_utc, utc_all_day = parse_google_datetime({"start": {"dateTime": "2026-05-11T22:30:00Z"}}, "start")

    assert all_day is False
    assert parsed.tzinfo is None
    assert parsed.date() == date(2026, 5, 11)
    assert parsed.time() == time(18, 30)
    assert utc_all_day is False
    assert parsed_utc.tzinfo is None
    assert parsed_utc.time() == time(18, 30)


def test_busy_event_import_stores_google_busy_event(session: Session) -> None:
    fake_client = FakeGoogleCalendarClient(events_payload=google_event_payload())

    result = import_google_busy_events(session, start=date(2026, 5, 11), end=date(2026, 5, 12), client=fake_client)

    saved = session.exec(select(GoogleBusyEvent).where(GoogleBusyEvent.google_event_id == "busy-1")).first()
    assert result.imported == 1
    assert saved is not None
    assert saved.summary == "External appointment"


def test_busy_import_paginates_calendar_events(session: Session) -> None:
    pages = {
        None: {
            "items": [
                {
                    "id": "page-1-event",
                    "summary": "First page",
                    "status": "confirmed",
                    "start": {"dateTime": "2026-05-11T10:00:00-04:00"},
                    "end": {"dateTime": "2026-05-11T11:00:00-04:00"},
                }
            ],
            "nextPageToken": "page-2",
        },
        "page-2": {
            "items": [
                {
                    "id": "page-2-event",
                    "summary": "Second page",
                    "status": "confirmed",
                    "start": {"dateTime": "2026-05-11T12:00:00-04:00"},
                    "end": {"dateTime": "2026-05-11T13:00:00-04:00"},
                }
            ],
            "nextSyncToken": "sync-next",
        },
    }
    fake_client = FakeGoogleCalendarClient(events_pages=pages)

    result = import_google_busy_events(session, start=date(2026, 5, 11), end=date(2026, 5, 12), client=fake_client)

    assert result.imported == 2
    assert fake_client.list_event_page_calls == [("primary", None, None), ("primary", None, "page-2")]
    assert result.calendars[0]["imported"] == 2


def test_all_day_google_event_keeps_calendar_date(session: Session) -> None:
    fake_client = FakeGoogleCalendarClient(events_payload=google_all_day_event_payload())
    import_google_busy_events(session, start=date(2026, 5, 11), end=date(2026, 5, 12), client=fake_client)
    saved = session.exec(select(GoogleBusyEvent).where(GoogleBusyEvent.google_event_id == "all-day-1")).one()

    block = import_busy_event_as_time_block(session, saved.id or 0)

    assert block.date == date(2026, 5, 11)
    assert block.start_time == time(0, 0)
    assert block.end_time == time(23, 59)


def test_private_google_placeholder_event_is_filtered(session: Session) -> None:
    fake_client = FakeGoogleCalendarClient(
        calendars=[
            {"id": "primary", "summary": "Personal"},
            {"id": "life-calendar", "summary": "Life Assistant"},
        ],
        events_payload={
            "items": [
                {
                    "id": "private-1",
                    "status": "confirmed",
                    "visibility": "private",
                    "start": {"dateTime": "2026-05-11T15:00:00-04:00"},
                    "end": {"dateTime": "2026-05-11T16:00:00-04:00"},
                }
            ],
            "nextSyncToken": "sync-next",
        },
    )

    result = import_google_busy_events(session, start=date(2026, 5, 11), end=date(2026, 5, 12), client=fake_client)

    assert result.imported == 0
    assert result.skipped == 1
    assert result.calendars[0]["filtered"] == 1
    assert session.exec(select(GoogleBusyEvent).where(GoogleBusyEvent.google_event_id == "private-1")).first() is None


def test_existing_private_google_placeholder_block_is_cancelled(session: Session) -> None:
    busy_event = GoogleBusyEvent(
        google_calendar_id="school-calendar",
        google_event_id="school-private-1",
        calendar_name="james.lyons@torontomu.ca",
        summary="Private event: james.lyons@torontomu.ca",
        start_time=datetime(2026, 5, 11, 9, 0),
        end_time=datetime(2026, 5, 11, 10, 0),
    )
    session.add(busy_event)
    session.commit()
    session.refresh(busy_event)
    block = TimeBlock(
        title="Private event: james.lyons@torontomu.ca",
        category="calendar",
        date=date(2026, 5, 11),
        day_of_week=0,
        start_time=time(9, 0),
        end_time=time(10, 0),
        estimated_minutes=60,
        priority="medium",
        rigidity="fixed",
        recurrence="none",
        status="scheduled",
        source_type="google_calendar",
        source_id=busy_event.id,
        google_sync_status="imported",
        google_calendar_event_id=busy_event.google_event_id,
    )
    session.add(block)
    session.commit()
    fake_client = FakeGoogleCalendarClient(
        calendars=[
            {"id": "school-calendar", "summary": "james.lyons@torontomu.ca"},
            {"id": "life-calendar", "summary": "Life Assistant"},
        ],
        events_payload={"items": [], "nextSyncToken": "sync-next"},
    )

    import_google_busy_events(session, start=date(2026, 5, 11), end=date(2026, 5, 12), client=fake_client)

    session.refresh(busy_event)
    session.refresh(block)
    assert busy_event.status == "filtered"
    assert block.status == "cancelled"
    assert block.google_sync_status == "filtered"


def test_cleanup_imported_blocks_hides_orphaned_private_placeholder(session: Session) -> None:
    block = TimeBlock(
        title="Private event: james.lyons@torontomu.ca",
        category="calendar",
        date=date(2026, 5, 11),
        day_of_week=0,
        start_time=time(9, 0),
        end_time=time(10, 0),
        estimated_minutes=60,
        priority="medium",
        rigidity="fixed",
        recurrence="none",
        status="scheduled",
        source_type="google_calendar",
        source_id=None,
        google_sync_status="imported",
        google_calendar_event_id="orphaned-private",
    )
    session.add(block)
    session.commit()
    session.refresh(block)
    conflict = ScheduleConflict(
        date=block.date,
        conflict_type="overlap",
        severity="warning",
        title="Private event overlaps with work",
        description="A stale private calendar placeholder overlaps with a planned block.",
        source_module="scheduling",
        source_object_type="time_block",
        source_object_id=block.id,
        related_time_block_id=block.id,
        status="open",
    )
    session.add(conflict)
    session.commit()
    session.refresh(conflict)
    review = ReviewItem(
        source_module="scheduling",
        source_object_type="schedule_conflict",
        source_object_id=conflict.id,
        title=conflict.title,
        description=conflict.description,
        severity="warning",
        status="open",
    )
    session.add(review)
    session.commit()
    session.refresh(review)

    summary = cleanup_google_calendar_imported_blocks(session)

    session.refresh(block)
    session.refresh(conflict)
    session.refresh(review)
    assert summary["blocks_cancelled"] == 1
    assert block.status == "cancelled"
    assert block.google_sync_status == "filtered"
    assert conflict.status == "resolved"
    assert review.status == "resolved"


def test_cleanup_imported_blocks_hides_legacy_private_placeholder_without_source_type(session: Session) -> None:
    block = TimeBlock(
        title="Private Event",
        category="calendar",
        date=date(2026, 5, 11),
        day_of_week=0,
        start_time=time(9, 0),
        end_time=time(10, 0),
        estimated_minutes=60,
        priority="medium",
        rigidity="fixed",
        recurrence="none",
        status="scheduled",
        source_type=None,
        google_sync_status="imported",
        google_calendar_event_id="legacy-private",
        sync_to_google_calendar=False,
    )
    session.add(block)
    session.commit()
    session.refresh(block)

    summary = cleanup_google_calendar_imported_blocks(session)

    session.refresh(block)
    assert summary["blocks_cancelled"] == 1
    assert block.status == "cancelled"
    assert block.google_sync_status == "filtered"
    assert block.google_sync_error == "Private Google Calendar placeholder events are hidden from Planner"


def test_cleanup_resolves_conflicts_for_already_hidden_google_blocks(session: Session) -> None:
    block = TimeBlock(
        title="Old imported calendar block",
        category="calendar",
        date=date(2026, 5, 11),
        day_of_week=0,
        start_time=time(9, 0),
        end_time=time(10, 0),
        estimated_minutes=60,
        priority="medium",
        rigidity="fixed",
        recurrence="none",
        status="skipped",
        source_type="google_calendar",
        google_sync_status="hidden",
        google_calendar_event_id="old-hidden-conflict",
    )
    session.add(block)
    session.commit()
    session.refresh(block)
    conflict = ScheduleConflict(
        date=block.date,
        conflict_type="overlap",
        severity="warning",
        title="Old hidden calendar block still conflicts",
        description="A stale hidden imported block should not keep warning.",
        source_module="scheduling",
        source_object_type="time_block",
        source_object_id=block.id,
        related_time_block_id=block.id,
        status="open",
    )
    session.add(conflict)
    session.commit()
    session.refresh(conflict)
    review = ReviewItem(
        source_module="scheduling",
        source_object_type="schedule_conflict",
        source_object_id=conflict.id,
        title=conflict.title,
        description=conflict.description,
        severity="warning",
        status="open",
    )
    session.add(review)
    session.commit()
    session.refresh(review)

    summary = cleanup_google_calendar_imported_blocks(session)

    session.refresh(conflict)
    session.refresh(review)
    assert summary["conflicts_resolved"] == 1
    assert conflict.status == "resolved"
    assert review.status == "resolved"


def test_planner_import_skips_and_retires_existing_private_google_placeholder(session: Session) -> None:
    busy_event = GoogleBusyEvent(
        google_calendar_id="school-calendar",
        google_event_id="school-private-import-all",
        calendar_name="james.lyons@torontomu.ca",
        summary="Private event: james.lyons@torontomu.ca",
        status="confirmed",
        start_time=datetime(2026, 5, 11, 9, 0),
        end_time=datetime(2026, 5, 11, 10, 0),
    )
    session.add(busy_event)
    session.commit()
    session.refresh(busy_event)
    block = TimeBlock(
        title="Private event: james.lyons@torontomu.ca",
        category="calendar",
        date=date(2026, 5, 11),
        day_of_week=0,
        start_time=time(9, 0),
        end_time=time(10, 0),
        estimated_minutes=60,
        priority="medium",
        rigidity="fixed",
        recurrence="none",
        status="scheduled",
        source_type="google_calendar",
        source_id=busy_event.id,
        google_sync_status="imported",
        google_calendar_event_id=busy_event.google_event_id,
    )
    session.add(block)
    session.commit()

    result = import_all_busy_events_as_time_blocks(session)

    session.refresh(busy_event)
    session.refresh(block)
    assert result.skipped == 1
    assert result.updated == 1
    assert busy_event.status == "filtered"
    assert block.status == "cancelled"
    assert block.google_sync_status == "filtered"


def test_transparent_real_world_event_imports_to_planner(session: Session) -> None:
    fake_client = FakeGoogleCalendarClient(
        events_payload={
            "items": [
                {
                    "id": "concert-1",
                    "summary": "Dethklok & Amon Amarth",
                    "status": "confirmed",
                    "transparency": "transparent",
                    "start": {"dateTime": "2026-05-11T20:00:00-04:00"},
                    "end": {"dateTime": "2026-05-11T23:00:00-04:00"},
                }
            ],
            "nextSyncToken": "sync-next",
        }
    )
    import_google_busy_events(session, start=date(2026, 5, 11), end=date(2026, 5, 12), client=fake_client)
    saved = session.exec(select(GoogleBusyEvent).where(GoogleBusyEvent.google_event_id == "concert-1")).one()

    block = import_busy_event_as_time_block(session, saved.id or 0)

    assert block.title == "Dethklok & Amon Amarth"
    assert block.date == date(2026, 5, 11)
    assert block.start_time == time(20, 0)


def test_transparent_holiday_calendar_event_still_skips_planner_import(session: Session) -> None:
    fake_client = FakeGoogleCalendarClient(
        calendars=[
            {"id": "en.canadian#holiday@group.v.calendar.google.com", "summary": "Canadian Holidays"},
            {"id": "life-calendar", "summary": "Life Assistant"},
        ],
        events_payload={
            "items": [
                {
                    "id": "victoria-day",
                    "summary": "Victoria Day",
                    "status": "confirmed",
                    "transparency": "transparent",
                    "start": {"date": "2026-05-18"},
                    "end": {"date": "2026-05-19"},
                }
            ],
            "nextSyncToken": "sync-next",
        },
    )
    import_google_busy_events(session, start=date(2026, 5, 18), end=date(2026, 5, 19), client=fake_client)
    saved = session.exec(select(GoogleBusyEvent).where(GoogleBusyEvent.google_event_id == "victoria-day")).one()

    with pytest.raises(ValueError, match="Holiday/birthday"):
        import_busy_event_as_time_block(session, saved.id or 0)


def test_calendar_import_filter_only_allows_matching_titles_for_calendar(session: Session) -> None:
    session.add(GoogleCalendarImportFilter(calendar_name="City Pool Schedule", title_contains="Lumps"))
    session.commit()
    fake_client = FakeGoogleCalendarClient(
        calendars=[
            {"id": "city-pool", "summary": "City Pool Schedule"},
            {"id": "life-calendar", "summary": "Life Assistant"},
        ],
        events_payload={
            "items": [
                {
                    "id": "lumps-1",
                    "summary": "Lumps lane swim",
                    "status": "confirmed",
                    "start": {"dateTime": "2026-05-11T06:00:00-04:00"},
                    "end": {"dateTime": "2026-05-11T07:00:00-04:00"},
                },
                {
                    "id": "corey-1",
                    "summary": "Corey lane swim",
                    "status": "confirmed",
                    "start": {"dateTime": "2026-05-11T07:00:00-04:00"},
                    "end": {"dateTime": "2026-05-11T08:00:00-04:00"},
                },
            ],
            "nextSyncToken": "sync-next",
        },
    )

    result = import_google_busy_events(session, start=date(2026, 5, 11), end=date(2026, 5, 12), client=fake_client)

    assert result.imported == 1
    assert result.skipped == 1
    assert result.calendars[0]["filtered"] == 1
    assert session.exec(select(GoogleBusyEvent).where(GoogleBusyEvent.google_event_id == "lumps-1")).first() is not None
    assert session.exec(select(GoogleBusyEvent).where(GoogleBusyEvent.google_event_id == "corey-1")).first() is None


def test_calendar_import_filter_does_not_affect_other_calendars(session: Session) -> None:
    session.add(GoogleCalendarImportFilter(calendar_name="City Pool Schedule", title_contains="Lumps"))
    session.commit()
    fake_client = FakeGoogleCalendarClient(
        calendars=[
            {"id": "primary", "summary": "James Lyons"},
            {"id": "life-calendar", "summary": "Life Assistant"},
        ],
        events_payload={
            "items": [
                {
                    "id": "concert-2",
                    "summary": "Dethklok concert",
                    "status": "confirmed",
                    "start": {"dateTime": "2026-05-11T20:00:00-04:00"},
                    "end": {"dateTime": "2026-05-11T23:00:00-04:00"},
                },
                {
                    "id": "flight-1",
                    "summary": "Flight to Nashville",
                    "status": "confirmed",
                    "start": {"dateTime": "2026-05-12T09:00:00-04:00"},
                    "end": {"dateTime": "2026-05-12T11:00:00-04:00"},
                },
            ],
            "nextSyncToken": "sync-next",
        },
    )

    result = import_google_busy_events(session, start=date(2026, 5, 11), end=date(2026, 5, 12), client=fake_client)

    assert result.imported == 2
    assert result.skipped == 0
    assert session.exec(select(GoogleBusyEvent).where(GoogleBusyEvent.google_event_id == "concert-2")).first() is not None
    assert session.exec(select(GoogleBusyEvent).where(GoogleBusyEvent.google_event_id == "flight-1")).first() is not None


def test_calendar_import_filter_retires_existing_non_matching_planner_blocks(session: Session) -> None:
    payload = {
        "items": [
            {
                "id": "lumps-existing",
                "summary": "Lumps lane swim",
                "status": "confirmed",
                "start": {"dateTime": "2026-05-11T06:00:00-04:00"},
                "end": {"dateTime": "2026-05-11T07:00:00-04:00"},
            },
            {
                "id": "corey-existing",
                "summary": "Corey lane swim",
                "status": "confirmed",
                "start": {"dateTime": "2026-05-11T07:00:00-04:00"},
                "end": {"dateTime": "2026-05-11T08:00:00-04:00"},
            },
        ],
        "nextSyncToken": "sync-next",
    }
    fake_client = FakeGoogleCalendarClient(
        calendars=[
            {"id": "city-pool", "summary": "City Pool Schedule"},
            {"id": "life-calendar", "summary": "Life Assistant"},
        ],
        events_payload=payload,
    )
    import_google_busy_events(session, start=date(2026, 5, 11), end=date(2026, 5, 12), client=fake_client)
    first_planner_import = import_all_busy_events_as_time_blocks(session)
    assert first_planner_import.imported == 2

    session.add(GoogleCalendarImportFilter(calendar_name="City Pool Schedule", title_contains="Lumps"))
    session.commit()
    second_busy_import = import_google_busy_events(session, start=date(2026, 5, 11), end=date(2026, 5, 12), client=fake_client)
    second_planner_import = import_all_busy_events_as_time_blocks(session)

    corey_event = session.exec(select(GoogleBusyEvent).where(GoogleBusyEvent.google_event_id == "corey-existing")).one()
    corey_block = session.exec(select(TimeBlock).where(TimeBlock.source_type == "google_calendar", TimeBlock.source_id == corey_event.id)).one()
    assert second_busy_import.calendars[0]["filtered"] == 1
    assert corey_event.status == "filtered"
    assert corey_block.status == "cancelled"
    assert corey_block.google_sync_status == "filtered"
    assert second_planner_import.updated == 1
    assert all(block.title != "Corey lane swim" for block in second_planner_import.time_blocks)


def test_disabling_calendar_import_filter_restores_filtered_planner_blocks(session: Session) -> None:
    payload = {
        "items": [
            {
                "id": "corey-restored",
                "summary": "Corey lane swim",
                "status": "confirmed",
                "start": {"dateTime": "2026-05-11T07:00:00-04:00"},
                "end": {"dateTime": "2026-05-11T08:00:00-04:00"},
            },
        ],
        "nextSyncToken": "sync-next",
    }
    calendars = [
        {"id": "city-pool", "summary": "City Pool Schedule"},
        {"id": "life-calendar", "summary": "Life Assistant"},
    ]
    import_google_busy_events(session, start=date(2026, 5, 11), end=date(2026, 5, 12), client=FakeGoogleCalendarClient(calendars=calendars, events_payload=payload))
    import_all_busy_events_as_time_blocks(session)

    import_filter = GoogleCalendarImportFilter(calendar_name="City Pool Schedule", title_contains="Lumps")
    session.add(import_filter)
    session.commit()
    apply_google_calendar_import_filters(session)
    filtered_block = session.exec(select(TimeBlock).where(TimeBlock.google_calendar_event_id == "corey-restored")).one()
    assert filtered_block.status == "cancelled"
    assert filtered_block.google_sync_status == "filtered"

    import_filter.enabled = False
    session.add(import_filter)
    session.commit()
    apply_google_calendar_import_filters(session)

    restored_event = session.exec(select(GoogleBusyEvent).where(GoogleBusyEvent.google_event_id == "corey-restored")).one()
    restored_block = session.exec(select(TimeBlock).where(TimeBlock.google_calendar_event_id == "corey-restored")).one()
    assert restored_event.status == "confirmed"
    assert restored_block.status == "scheduled"
    assert restored_block.google_sync_status == "imported"
    assert restored_block.google_sync_error is None


def test_deleting_calendar_import_filter_rechecks_filtered_planner_blocks(session: Session) -> None:
    busy_event = GoogleBusyEvent(
        google_calendar_id="city-pool",
        google_event_id="corey-delete-filter",
        calendar_name="City Pool Schedule",
        summary="Corey lane swim",
        status="confirmed",
        start_time=datetime(2026, 5, 11, 7, 0),
        end_time=datetime(2026, 5, 11, 8, 0),
    )
    session.add(busy_event)
    session.commit()
    session.refresh(busy_event)
    import_all_busy_events_as_time_blocks(session)

    import_filter = GoogleCalendarImportFilter(calendar_name="City Pool Schedule", title_contains="Lumps")
    session.add(import_filter)
    session.commit()
    session.refresh(import_filter)
    apply_google_calendar_import_filters(session)
    filtered_block = session.exec(select(TimeBlock).where(TimeBlock.google_calendar_event_id == "corey-delete-filter")).one()
    assert filtered_block.status == "cancelled"

    delete_google_calendar_import_filter(import_filter.id or 0, session)

    session.refresh(busy_event)
    session.refresh(filtered_block)
    assert busy_event.status == "confirmed"
    assert filtered_block.status == "scheduled"
    assert filtered_block.google_sync_status == "imported"
    assert filtered_block.google_sync_error is None


def test_calendar_import_filter_cleans_stored_events_not_returned_by_latest_pull(session: Session) -> None:
    initial_payload = {
        "items": [
            {
                "id": "lumps-stored",
                "summary": "Lumps lane swim",
                "status": "confirmed",
                "start": {"dateTime": "2026-05-11T06:00:00-04:00"},
                "end": {"dateTime": "2026-05-11T07:00:00-04:00"},
            },
            {
                "id": "corey-stored",
                "summary": "Corey lane swim",
                "status": "confirmed",
                "start": {"dateTime": "2026-05-11T07:00:00-04:00"},
                "end": {"dateTime": "2026-05-11T08:00:00-04:00"},
            },
        ],
        "nextSyncToken": "sync-next",
    }
    calendars = [
        {"id": "city-pool", "summary": "City Pool Schedule"},
        {"id": "life-calendar", "summary": "Life Assistant"},
    ]
    import_google_busy_events(session, start=date(2026, 5, 11), end=date(2026, 5, 12), client=FakeGoogleCalendarClient(calendars=calendars, events_payload=initial_payload))
    first_planner_import = import_all_busy_events_as_time_blocks(session)
    assert first_planner_import.imported == 2

    session.add(GoogleCalendarImportFilter(calendar_name="City Pool Schedule", title_contains="Lumps"))
    session.commit()
    empty_pull = import_google_busy_events(
        session,
        start=date(2026, 5, 11),
        end=date(2026, 5, 12),
        client=FakeGoogleCalendarClient(calendars=calendars, events_payload={"items": [], "nextSyncToken": "sync-next"}),
    )

    corey_event = session.exec(select(GoogleBusyEvent).where(GoogleBusyEvent.google_event_id == "corey-stored")).one()
    corey_block = session.exec(select(TimeBlock).where(TimeBlock.source_type == "google_calendar", TimeBlock.source_id == corey_event.id)).one()
    lumps_event = session.exec(select(GoogleBusyEvent).where(GoogleBusyEvent.google_event_id == "lumps-stored")).one()
    lumps_block = session.exec(select(TimeBlock).where(TimeBlock.source_type == "google_calendar", TimeBlock.source_id == lumps_event.id)).one()
    assert empty_pull.imported == 0
    assert corey_event.status == "filtered"
    assert corey_block.status == "cancelled"
    assert lumps_event.status == "confirmed"
    assert lumps_block.status == "scheduled"


def test_busy_event_can_be_imported_as_fixed_time_block(session: Session) -> None:
    fake_client = FakeGoogleCalendarClient(events_payload=google_event_payload())
    import_google_busy_events(session, start=date(2026, 5, 11), end=date(2026, 5, 12), client=fake_client)
    saved = session.exec(select(GoogleBusyEvent).where(GoogleBusyEvent.google_event_id == "busy-1")).one()

    block = import_busy_event_as_time_block(session, saved.id or 0)

    assert block.title == "External appointment"
    assert block.category == "calendar"
    assert block.date == date(2026, 5, 11)
    assert block.start_time == time(18, 30)
    assert block.end_time == time(19, 30)
    assert block.rigidity == "fixed"
    assert block.source_type == "google_calendar"
    assert block.source_id == saved.id
    assert block.sync_to_google_calendar is False
    assert block.google_sync_status == "imported"
    mapping = session.exec(select(CalendarSyncMapping).where(CalendarSyncMapping.local_object_id == block.id)).one()
    assert mapping.sync_direction == "google_to_app"
    assert mapping.status == "imported"
    assert mapping.google_event_id == "busy-1"


def test_overnight_google_event_imports_as_two_planner_segments(session: Session) -> None:
    fake_client = FakeGoogleCalendarClient(
        calendars=[
            {"id": "city-pool", "summary": "City Pool Schedule"},
            {"id": "life-calendar", "summary": "Life Assistant"},
        ],
        events_payload={
            "items": [
                {
                    "id": "lumps-overnight",
                    "summary": "Lumps",
                    "status": "confirmed",
                    "start": {"dateTime": "2026-05-15T22:00:00-04:00"},
                    "end": {"dateTime": "2026-05-16T03:30:00-04:00"},
                }
            ],
            "nextSyncToken": "sync-next",
        },
    )
    import_google_busy_events(session, start=date(2026, 5, 15), end=date(2026, 5, 16), client=fake_client)

    result = import_all_busy_events_as_time_blocks(session)

    blocks = sorted(result.time_blocks, key=lambda block: (block.date, block.start_time))
    assert result.imported == 2
    assert [block.title for block in blocks] == ["Lumps", "Lumps"]
    assert blocks[0].date == date(2026, 5, 15)
    assert blocks[0].start_time == time(22, 0)
    assert blocks[0].end_time == time(23, 59)
    assert blocks[1].date == date(2026, 5, 16)
    assert blocks[1].start_time == time(0, 0)
    assert blocks[1].end_time == time(3, 30)

    second_result = import_all_busy_events_as_time_blocks(session)
    persisted_blocks = session.exec(select(TimeBlock).where(TimeBlock.source_type == "google_calendar")).all()
    assert second_result.imported == 0
    assert second_result.updated == 2
    assert len(persisted_blocks) == 2


def test_filtered_overnight_google_event_cancels_all_planner_segments(session: Session) -> None:
    calendars = [
        {"id": "city-pool", "summary": "City Pool Schedule"},
        {"id": "life-calendar", "summary": "Life Assistant"},
    ]
    payload = {
        "items": [
            {
                "id": "corey-overnight",
                "summary": "Corey",
                "status": "confirmed",
                "start": {"dateTime": "2026-05-15T22:00:00-04:00"},
                "end": {"dateTime": "2026-05-16T03:30:00-04:00"},
            }
        ],
        "nextSyncToken": "sync-next",
    }
    import_google_busy_events(session, start=date(2026, 5, 15), end=date(2026, 5, 16), client=FakeGoogleCalendarClient(calendars=calendars, events_payload=payload))
    import_all_busy_events_as_time_blocks(session)
    assert len(session.exec(select(TimeBlock).where(TimeBlock.google_calendar_event_id == "corey-overnight")).all()) == 2

    session.add(GoogleCalendarImportFilter(calendar_name="City Pool Schedule", title_contains="Lumps"))
    session.commit()
    import_google_busy_events(session, start=date(2026, 5, 15), end=date(2026, 5, 16), client=FakeGoogleCalendarClient(calendars=calendars, events_payload=payload))

    blocks = session.exec(select(TimeBlock).where(TimeBlock.google_calendar_event_id == "corey-overnight")).all()
    assert len(blocks) == 2
    assert all(block.status == "cancelled" for block in blocks)
    assert all(block.google_sync_status == "filtered" for block in blocks)


def test_cancelled_overnight_google_event_cancels_all_planner_segments(session: Session) -> None:
    calendars = [
        {"id": "city-pool", "summary": "City Pool Schedule"},
        {"id": "life-calendar", "summary": "Life Assistant"},
    ]
    import_google_busy_events(
        session,
        start=date(2026, 5, 15),
        end=date(2026, 5, 16),
        client=FakeGoogleCalendarClient(
            calendars=calendars,
            events_payload={
                "items": [
                    {
                        "id": "cancelled-overnight",
                        "summary": "Lumps",
                        "status": "confirmed",
                        "start": {"dateTime": "2026-05-15T22:00:00-04:00"},
                        "end": {"dateTime": "2026-05-16T03:30:00-04:00"},
                    }
                ],
                "nextSyncToken": "sync-next",
            },
        ),
    )
    import_all_busy_events_as_time_blocks(session)

    result = import_google_busy_events(
        session,
        start=date(2026, 5, 15),
        end=date(2026, 5, 16),
        client=FakeGoogleCalendarClient(
            calendars=calendars,
            events_payload={
                "items": [
                    {
                        "id": "cancelled-overnight",
                        "status": "cancelled",
                        "start": {"dateTime": "2026-05-15T22:00:00-04:00"},
                        "end": {"dateTime": "2026-05-16T03:30:00-04:00"},
                    }
                ],
                "nextSyncToken": "sync-next",
            },
        ),
    )

    blocks = session.exec(select(TimeBlock).where(TimeBlock.google_calendar_event_id == "cancelled-overnight")).all()
    assert result.cancelled == 1
    assert len(blocks) == 2
    assert all(block.status == "cancelled" for block in blocks)
    assert all(block.google_sync_status == "cancelled" for block in blocks)


def test_busy_event_import_to_time_block_is_idempotent(session: Session) -> None:
    fake_client = FakeGoogleCalendarClient(events_payload=google_event_payload())
    import_google_busy_events(session, start=date(2026, 5, 11), end=date(2026, 5, 12), client=fake_client)
    saved = session.exec(select(GoogleBusyEvent).where(GoogleBusyEvent.google_event_id == "busy-1")).one()

    first = import_busy_event_as_time_block(session, saved.id or 0)
    second = import_busy_event_as_time_block(session, saved.id or 0)

    assert first.id == second.id
    blocks = session.exec(select(TimeBlock).where(TimeBlock.source_type == "google_calendar")).all()
    assert len(blocks) == 1


def test_all_busy_events_import_to_planner_is_idempotent(session: Session) -> None:
    fake_client = FakeGoogleCalendarClient(events_payload=google_event_payload())
    import_google_busy_events(session, start=date(2026, 5, 11), end=date(2026, 5, 12), client=fake_client)

    first = import_all_busy_events_as_time_blocks(session)
    second = import_all_busy_events_as_time_blocks(session)

    assert first.imported == 1
    assert first.updated == 0
    assert second.imported == 0
    assert second.updated == 1
    blocks = session.exec(select(TimeBlock).where(TimeBlock.source_type == "google_calendar")).all()
    assert len(blocks) == 1
    assert blocks[0].title == "External appointment"


def test_hidden_google_calendar_block_is_not_reimported(session: Session) -> None:
    fake_client = FakeGoogleCalendarClient(events_payload=google_event_payload(event_id="hide-me"))
    import_google_busy_events(session, start=date(2026, 5, 11), end=date(2026, 5, 12), client=fake_client)
    first = import_all_busy_events_as_time_blocks(session)
    assert first.imported == 1

    block = session.exec(select(TimeBlock).where(TimeBlock.google_calendar_event_id == "hide-me")).one()
    block.status = "cancelled"
    block.google_sync_status = "hidden"
    block.google_sync_error = "Hidden by user in Life Assistant"
    session.add(block)
    session.commit()

    second = import_all_busy_events_as_time_blocks(session)

    session.refresh(block)
    assert second.skipped == 1
    assert second.imported == 0
    assert second.updated == 0
    assert second.errors == []
    assert block.status == "cancelled"
    assert block.google_sync_status == "hidden"


def test_calendar_cleanup_archives_stale_private_events_locally(session: Session) -> None:
    busy_event = GoogleBusyEvent(
        google_calendar_id="school-calendar",
        google_event_id="private-leftover",
        calendar_name="School",
        summary="Private Event",
        start_time=datetime(2026, 5, 11, 9, 0, tzinfo=timezone.utc),
        end_time=datetime(2026, 5, 11, 10, 0, tzinfo=timezone.utc),
        status="confirmed",
        raw_json='{"visibility":"private"}',
    )
    session.add(busy_event)
    session.commit()
    session.refresh(busy_event)
    block = TimeBlock(
        title="Private Event",
        category="calendar",
        date=date(2026, 5, 11),
        day_of_week=0,
        start_time=time(9, 0),
        end_time=time(10, 0),
        estimated_minutes=60,
        priority="medium",
        rigidity="fixed",
        recurrence="none",
        status="scheduled",
        source_type="google_calendar",
        source_id=busy_event.id,
        google_sync_status="imported",
        google_calendar_event_id=busy_event.google_event_id,
    )
    session.add(block)
    session.commit()

    summary = get_google_cleanup_summary(session)
    result = archive_stale_private_events(session)

    session.refresh(busy_event)
    session.refresh(block)
    assert summary.stale_private_events_count == 1
    assert result.archived_private_events == 1
    assert busy_event.status == "archived"
    assert block.status == "cancelled"
    assert block.google_sync_status == "archived"


def test_life_assistant_google_calendar_event_cannot_import_back_to_planner(session: Session) -> None:
    busy_event = GoogleBusyEvent(
        google_calendar_id="life-calendar",
        google_event_id="app-event-1",
        calendar_name="Life Assistant",
        summary="Already local",
        start_time=datetime(2026, 5, 11, 18, 0, tzinfo=timezone.utc),
        end_time=datetime(2026, 5, 11, 19, 0, tzinfo=timezone.utc),
    )
    session.add(busy_event)
    session.commit()
    session.refresh(busy_event)

    with pytest.raises(ValueError, match="cannot be imported back"):
        import_busy_event_as_time_block(session, busy_event.id or 0)


def test_busy_event_overlap_creates_schedule_conflict(session: Session) -> None:
    add_time_block(session, title="Workout overlap")
    fake_client = FakeGoogleCalendarClient(events_payload=google_event_payload())
    import_google_busy_events(session, start=date(2026, 5, 11), end=date(2026, 5, 12), client=fake_client)

    conflicts = detect_schedule_conflicts(session, start_date=date(2026, 5, 11), end_date=date(2026, 5, 11))

    conflict = next(conflict for conflict in conflicts if conflict.source_module == "calendar" and conflict.conflict_type == "overlap")
    assert conflict.severity == "critical"
    assert session.exec(select(ScheduleConflict).where(ScheduleConflict.id == conflict.id)).first() is not None


def test_busy_import_410_sync_token_runs_full_sync(session: Session) -> None:
    integration = session.exec(select(CalendarIntegration).where(CalendarIntegration.provider == "google")).one()
    integration.busy_sync_token = "old-token"
    session.add(integration)
    session.commit()
    fake_client = FakeGoogleCalendarClient(events_payload=google_event_payload(event_id="busy-410"), sync_token_error_once=True)

    result = import_google_busy_events(session, start=date(2026, 5, 11), end=date(2026, 5, 12), client=fake_client)

    assert result.full_sync is True
    assert result.imported == 1
    session.refresh(integration)
    assert integration.busy_sync_token == "sync-next"


def test_busy_import_multiple_calendars_uses_full_range_not_shared_sync_token(session: Session) -> None:
    integration = session.exec(select(CalendarIntegration).where(CalendarIntegration.provider == "google")).one()
    integration.busy_sync_token = "old-token"
    session.add(integration)
    session.commit()
    fake_client = FakeGoogleCalendarClient(
        events_payload=google_event_payload(),
        calendars=[
            {"id": "primary", "summary": "Personal"},
            {"id": "team@example.com", "summary": "Team"},
            {"id": "life-calendar", "summary": "Life Assistant"},
        ],
    )

    result = import_google_busy_events(session, start=date(2026, 5, 11), end=date(2026, 5, 12), client=fake_client)

    assert result.imported == 2
    assert fake_client.list_event_calls == [("primary", None), ("team@example.com", None)]
    session.refresh(integration)
    assert integration.status == "connected"
    assert integration.busy_sync_token is None


def test_busy_import_skips_inaccessible_calendar_without_disconnect(session: Session) -> None:
    fake_client = FakeGoogleCalendarClient(
        events_payload=google_event_payload(),
        calendars=[
            {"id": "primary", "summary": "Personal"},
            {"id": "en.canadian#holiday@group.v.calendar.google.com", "summary": "Holidays"},
            {"id": "life-calendar", "summary": "Life Assistant"},
        ],
        fail_event_calendar_ids={"en.canadian#holiday@group.v.calendar.google.com"},
    )

    result = import_google_busy_events(session, start=date(2026, 5, 11), end=date(2026, 5, 12), client=fake_client)

    assert result.imported == 1
    assert len(result.errors) == 1
    assert "Holidays" in result.errors[0]
    integration = session.exec(select(CalendarIntegration).where(CalendarIntegration.provider == "google")).one()
    assert integration.status == "connected"


def test_transparent_google_events_do_not_create_busy_conflicts(session: Session) -> None:
    add_time_block(session, title="Workout no conflict")
    fake_client = FakeGoogleCalendarClient(events_payload=google_event_payload(transparency="transparent"))
    import_google_busy_events(session, start=date(2026, 5, 11), end=date(2026, 5, 12), client=fake_client)

    conflicts = detect_schedule_conflicts(session, start_date=date(2026, 5, 11), end_date=date(2026, 5, 11))

    assert not [conflict for conflict in conflicts if conflict.source_module == "calendar" and conflict.conflict_type == "overlap"]
