from __future__ import annotations

from datetime import datetime, timezone
from typing import Protocol

from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..core.feature_flags import is_feature_enabled
from ..core.system_log import record_system_log
from ..models import (
    CalendarIntegration,
    CalendarSyncMappingRead,
    CalendarSyncMapping,
    GoogleCalendarSyncResult,
    TimeBlock,
    utc_now,
)
from .calendar_errors import is_not_found_error, record_calendar_error
from .event_mapping import remote_event_hash, should_sync_time_block_by_default, time_block_local_hash, time_block_to_google_event
from .google_client import GoogleCalendarClient
from .google_oauth import get_google_oauth_config
from .token_store import load_access_token, load_refresh_token, store_google_tokens


class CalendarClientProtocol(Protocol):
    def create_event(self, calendar_id: str, event: dict) -> dict: ...
    def update_event(self, calendar_id: str, event_id: str, event: dict) -> dict: ...
    def delete_event(self, calendar_id: str, event_id: str) -> None: ...
    def refresh_access_token(self, refresh_token: str) -> dict: ...


def get_google_integration(session: Session) -> CalendarIntegration | None:
    return session.exec(select(CalendarIntegration).where(CalendarIntegration.provider == "google")).first()


def get_connected_google_integration(session: Session) -> CalendarIntegration:
    integration = get_google_integration(session)
    if integration is None or integration.status not in {"connected", "error"}:
        raise RuntimeError("Google Calendar is not connected")
    if not integration.life_assistant_calendar_id:
        raise RuntimeError("Life Assistant Google Calendar is not configured")
    return integration


def get_mapping(session: Session, block_id: int) -> CalendarSyncMapping | None:
    return session.exec(
        select(CalendarSyncMapping).where(
            CalendarSyncMapping.provider == "google",
            CalendarSyncMapping.local_object_type == "time_block",
            CalendarSyncMapping.local_object_id == block_id,
            CalendarSyncMapping.status == "active",
        )
    ).first()


def get_access_token_for_integration(integration: CalendarIntegration, client: CalendarClientProtocol | None = None) -> tuple[str, CalendarClientProtocol]:
    config = get_google_oauth_config()
    access_token = load_access_token(integration, config)
    refresh_token = load_refresh_token(integration, config)
    if not access_token:
        raise RuntimeError("Google access token is missing")
    google_client = client or GoogleCalendarClient(access_token, config)
    expiry = integration.token_expiry
    if expiry and expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    if expiry and expiry <= datetime.now(timezone.utc):
        if not refresh_token:
            raise RuntimeError("Google refresh token is missing")
        refreshed = google_client.refresh_access_token(refresh_token)
        access_token = refreshed.get("access_token")
        if not access_token:
            raise RuntimeError("Google token refresh did not return an access token")
        store_google_tokens(
            integration,
            access_token=access_token,
            refresh_token=refreshed.get("refresh_token") or refresh_token,
            expires_in=refreshed.get("expires_in"),
            config=config,
        )
        google_client = client or GoogleCalendarClient(access_token, config)
    return access_token, google_client


def sync_time_block_to_google(
    session: Session,
    block: TimeBlock,
    *,
    client: CalendarClientProtocol | None = None,
    timezone_name: str = "America/Toronto",
) -> CalendarSyncMapping:
    if block.id is None:
        raise RuntimeError("Time block must be saved before syncing")
    if not is_feature_enabled(session, "google_calendar_sync_enabled", default=True):
        block.google_sync_status = "disabled"
        block.google_sync_error = None
        session.add(block)
        session.commit()
        raise RuntimeError("Google Calendar sync is disabled by feature flag")
    integration = get_connected_google_integration(session)
    _, google_client = get_access_token_for_integration(integration, client)
    calendar_id = integration.life_assistant_calendar_id
    if calendar_id is None:
        raise RuntimeError("Life Assistant Google Calendar is not configured")

    event = time_block_to_google_event(block, timezone_name=timezone_name)
    local_hash = time_block_local_hash(block)
    remote_hash = remote_event_hash(event)
    mapping = get_mapping(session, block.id)

    try:
        block.google_sync_status = "syncing"
        block.google_sync_error = None
        session.add(block)
        session.commit()

        if mapping and mapping.last_local_hash == local_hash and mapping.google_event_id:
            block.google_sync_status = "synced"
            block.google_sync_error = None
            session.add(block)
            session.commit()
            return mapping

        if mapping and mapping.google_event_id:
            try:
                google_event = google_client.update_event(mapping.google_calendar_id, mapping.google_event_id, event)
            except Exception as exc:
                if not is_not_found_error(exc):
                    raise
                google_event = google_client.create_event(calendar_id, event)
            event_id = google_event.get("id") or mapping.google_event_id
            if not event_id:
                raise RuntimeError("Google did not return an event id")
            event_id = str(event_id)
        else:
            google_event = google_client.create_event(calendar_id, event)
            event_id = google_event.get("id")
            if not event_id:
                raise RuntimeError("Google did not return an event id")
            mapping = CalendarSyncMapping(
                provider="google",
                local_object_type="time_block",
                local_object_id=block.id,
                google_calendar_id=calendar_id,
                google_event_id=str(event_id),
                sync_direction="app_to_google",
                status="active",
            )

        now = utc_now()
        mapping.google_calendar_id = calendar_id
        mapping.google_event_id = str(event_id)
        mapping.last_synced_at = now
        mapping.last_local_hash = local_hash
        mapping.last_remote_hash = remote_hash
        mapping.status = "active"
        mapping.error_message = None
        mapping.updated_at = now
        block.google_calendar_event_id = str(event_id)
        block.google_sync_status = "synced"
        block.google_sync_error = None
        block.last_google_sync_at = now
        integration.last_sync_at = now
        integration.last_sync_status = "success"
        integration.last_error = None
        integration.updated_at = now
        session.add(mapping)
        session.add(block)
        session.add(integration)
        session.commit()
        session.refresh(mapping)
        record_audit_log(
            session,
            actor="sync",
            module="calendar",
            action="sync_time_block",
            object_type="time_block",
            object_id=block.id,
            after={"google_event_id": mapping.google_event_id, "calendar_id": calendar_id, "status": block.google_sync_status},
        )
        return mapping
    except Exception as exc:
        now = utc_now()
        block.google_sync_status = "error"
        block.google_sync_error = str(exc)
        integration.last_sync_at = now
        integration.last_sync_status = "error"
        integration.last_error = str(exc)
        integration.updated_at = now
        if mapping is not None:
            mapping.status = "error"
            mapping.error_message = str(exc)
            mapping.updated_at = now
            session.add(mapping)
        session.add(block)
        session.add(integration)
        session.commit()
        record_calendar_error(
            session,
            message=f"Google Calendar sync failed: {block.title}",
            error=exc,
            source_object_type="time_block",
            source_object_id=block.id,
            details={"time_block_id": block.id, "title": block.title},
        )
        raise


def sync_selected_time_blocks(session: Session, *, client: CalendarClientProtocol | None = None) -> GoogleCalendarSyncResult:
    result = GoogleCalendarSyncResult()
    if not is_feature_enabled(session, "google_calendar_sync_enabled", default=True):
        result.errors.append("Google Calendar sync is disabled by feature flag")
        return result
    existing_blocks = list(
        session.exec(
            select(TimeBlock).order_by(TimeBlock.date, TimeBlock.start_time)
        ).all()
    )
    for block in existing_blocks:
        if block.status in {"cancelled", "archived", "deleted"}:
            continue
        if not block.sync_to_google_calendar and should_sync_time_block_by_default(
            block.title,
            block.category,
            block.source_type,
            block.estimated_minutes,
        ):
            block.sync_to_google_calendar = True
            block.google_sync_status = "not_synced"
            block.updated_at = utc_now()
            session.add(block)
    session.commit()

    blocks = list(
        session.exec(
            select(TimeBlock)
            .where(TimeBlock.sync_to_google_calendar == True)  # noqa: E712
            .order_by(TimeBlock.date, TimeBlock.start_time)
        ).all()
    )
    for block in blocks:
        try:
            if block.status in {"cancelled", "archived", "deleted"}:
                if delete_google_event_for_time_block(session, block, client=client):
                    result.deleted += 1
                else:
                    result.skipped += 1
                continue
            mapping_before = get_mapping(session, block.id) if block.id is not None else None
            previous_hash = mapping_before.last_local_hash if mapping_before else None
            mapping = sync_time_block_to_google(session, block, client=client)
            if mapping_before and previous_hash == mapping.last_local_hash:
                result.skipped += 1
            else:
                result.synced += 1
            result.mappings.append(CalendarSyncMappingRead.model_validate(mapping))
        except Exception as exc:
            result.errors.append(f"{block.title}: {exc}")
    record_system_log(
        session,
        level="warning" if result.errors else "info",
        module="calendar",
        message="Google Calendar sync completed",
        details=result.model_dump(),
    )
    return result


def delete_google_event_for_time_block(
    session: Session,
    block: TimeBlock,
    *,
    client: CalendarClientProtocol | None = None,
) -> bool:
    if block.id is None:
        raise RuntimeError("Time block must be saved before deleting sync mapping")
    integration = get_connected_google_integration(session)
    _, google_client = get_access_token_for_integration(integration, client)
    mapping = get_mapping(session, block.id)
    if mapping is None:
        block.google_calendar_event_id = None
        block.google_sync_status = "not_synced"
        block.last_google_sync_at = utc_now()
        session.add(block)
        session.commit()
        return False
    try:
        google_client.delete_event(mapping.google_calendar_id, mapping.google_event_id)
    except Exception as exc:
        if is_not_found_error(exc):
            pass
        else:
            now = utc_now()
            block.google_sync_status = "error"
            block.google_sync_error = str(exc)
            mapping.status = "error"
            mapping.error_message = str(exc)
            mapping.updated_at = now
            integration.last_sync_at = now
            integration.last_sync_status = "error"
            integration.last_error = str(exc)
            integration.updated_at = now
            session.add(mapping)
            session.add(block)
            session.add(integration)
            session.commit()
            record_calendar_error(
                session,
                message=f"Google Calendar event delete failed: {block.title}",
                error=exc,
                source_object_type="time_block",
                source_object_id=block.id,
                details={"time_block_id": block.id, "title": block.title},
            )
            raise
    now = utc_now()
    mapping.status = "deleted"
    mapping.error_message = None
    mapping.updated_at = now
    block.google_calendar_event_id = None
    block.google_sync_status = "not_synced"
    block.google_sync_error = None
    block.last_google_sync_at = now
    integration.last_sync_at = now
    integration.last_sync_status = "success"
    integration.updated_at = now
    session.add(mapping)
    session.add(block)
    session.add(integration)
    session.commit()
    record_audit_log(
        session,
        actor="sync",
        module="calendar",
        action="delete_google_event",
        object_type="time_block",
        object_id=block.id,
        after={"google_event_id": mapping.google_event_id, "calendar_id": mapping.google_calendar_id, "status": mapping.status},
    )
    return True
