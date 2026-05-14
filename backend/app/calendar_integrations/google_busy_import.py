from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
import json
from typing import Protocol
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from ..core.feature_flags import is_feature_enabled
from ..core.system_log import record_system_log
from ..models import CalendarIntegration, CalendarSyncMapping, GoogleBusyEvent, GoogleBusyEventRead, GoogleBusyImportResult, TimeBlock, utc_now
from .calendar_errors import is_not_found_error, is_sync_token_gone_error, record_calendar_error
from .google_sync import get_access_token_for_integration, get_connected_google_integration
from .import_filters import apply_google_calendar_import_filters, google_event_allowed_by_import_filters


DEFAULT_TIMEZONE = "America/Toronto"


class GoogleBusyClientProtocol(Protocol):
    def list_calendars(self) -> list[dict]: ...
    def list_events(
        self,
        calendar_id: str,
        *,
        time_min: datetime | None = None,
        time_max: datetime | None = None,
        sync_token: str | None = None,
        page_token: str | None = None,
    ) -> dict: ...
    def refresh_access_token(self, refresh_token: str) -> dict: ...


def parse_google_datetime(value: dict, key: str, *, timezone_name: str = DEFAULT_TIMEZONE) -> tuple[datetime, bool]:
    raw = value.get(key, {})
    if raw.get("dateTime"):
        text = str(raw["dateTime"]).replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(ZoneInfo(timezone_name)).replace(tzinfo=None)
        return parsed, False
    if raw.get("date"):
        parsed_date = date.fromisoformat(str(raw["date"]))
        return datetime.combine(parsed_date, time.min), True
    raise ValueError(f"Google event is missing {key}")


def display_summary_for_event(event: dict, calendar_name: str | None) -> str:
    summary = event.get("summary")
    if isinstance(summary, str) and summary.strip():
        return summary.strip()
    calendar_label = calendar_name or "Google Calendar"
    if event.get("visibility") == "private":
        return f"Private event: {calendar_label}"
    return f"Busy: {calendar_label}"


def imported_blocks_for_google_event(session: Session, busy_event: GoogleBusyEvent) -> list[TimeBlock]:
    blocks: dict[int, TimeBlock] = {}
    if busy_event.id is not None:
        for block in session.exec(
            select(TimeBlock).where(
                TimeBlock.source_type == "google_calendar",
                TimeBlock.source_id == busy_event.id,
            )
        ).all():
            if block.id is not None:
                blocks[block.id] = block

    for block in session.exec(
        select(TimeBlock).where(
            TimeBlock.source_type == "google_calendar",
            TimeBlock.google_calendar_event_id == busy_event.google_event_id,
        )
    ).all():
        if block.id is not None:
            blocks[block.id] = block
    return list(blocks.values())


def mappings_for_google_event(session: Session, *, calendar_id: str, event_id: str) -> list[CalendarSyncMapping]:
    return list(
        session.exec(
            select(CalendarSyncMapping).where(
                CalendarSyncMapping.provider == "google",
                CalendarSyncMapping.google_calendar_id == calendar_id,
                CalendarSyncMapping.google_event_id == event_id,
                CalendarSyncMapping.sync_direction == "google_to_app",
                CalendarSyncMapping.local_object_type == "time_block",
            )
        ).all()
    )


def cancel_imported_blocks_for_google_event(
    session: Session,
    busy_event: GoogleBusyEvent,
    *,
    status: str,
    message: str,
    now: datetime,
) -> None:
    for block in imported_blocks_for_google_event(session, busy_event):
        block.status = "cancelled"
        block.google_sync_status = status
        block.google_sync_error = message
        block.updated_at = now
        session.add(block)

    for mapping in mappings_for_google_event(session, calendar_id=busy_event.google_calendar_id, event_id=busy_event.google_event_id):
        mapping.status = status
        mapping.error_message = message
        mapping.updated_at = now
        session.add(mapping)


def upsert_busy_event(
    session: Session,
    *,
    calendar_id: str,
    calendar_name: str | None,
    event: dict,
) -> tuple[GoogleBusyEvent | None, str]:
    event_id = event.get("id")
    if not event_id:
        return None, "skipped"
    existing = session.exec(
        select(GoogleBusyEvent).where(
            GoogleBusyEvent.google_calendar_id == calendar_id,
            GoogleBusyEvent.google_event_id == str(event_id),
        )
    ).first()
    now = utc_now()
    status = str(event.get("status") or "confirmed")
    if status == "cancelled":
        if existing is None:
            return None, "skipped"
        existing.status = "cancelled"
        existing.last_seen_at = now
        existing.updated_at = now
        existing.raw_json = json.dumps(event, default=str, sort_keys=True)
        session.add(existing)
        cancel_imported_blocks_for_google_event(
            session,
            existing,
            status="cancelled",
            message="Google Calendar event was cancelled",
            now=now,
        )
        return existing, "cancelled"

    start_time, all_day = parse_google_datetime(event, "start")
    end_time, _ = parse_google_datetime(event, "end")
    summary = display_summary_for_event(event, calendar_name)
    if existing is None:
        busy_event = GoogleBusyEvent(
            google_calendar_id=calendar_id,
            google_event_id=str(event_id),
            calendar_name=calendar_name,
            summary=summary,
            start_time=start_time,
            end_time=end_time,
            all_day=all_day,
            transparency=str(event.get("transparency") or "opaque"),
            status=status,
            raw_json=json.dumps(event, default=str, sort_keys=True),
            last_seen_at=now,
        )
        session.add(busy_event)
        return busy_event, "imported"

    existing.calendar_name = calendar_name
    existing.summary = summary
    existing.start_time = start_time
    existing.end_time = end_time
    existing.all_day = all_day
    existing.transparency = str(event.get("transparency") or "opaque")
    existing.status = status
    existing.raw_json = json.dumps(event, default=str, sort_keys=True)
    existing.last_seen_at = now
    existing.updated_at = now
    session.add(existing)
    return existing, "updated"


def retire_filtered_google_event(
    session: Session,
    *,
    calendar_id: str,
    event: dict,
) -> bool:
    event_id = event.get("id")
    if not event_id:
        return False
    existing = session.exec(
        select(GoogleBusyEvent).where(
            GoogleBusyEvent.google_calendar_id == calendar_id,
            GoogleBusyEvent.google_event_id == str(event_id),
        )
    ).first()
    if existing is None:
        return False

    now = utc_now()
    existing.status = "filtered"
    existing.last_seen_at = now
    existing.updated_at = now
    existing.raw_json = json.dumps(event, default=str, sort_keys=True)
    session.add(existing)

    cancel_imported_blocks_for_google_event(
        session,
        existing,
        status="filtered",
        message="Filtered by Google Calendar import filter",
        now=now,
    )

    return True


def import_google_busy_events(
    session: Session,
    *,
    start: date | None = None,
    end: date | None = None,
    client: GoogleBusyClientProtocol | None = None,
) -> GoogleBusyImportResult:
    result = GoogleBusyImportResult()
    if not is_feature_enabled(session, "google_busy_import_enabled", default=True):
        result.errors.append("Google busy import is disabled by feature flag")
        return result

    integration = get_connected_google_integration(session)
    _, google_client = get_access_token_for_integration(integration, client)

    time_min = datetime.combine(start or date.today(), time.min).replace(tzinfo=timezone.utc)
    time_max = datetime.combine(end or (date.today() + timedelta(days=30)), time.max).replace(tzinfo=timezone.utc)

    try:
        calendars = google_client.list_calendars()
        importable = [
            calendar
            for calendar in calendars
            if calendar.get("id")
            and calendar.get("id") != integration.life_assistant_calendar_id
            and not calendar.get("deleted", False)
        ]
        allow_sync_token_storage = len(importable) == 1
        use_sync_token = integration.busy_sync_token if allow_sync_token_storage else None
        for calendar in importable:
            calendar_id = str(calendar["id"])
            calendar_name = str(calendar.get("summary") or calendar_id)
            calendar_summary = {
                "calendar_id": calendar_id,
                "calendar_name": calendar_name,
                "access_role": calendar.get("accessRole"),
                "hidden": bool(calendar.get("hidden", False)),
                "selected": calendar.get("selected"),
                "imported": 0,
                "updated": 0,
                "cancelled": 0,
                "skipped": 0,
                "filtered": 0,
                "errors": [],
            }
            result.calendars.append(calendar_summary)
            page_token: str | None = None
            try:
                while True:
                    payload = google_client.list_events(
                        calendar_id,
                        time_min=time_min,
                        time_max=time_max,
                        sync_token=use_sync_token,
                        page_token=page_token,
                    )
                    if isinstance(payload, list):
                        payload = {"items": payload}

                    for event in payload.get("items", []):
                        summary = display_summary_for_event(event, calendar_name)
                        allowed, _ = google_event_allowed_by_import_filters(
                            session,
                            calendar_id=calendar_id,
                            calendar_name=calendar_name,
                            summary=summary,
                        )
                        if not allowed:
                            retire_filtered_google_event(session, calendar_id=calendar_id, event=event)
                            result.skipped += 1
                            calendar_summary["skipped"] += 1
                            calendar_summary["filtered"] += 1
                            continue
                        saved, status = upsert_busy_event(session, calendar_id=calendar_id, calendar_name=calendar_name, event=event)
                        if status == "imported":
                            result.imported += 1
                            calendar_summary["imported"] += 1
                        elif status == "updated":
                            result.updated += 1
                            calendar_summary["updated"] += 1
                        elif status == "cancelled":
                            result.cancelled += 1
                            calendar_summary["cancelled"] += 1
                        else:
                            result.skipped += 1
                            calendar_summary["skipped"] += 1
                        if saved is not None:
                            session.flush()
                            result.busy_events.append(GoogleBusyEventRead.model_validate(saved))

                    page_token = payload.get("nextPageToken")
                    if not page_token:
                        if allow_sync_token_storage and payload.get("nextSyncToken"):
                            integration.busy_sync_token = str(payload["nextSyncToken"])
                        break
            except Exception as exc:
                if use_sync_token and is_sync_token_gone_error(exc):
                    integration.busy_sync_token = None
                    use_sync_token = None
                    result.full_sync = True
                    page_token = None
                    while True:
                        payload = google_client.list_events(calendar_id, time_min=time_min, time_max=time_max, sync_token=None, page_token=page_token)
                        if isinstance(payload, list):
                            payload = {"items": payload}
                        for event in payload.get("items", []):
                            summary = display_summary_for_event(event, calendar_name)
                            allowed, _ = google_event_allowed_by_import_filters(
                                session,
                                calendar_id=calendar_id,
                                calendar_name=calendar_name,
                                summary=summary,
                            )
                            if not allowed:
                                retire_filtered_google_event(session, calendar_id=calendar_id, event=event)
                                result.skipped += 1
                                calendar_summary["skipped"] += 1
                                calendar_summary["filtered"] += 1
                                continue
                            saved, status = upsert_busy_event(session, calendar_id=calendar_id, calendar_name=calendar_name, event=event)
                            if status == "imported":
                                result.imported += 1
                                calendar_summary["imported"] += 1
                            elif status == "updated":
                                result.updated += 1
                                calendar_summary["updated"] += 1
                            elif status == "cancelled":
                                result.cancelled += 1
                                calendar_summary["cancelled"] += 1
                            else:
                                result.skipped += 1
                                calendar_summary["skipped"] += 1
                            if saved is not None:
                                session.flush()
                                result.busy_events.append(GoogleBusyEventRead.model_validate(saved))
                        page_token = payload.get("nextPageToken")
                        if not page_token:
                            if allow_sync_token_storage and payload.get("nextSyncToken"):
                                integration.busy_sync_token = str(payload["nextSyncToken"])
                            break
                elif is_not_found_error(exc):
                    message = f"Skipped inaccessible Google calendar {calendar_name}: {exc}"
                    result.errors.append(message)
                    calendar_summary["errors"].append(str(exc))
                    record_system_log(
                        session,
                        level="warning",
                        module="calendar",
                        message="Google busy calendar skipped",
                        details={"calendar_id": calendar_id, "calendar_name": calendar_name, "error": str(exc)},
                    )
                    continue
                else:
                    message = f"Skipped Google calendar {calendar_name}: {exc}"
                    result.errors.append(message)
                    calendar_summary["errors"].append(str(exc))
                    record_system_log(
                        session,
                        level="warning",
                        module="calendar",
                        message="Google busy calendar import failed",
                        details={"calendar_id": calendar_id, "calendar_name": calendar_name, "error": str(exc)},
                    )
                    continue
        if not allow_sync_token_storage:
            integration.busy_sync_token = None

        apply_google_calendar_import_filters(session)
        integration.last_busy_import_at = utc_now()
        integration.status = "connected"
        integration.last_error = "; ".join(result.errors)[:4000] if result.errors else None
        integration.updated_at = utc_now()
        session.add(integration)
        session.commit()
        record_system_log(session, level="warning" if result.errors else "info", module="calendar", message="Google busy events imported", details=result.model_dump())
        return result
    except Exception as exc:
        # Preserve the connected account. A sync/import failure should not force
        # the user through OAuth again unless token refresh itself is impossible.
        integration.status = "connected"
        integration.last_error = str(exc)
        integration.updated_at = utc_now()
        session.add(integration)
        session.commit()
        result.errors.append(str(exc))
        record_calendar_error(
            session,
            message="Google busy event import failed",
            error=exc,
            source_object_type="calendar_integration",
            source_object_id=integration.id,
            create_review=True,
        )
        return result
