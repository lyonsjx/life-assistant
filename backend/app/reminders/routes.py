from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..database import get_session
from ..scheduling.time_utils import week_start_for
from ..models import (
    BulkActionFailure,
    BulkActionSummary,
    NotificationEvent,
    NotificationEventRead,
    Reminder,
    ReminderBulkActionRequest,
    ReminderCreate,
    ReminderDigest,
    ReminderRead,
    ReminderRule,
    ReminderRuleCreate,
    ReminderRuleRead,
    ReminderRuleUpdate,
    ReminderSettings,
    ReminderSettingsRead,
    ReminderSettingsUpdate,
    ReminderSnoozeRequest,
    ReminderUpdate,
    utc_now,
)
from .digest import build_daily_digest, build_weekly_digest
from .hygiene import (
    ReminderHygieneResult,
    ReminderHygieneSummary,
    archive_stale_generated,
    complete_resolved_source_reminders,
    dedupe_reminders,
    get_hygiene_summary,
    run_reminder_hygiene,
    snooze_old_reminders,
)
from .rules import seed_default_reminder_rules, update_reminder_rule
from .scheduler import run_reminder_trigger_check
from .service import (
    complete_reminder,
    create_reminder,
    dismiss_reminder,
    get_overdue_reminders,
    get_reminder_settings,
    get_today_reminders,
    get_upcoming_reminders,
    snooze_reminder,
    update_reminder,
    update_reminder_settings,
)


router = APIRouter(prefix="/reminders", tags=["reminders"])


def reminder_or_404(session: Session, reminder_id: int) -> Reminder:
    reminder = session.get(Reminder, reminder_id)
    if reminder is None:
        raise HTTPException(status_code=404, detail="Reminder not found")
    return reminder


def rule_or_404(session: Session, rule_id: int) -> ReminderRule:
    rule = session.get(ReminderRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Reminder rule not found")
    return rule


def reminder_bulk_summary(affected_ids: list[int], failed: list[BulkActionFailure]) -> BulkActionSummary:
    return BulkActionSummary(resolved=len(affected_ids), affected_ids=affected_ids, failed=failed)


def record_reminder_bulk_audit(
    session: Session,
    *,
    action: str,
    requested_ids: list[int],
    affected_ids: list[int],
    failed: list[BulkActionFailure],
    snooze_until: datetime | None = None,
) -> None:
    record_audit_log(
        session,
        actor="user",
        module="reminders",
        action=f"bulk_{action}_reminders",
        object_type="reminder",
        after={
            "requested_ids": requested_ids,
            "affected_ids": affected_ids,
            "failed": [failure.model_dump() for failure in failed],
            "snooze_until": snooze_until.isoformat() if snooze_until else None,
        },
    )


@router.get("/settings", response_model=ReminderSettingsRead)
def read_settings(session: Session = Depends(get_session)) -> ReminderSettings:
    return get_reminder_settings(session)


@router.patch("/settings", response_model=ReminderSettingsRead)
def patch_settings(update: ReminderSettingsUpdate, session: Session = Depends(get_session)) -> ReminderSettings:
    return update_reminder_settings(session, update)


@router.get("", response_model=list[ReminderRead])
def list_reminders(
    status_filter: str | None = None,
    source_module: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_session),
) -> list[Reminder]:
    run_reminder_trigger_check(session)
    statement = select(Reminder)
    if status_filter:
        statement = statement.where(Reminder.status == status_filter)
    if source_module:
        statement = statement.where(Reminder.source_module == source_module)
    return list(session.exec(statement.order_by(Reminder.trigger_at.desc(), Reminder.created_at.desc()).limit(limit)).all())


@router.post("", response_model=ReminderRead, status_code=status.HTTP_201_CREATED)
def create_reminder_endpoint(reminder: ReminderCreate, session: Session = Depends(get_session)) -> Reminder:
    return create_reminder(session, reminder)


@router.get("/today", response_model=list[ReminderRead])
def today_reminders(target_date: date | None = Query(default=None, alias="date"), session: Session = Depends(get_session)) -> list[Reminder]:
    run_reminder_trigger_check(session)
    return get_today_reminders(session, target_date)


@router.get("/upcoming", response_model=list[ReminderRead])
def upcoming_reminders(limit: int = Query(default=50, ge=1, le=200), session: Session = Depends(get_session)) -> list[Reminder]:
    run_reminder_trigger_check(session)
    return get_upcoming_reminders(session, limit=limit)


@router.get("/overdue", response_model=list[ReminderRead])
def overdue_reminders(session: Session = Depends(get_session)) -> list[Reminder]:
    run_reminder_trigger_check(session)
    return get_overdue_reminders(session)


@router.get("/rules", response_model=list[ReminderRuleRead])
def list_rules(session: Session = Depends(get_session)) -> list[ReminderRule]:
    return list(session.exec(select(ReminderRule).order_by(ReminderRule.enabled.desc(), ReminderRule.name)).all())


@router.post("/rules", response_model=ReminderRuleRead, status_code=status.HTTP_201_CREATED)
def create_rule(rule: ReminderRuleCreate, session: Session = Depends(get_session)) -> ReminderRule:
    db_rule = ReminderRule.model_validate(rule)
    session.add(db_rule)
    session.commit()
    session.refresh(db_rule)
    return db_rule


@router.post("/rules/seed-defaults", response_model=list[ReminderRuleRead])
def seed_rules(session: Session = Depends(get_session)) -> list[ReminderRule]:
    return seed_default_reminder_rules(session)


@router.patch("/rules/{rule_id}", response_model=ReminderRuleRead)
def patch_rule(rule_id: int, update: ReminderRuleUpdate, session: Session = Depends(get_session)) -> ReminderRule:
    return update_reminder_rule(session, rule_or_404(session, rule_id), update)


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule(rule_id: int, session: Session = Depends(get_session)) -> Response:
    rule = rule_or_404(session, rule_id)
    session.delete(rule)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/events", response_model=list[NotificationEventRead])
def list_events(
    event_type: str | None = None,
    status_filter: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_session),
) -> list[NotificationEvent]:
    statement = select(NotificationEvent)
    if event_type:
        statement = statement.where(NotificationEvent.event_type == event_type)
    if status_filter:
        statement = statement.where(NotificationEvent.status == status_filter)
    return list(session.exec(statement.order_by(NotificationEvent.created_at.desc()).limit(limit)).all())


@router.post("/trigger-due", response_model=list[ReminderRead])
def trigger_due(session: Session = Depends(get_session)) -> list[Reminder]:
    return run_reminder_trigger_check(session)


@router.get("/daily-digest", response_model=ReminderDigest)
def daily_digest(target_date: date | None = Query(default=None, alias="date"), session: Session = Depends(get_session)) -> ReminderDigest:
    run_reminder_trigger_check(session)
    return build_daily_digest(session, target_date or date.today())


@router.get("/weekly-digest", response_model=ReminderDigest)
def weekly_digest(week_start: date | None = None, session: Session = Depends(get_session)) -> ReminderDigest:
    target = week_start or date.today()
    return build_weekly_digest(session, week_start_for(target))


@router.get("/hygiene/summary", response_model=ReminderHygieneSummary)
def hygiene_summary(session: Session = Depends(get_session)) -> ReminderHygieneSummary:
    return get_hygiene_summary(session)


@router.post("/hygiene/archive-stale-generated", response_model=ReminderHygieneResult)
def hygiene_archive_stale_generated(session: Session = Depends(get_session)) -> ReminderHygieneResult:
    return archive_stale_generated(session)


@router.post("/hygiene/snooze-old", response_model=ReminderHygieneResult)
def hygiene_snooze_old(session: Session = Depends(get_session)) -> ReminderHygieneResult:
    return snooze_old_reminders(session)


@router.post("/hygiene/complete-resolved-source", response_model=ReminderHygieneResult)
def hygiene_complete_resolved_source(session: Session = Depends(get_session)) -> ReminderHygieneResult:
    return complete_resolved_source_reminders(session)


@router.post("/hygiene/dedupe", response_model=ReminderHygieneResult)
def hygiene_dedupe(session: Session = Depends(get_session)) -> ReminderHygieneResult:
    return dedupe_reminders(session)


@router.post("/hygiene/run", response_model=ReminderHygieneResult)
def hygiene_run(session: Session = Depends(get_session)) -> ReminderHygieneResult:
    return run_reminder_hygiene(session)


@router.post("/bulk/snooze", response_model=BulkActionSummary)
def bulk_snooze(payload: ReminderBulkActionRequest, session: Session = Depends(get_session)) -> BulkActionSummary:
    if payload.snooze_until is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="snooze_until is required for bulk snooze.")
    affected_ids: list[int] = []
    failed: list[BulkActionFailure] = []
    for reminder_id in payload.item_ids:
        reminder = session.get(Reminder, reminder_id)
        if reminder is None:
            failed.append(BulkActionFailure(item_id=reminder_id, reason="Reminder not found"))
            continue
        try:
            updated = snooze_reminder(session, reminder, snoozed_until=payload.snooze_until)
            if updated.id is not None:
                affected_ids.append(updated.id)
        except Exception as exc:  # pragma: no cover - item-level partial success matters here.
            failed.append(BulkActionFailure(item_id=reminder_id, reason=str(exc)))
    record_reminder_bulk_audit(session, action="snooze", requested_ids=payload.item_ids, affected_ids=affected_ids, failed=failed, snooze_until=payload.snooze_until)
    return reminder_bulk_summary(affected_ids, failed)


@router.post("/bulk/complete", response_model=BulkActionSummary)
def bulk_complete(payload: ReminderBulkActionRequest, session: Session = Depends(get_session)) -> BulkActionSummary:
    affected_ids: list[int] = []
    failed: list[BulkActionFailure] = []
    for reminder_id in payload.item_ids:
        reminder = session.get(Reminder, reminder_id)
        if reminder is None:
            failed.append(BulkActionFailure(item_id=reminder_id, reason="Reminder not found"))
            continue
        if reminder.status == "completed":
            affected_ids.append(reminder_id)
            continue
        try:
            updated = complete_reminder(session, reminder)
            if updated.id is not None:
                affected_ids.append(updated.id)
        except Exception as exc:  # pragma: no cover - item-level partial success matters here.
            failed.append(BulkActionFailure(item_id=reminder_id, reason=str(exc)))
    record_reminder_bulk_audit(session, action="complete", requested_ids=payload.item_ids, affected_ids=affected_ids, failed=failed)
    return reminder_bulk_summary(affected_ids, failed)


@router.post("/bulk/archive", response_model=BulkActionSummary)
def bulk_archive(payload: ReminderBulkActionRequest, session: Session = Depends(get_session)) -> BulkActionSummary:
    affected_ids: list[int] = []
    failed: list[BulkActionFailure] = []
    for reminder_id in payload.item_ids:
        reminder = session.get(Reminder, reminder_id)
        if reminder is None:
            failed.append(BulkActionFailure(item_id=reminder_id, reason="Reminder not found"))
            continue
        try:
            if reminder.status != "archived":
                reminder.status = "archived"
                reminder.updated_at = utc_now()
                session.add(reminder)
            affected_ids.append(reminder_id)
        except Exception as exc:  # pragma: no cover - item-level partial success matters here.
            failed.append(BulkActionFailure(item_id=reminder_id, reason=str(exc)))
    session.commit()
    record_reminder_bulk_audit(session, action="archive", requested_ids=payload.item_ids, affected_ids=affected_ids, failed=failed)
    return reminder_bulk_summary(affected_ids, failed)


@router.get("/{reminder_id}", response_model=ReminderRead)
def get_reminder(reminder_id: int, session: Session = Depends(get_session)) -> Reminder:
    return reminder_or_404(session, reminder_id)


@router.patch("/{reminder_id}", response_model=ReminderRead)
def patch_reminder(reminder_id: int, update: ReminderUpdate, session: Session = Depends(get_session)) -> Reminder:
    return update_reminder(session, reminder_or_404(session, reminder_id), update)


@router.post("/{reminder_id}/snooze", response_model=ReminderRead)
def snooze(reminder_id: int, request: ReminderSnoozeRequest | None = None, session: Session = Depends(get_session)) -> Reminder:
    payload = request or ReminderSnoozeRequest()
    return snooze_reminder(
        session,
        reminder_or_404(session, reminder_id),
        minutes=payload.minutes,
        snoozed_until=payload.snoozed_until,
    )


@router.post("/{reminder_id}/dismiss", response_model=ReminderRead)
def dismiss(reminder_id: int, session: Session = Depends(get_session)) -> Reminder:
    return dismiss_reminder(session, reminder_or_404(session, reminder_id))


@router.post("/{reminder_id}/complete", response_model=ReminderRead)
def complete(reminder_id: int, session: Session = Depends(get_session)) -> Reminder:
    return complete_reminder(session, reminder_or_404(session, reminder_id))
