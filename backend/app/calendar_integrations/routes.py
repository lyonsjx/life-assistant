from __future__ import annotations

from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..core.system_log import record_system_log
from ..database import get_session
from ..models import (
    CalendarIntegration,
    CalendarIntegrationRead,
    CalendarSyncMapping,
    CalendarSyncMappingRead,
    GoogleBusyEvent,
    GoogleBusyEventRead,
    GoogleBusyImportResult,
    GoogleCalendarImportFilter,
    GoogleCalendarImportFilterCreate,
    GoogleCalendarImportFilterRead,
    GoogleCalendarImportFilterUpdate,
    GoogleCalendarStatus,
    GoogleCalendarSyncResult,
    GooglePlannerImportResult,
    TimeBlock,
    TimeBlockRead,
    utc_now,
)
from .google_busy_import import import_google_busy_events
from .google_cleanup import (
    GoogleCalendarCleanupResult,
    GoogleCalendarCleanupSummary,
    archive_stale_private_events,
    get_google_cleanup_summary,
    ignore_google_busy_event,
    run_google_cleanup,
    unignore_google_busy_event,
)
from .google_client import GoogleCalendarClient
from .google_event_import import import_all_busy_events_as_time_blocks, import_busy_event_as_time_block
from .import_filters import retire_unwanted_google_import_blocks
from .google_oauth import (
    build_authorization_url,
    decrypt_token,
    exchange_code_for_tokens,
    get_google_oauth_config,
    parse_email_from_id_token,
    verify_oauth_state,
)
from .google_sync import delete_google_event_for_time_block, get_access_token_for_integration, get_google_integration, sync_selected_time_blocks, sync_time_block_to_google
from .import_filters import apply_google_calendar_import_filters
from .token_store import store_google_tokens


router = APIRouter(prefix="/calendar/google", tags=["calendar"])


def read_integration(integration: CalendarIntegration | None) -> CalendarIntegrationRead | None:
    if integration is None or integration.id is None:
        return None
    return CalendarIntegrationRead.model_validate(integration)


@router.get("/connect")
def connect_google_calendar() -> RedirectResponse:
    config = get_google_oauth_config()
    if not config.configured:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google Calendar OAuth is not configured. Set GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, and GOOGLE_REDIRECT_URI.",
        )
    return RedirectResponse(build_authorization_url(config))


@router.get("/connect-url")
def google_calendar_connect_url() -> dict[str, str]:
    config = get_google_oauth_config()
    if not config.configured:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google Calendar OAuth is not configured. Set GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, and GOOGLE_REDIRECT_URI.",
        )
    return {"authorization_url": build_authorization_url(config)}


@router.get("/callback", response_class=HTMLResponse)
def google_calendar_callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    session: Session = Depends(get_session),
) -> HTMLResponse:
    if error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    if not code or not state or not verify_oauth_state(state):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid Google OAuth callback")

    config = get_google_oauth_config()
    try:
        tokens = exchange_code_for_tokens(code, config)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Google token exchange failed: {exc}") from exc
    access_token = tokens.get("access_token")
    if not access_token:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Google did not return an access token")

    existing = get_google_integration(session)
    integration = existing or CalendarIntegration(provider="google")
    current_refresh_token = decrypt_token(integration.refresh_token_encrypted, config)
    refresh_token = tokens.get("refresh_token") or current_refresh_token

    client = GoogleCalendarClient(access_token, config)
    email = parse_email_from_id_token(tokens.get("id_token"))
    if email is None:
        try:
            userinfo = client.get_userinfo()
            email = userinfo.get("email")
        except RuntimeError:
            email = integration.google_account_email

    try:
        calendar_id = client.find_or_create_life_assistant_calendar(config.calendar_name)
    except RuntimeError as exc:
        integration.status = "error"
        integration.last_error = str(exc)
        session.add(integration)
        session.commit()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    integration.provider = "google"
    integration.status = "connected"
    integration.google_account_email = email
    store_google_tokens(
        integration,
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=tokens.get("expires_in"),
        config=config,
    )
    integration.default_calendar_id = "primary"
    integration.life_assistant_calendar_id = calendar_id
    integration.life_assistant_calendar_name = config.calendar_name
    integration.last_error = None
    integration.updated_at = utc_now()
    session.add(integration)
    session.commit()
    record_audit_log(
        session,
        actor="user",
        module="calendar",
        action="connect_google_calendar",
        object_type="calendar_integration",
        object_id=integration.id,
        after={"google_account_email": email, "life_assistant_calendar_id": calendar_id, "calendar_name": config.calendar_name},
    )
    record_system_log(
        session,
        level="info",
        module="calendar",
        message="Google Calendar connected",
        details={"google_account_email": email, "life_assistant_calendar_id": calendar_id, "calendar_name": config.calendar_name},
    )

    return HTMLResponse(
        """
        <html>
          <body style="font-family: system-ui, sans-serif; padding: 2rem;">
            <h1>Google Calendar connected</h1>
            <p>You can close this tab and return to Life Assistant.</p>
          </body>
        </html>
        """
    )


@router.post("/disconnect", response_model=CalendarIntegrationRead)
def disconnect_google_calendar(session: Session = Depends(get_session)) -> CalendarIntegration:
    integration = get_google_integration(session)
    if integration is None:
        integration = CalendarIntegration(provider="google")
    integration.status = "disconnected"
    integration.access_token_encrypted = None
    integration.refresh_token_encrypted = None
    integration.token_expiry = None
    integration.last_sync_status = None
    integration.last_error = None
    integration.busy_sync_token = None
    integration.app_calendar_sync_token = None
    integration.updated_at = utc_now()
    session.add(integration)
    session.commit()
    session.refresh(integration)
    record_audit_log(
        session,
        actor="user",
        module="calendar",
        action="disconnect_google_calendar",
        object_type="calendar_integration",
        object_id=integration.id,
        after={"status": integration.status},
    )
    record_system_log(session, level="info", module="calendar", message="Google Calendar disconnected", details={"integration_id": integration.id})
    return integration


@router.get("/status", response_model=GoogleCalendarStatus)
def google_calendar_status(session: Session = Depends(get_session)) -> GoogleCalendarStatus:
    config = get_google_oauth_config()
    return GoogleCalendarStatus(
        configured=config.configured,
        scopes=config.scopes,
        redirect_uri=config.redirect_uri,
        integration=read_integration(get_google_integration(session)),
    )


@router.post("/sync", response_model=GoogleCalendarSyncResult)
def sync_google_calendar(session: Session = Depends(get_session)) -> GoogleCalendarSyncResult:
    try:
        return sync_selected_time_blocks(session)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/fix-calendar", response_model=CalendarIntegrationRead)
def fix_life_assistant_calendar(session: Session = Depends(get_session)) -> CalendarIntegration:
    integration = get_google_integration(session)
    if integration is None or integration.status == "disconnected":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Google Calendar is not connected")
    config = get_google_oauth_config()
    try:
        access_token, _ = get_access_token_for_integration(integration)
        calendar_id = GoogleCalendarClient(access_token, config).find_or_create_life_assistant_calendar(config.calendar_name)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    integration.life_assistant_calendar_id = calendar_id
    integration.life_assistant_calendar_name = config.calendar_name
    integration.status = "connected"
    integration.last_error = None
    integration.updated_at = utc_now()
    session.add(integration)
    session.commit()
    session.refresh(integration)
    record_system_log(session, level="info", module="calendar", message="Life Assistant Google Calendar verified", details={"calendar_id": calendar_id})
    return integration


@router.post("/sync/time-block/{time_block_id}", response_model=CalendarSyncMappingRead)
def sync_google_time_block(time_block_id: int, session: Session = Depends(get_session)) -> CalendarSyncMapping:
    block = session.get(TimeBlock, time_block_id)
    if block is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Time block not found")
    block.sync_to_google_calendar = True
    session.add(block)
    session.commit()
    try:
        return sync_time_block_to_google(session, block)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.delete("/event/{time_block_id}", response_model=TimeBlockRead)
def delete_google_calendar_event(time_block_id: int, session: Session = Depends(get_session)) -> TimeBlock:
    block = session.get(TimeBlock, time_block_id)
    if block is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Time block not found")
    try:
        delete_google_event_for_time_block(session, block)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    session.refresh(block)
    return block


@router.get("/sync-log", response_model=list[CalendarSyncMappingRead])
def google_calendar_sync_log(
    since: datetime | None = Query(default=None),
    session: Session = Depends(get_session),
) -> list[CalendarSyncMapping]:
    statement = select(CalendarSyncMapping).where(CalendarSyncMapping.provider == "google")
    if since is not None:
        statement = statement.where(CalendarSyncMapping.created_at >= since)
    statement = statement.order_by(CalendarSyncMapping.updated_at.desc(), CalendarSyncMapping.created_at.desc()).limit(100)
    return list(session.exec(statement).all())


def _clean_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _validate_import_filter(calendar_id: str | None, calendar_name: str | None, title_contains: str | None) -> None:
    if not calendar_id and not calendar_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provide a Google calendar name or calendar ID for this import filter.")
    if title_contains is not None and not title_contains.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provide the event title text this calendar filter should allow.")


@router.get("/import-filters", response_model=list[GoogleCalendarImportFilterRead])
def list_google_calendar_import_filters(session: Session = Depends(get_session)) -> list[GoogleCalendarImportFilter]:
    return list(session.exec(select(GoogleCalendarImportFilter).order_by(GoogleCalendarImportFilter.created_at.desc())).all())


@router.post("/import-filters", response_model=GoogleCalendarImportFilterRead)
def create_google_calendar_import_filter(
    payload: GoogleCalendarImportFilterCreate,
    session: Session = Depends(get_session),
) -> GoogleCalendarImportFilter:
    calendar_id = _clean_optional_text(payload.calendar_id)
    calendar_name = _clean_optional_text(payload.calendar_name)
    title_contains = payload.title_contains.strip()
    _validate_import_filter(calendar_id, calendar_name, title_contains)
    import_filter = GoogleCalendarImportFilter(
        calendar_id=calendar_id,
        calendar_name=calendar_name,
        title_contains=title_contains,
        enabled=payload.enabled,
    )
    session.add(import_filter)
    session.commit()
    apply_google_calendar_import_filters(session)
    session.commit()
    session.refresh(import_filter)
    record_audit_log(
        session,
        actor="user",
        module="calendar",
        action="google_calendar_import_filter_created",
        object_type="google_calendar_import_filter",
        object_id=import_filter.id,
        after=GoogleCalendarImportFilterRead.model_validate(import_filter).model_dump(),
    )
    return import_filter


@router.patch("/import-filters/{filter_id}", response_model=GoogleCalendarImportFilterRead)
def update_google_calendar_import_filter(
    filter_id: int,
    payload: GoogleCalendarImportFilterUpdate,
    session: Session = Depends(get_session),
) -> GoogleCalendarImportFilter:
    import_filter = session.get(GoogleCalendarImportFilter, filter_id)
    if import_filter is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Google calendar import filter not found")
    before = GoogleCalendarImportFilterRead.model_validate(import_filter).model_dump()
    updates = payload.model_dump(exclude_unset=True)
    if "calendar_id" in updates:
        import_filter.calendar_id = _clean_optional_text(payload.calendar_id)
    if "calendar_name" in updates:
        import_filter.calendar_name = _clean_optional_text(payload.calendar_name)
    if "title_contains" in updates:
        title_contains = (payload.title_contains or "").strip()
        _validate_import_filter(import_filter.calendar_id, import_filter.calendar_name, title_contains)
        import_filter.title_contains = title_contains
    if "enabled" in updates and payload.enabled is not None:
        import_filter.enabled = payload.enabled
    _validate_import_filter(import_filter.calendar_id, import_filter.calendar_name, import_filter.title_contains)
    import_filter.updated_at = utc_now()
    session.add(import_filter)
    session.commit()
    apply_google_calendar_import_filters(session)
    session.commit()
    session.refresh(import_filter)
    record_audit_log(
        session,
        actor="user",
        module="calendar",
        action="google_calendar_import_filter_updated",
        object_type="google_calendar_import_filter",
        object_id=import_filter.id,
        before=before,
        after=GoogleCalendarImportFilterRead.model_validate(import_filter).model_dump(),
    )
    return import_filter


@router.delete("/import-filters/{filter_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_google_calendar_import_filter(filter_id: int, session: Session = Depends(get_session)) -> None:
    import_filter = session.get(GoogleCalendarImportFilter, filter_id)
    if import_filter is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Google calendar import filter not found")
    before = GoogleCalendarImportFilterRead.model_validate(import_filter).model_dump()
    session.delete(import_filter)
    session.commit()
    apply_google_calendar_import_filters(session)
    session.commit()
    record_audit_log(
        session,
        actor="user",
        module="calendar",
        action="google_calendar_import_filter_deleted",
        object_type="google_calendar_import_filter",
        object_id=filter_id,
        before=before,
    )
    return None


@router.post("/cleanup-imported-blocks", response_model=dict[str, int])
def cleanup_google_calendar_imported_blocks(session: Session = Depends(get_session)) -> dict[str, int]:
    """Reapply import cleanup rules without pulling Google again.

    This gives the UI a safe "clean up what is already here" action for stale
    filtered/private placeholders. It never deletes records; it cancels imported
    Planner blocks that current rules say should be hidden.
    """
    summary = retire_unwanted_google_import_blocks(session)
    session.commit()
    record_audit_log(
        session,
        actor="user",
        module="calendar",
        action="google_calendar_import_cleanup",
        object_type="google_calendar_import_filter",
        object_id=None,
        after=summary,
    )
    return summary


@router.get("/cleanup/summary", response_model=GoogleCalendarCleanupSummary)
def google_calendar_cleanup_summary(session: Session = Depends(get_session)) -> GoogleCalendarCleanupSummary:
    return get_google_cleanup_summary(session)


@router.post("/cleanup/archive-stale-private", response_model=GoogleCalendarCleanupResult)
def google_calendar_archive_stale_private(session: Session = Depends(get_session)) -> GoogleCalendarCleanupResult:
    return archive_stale_private_events(session)


@router.post("/cleanup/ignore-event/{event_id}", response_model=GoogleCalendarCleanupResult)
def google_calendar_ignore_event(event_id: int, session: Session = Depends(get_session)) -> GoogleCalendarCleanupResult:
    try:
        return ignore_google_busy_event(session, event_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/cleanup/unignore-event/{event_id}", response_model=GoogleCalendarCleanupResult)
def google_calendar_unignore_event(event_id: int, session: Session = Depends(get_session)) -> GoogleCalendarCleanupResult:
    try:
        return unignore_google_busy_event(session, event_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/cleanup/run", response_model=GoogleCalendarCleanupResult)
def google_calendar_run_cleanup(session: Session = Depends(get_session)) -> GoogleCalendarCleanupResult:
    return run_google_cleanup(session)


@router.post("/import-busy", response_model=GoogleBusyImportResult)
def import_google_busy(session: Session = Depends(get_session)) -> GoogleBusyImportResult:
    return import_google_busy_events(session)


@router.post("/import-external-events", response_model=GooglePlannerImportResult)
def import_google_external_events_to_planner(
    start: date | None = Query(default=None),
    end: date | None = Query(default=None),
    session: Session = Depends(get_session),
) -> GooglePlannerImportResult:
    today = date.today()
    busy_result = import_google_busy_events(
        session,
        start=start or (today - timedelta(days=14)),
        end=end or (today + timedelta(days=60)),
    )
    planner_result = import_all_busy_events_as_time_blocks(session)
    planner_result.errors = [*busy_result.errors, *planner_result.errors]
    planner_result.calendars = busy_result.calendars
    return planner_result


@router.get("/busy-events", response_model=list[GoogleBusyEventRead])
def list_google_busy_events(session: Session = Depends(get_session)) -> list[GoogleBusyEvent]:
    return list(
        session.exec(
            select(GoogleBusyEvent)
            .where(GoogleBusyEvent.status.notin_(["cancelled", "filtered", "ignored", "archived"]))
            .order_by(GoogleBusyEvent.start_time.desc())
            .limit(200)
        ).all()
    )


@router.post("/busy-events/{busy_event_id}/import-time-block", response_model=TimeBlockRead)
def import_google_busy_event_to_planner(busy_event_id: int, session: Session = Depends(get_session)) -> TimeBlock:
    try:
        return import_busy_event_as_time_block(session, busy_event_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
