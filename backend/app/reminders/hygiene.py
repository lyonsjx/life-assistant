from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlmodel import Field, SQLModel, Session, select

from ..core.audit_log import record_audit_log
from ..core.system_log import record_system_log
from ..models import Reminder, ReviewItem, utc_now


ACTIVE_STATUSES = {"pending", "triggered", "snoozed"}
STALE_GENERATED_REMINDER_DAYS = 14
TECHNICAL_MODULES = {"system", "backup", "backups", "calendar", "google_calendar", "garmin", "settings", "auth", "security", "assistant"}
TECHNICAL_KEYWORDS = {"backend", "cors", "database", "deployment", "oauth", "parser", "production", "railway", "scheduler", "smoke", "storage", "sync failed", "watcher"}


class ReminderHygieneSummary(SQLModel):
    stale_generated_count: int = 0
    duplicate_count: int = 0
    resolved_source_count: int = 0
    technical_suppressed_from_today_count: int = 0
    parked_count: int = 0
    active_personal_today_count: int = 0
    last_checked_at: datetime = Field(default_factory=utc_now)


class ReminderHygieneResult(SQLModel):
    status: str = "ok"
    archived: int = 0
    snoozed: int = 0
    completed: int = 0
    deduped: int = 0
    summary: ReminderHygieneSummary


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def classify_reminder(reminder: Reminder) -> str:
    text = f"{reminder.title} {reminder.description or ''} {reminder.source_object_type or ''}".lower()
    source = (reminder.source_module or "").lower()
    if source in TECHNICAL_MODULES or any(keyword in text for keyword in TECHNICAL_KEYWORDS):
        return "technical"
    if reminder.source_module != "core" and reminder.source_object_type:
        return "generated"
    return "personal"


def is_stale_generated(reminder: Reminder, now: datetime | None = None, days: int = STALE_GENERATED_REMINDER_DAYS) -> bool:
    now = now or utc_now()
    created_at = _aware(reminder.created_at) or now
    return reminder.status in ACTIVE_STATUSES and classify_reminder(reminder) in {"generated", "technical"} and created_at < now - timedelta(days=days)


def should_show_on_today(reminder: Reminder) -> bool:
    return reminder.status in ACTIVE_STATUSES and classify_reminder(reminder) != "technical"


def _active_reminders(session: Session) -> list[Reminder]:
    return list(session.exec(select(Reminder).where(Reminder.status.in_(list(ACTIVE_STATUSES)))).all())


def _duplicate_ids(reminders: list[Reminder]) -> list[int]:
    groups: dict[tuple[str, str | None, int | None, str], list[Reminder]] = defaultdict(list)
    for reminder in reminders:
        key = (reminder.source_module, reminder.source_object_type, reminder.source_object_id, reminder.title.strip().lower())
        groups[key].append(reminder)
    duplicates: list[int] = []
    for rows in groups.values():
        if len(rows) <= 1:
            continue
        rows = sorted(rows, key=lambda item: (item.trigger_at or item.created_at, item.created_at), reverse=True)
        duplicates.extend([row.id for row in rows[1:] if row.id is not None])
    return duplicates


def _resolved_source_count(session: Session, reminders: list[Reminder]) -> int:
    count = 0
    for reminder in reminders:
        if reminder.source_object_type not in {"ReviewItem", "review_item"} or reminder.source_object_id is None:
            continue
        review = session.get(ReviewItem, reminder.source_object_id)
        if review and review.status in {"resolved", "dismissed"}:
            count += 1
    return count


def get_hygiene_summary(session: Session) -> ReminderHygieneSummary:
    now = utc_now()
    active = _active_reminders(session)
    technical = [reminder for reminder in active if classify_reminder(reminder) == "technical"]
    parked = list(session.exec(select(Reminder).where(Reminder.status.in_(["archived", "parked"]))).all())
    return ReminderHygieneSummary(
        stale_generated_count=len([reminder for reminder in active if is_stale_generated(reminder, now)]),
        duplicate_count=len(_duplicate_ids(active)),
        resolved_source_count=_resolved_source_count(session, active),
        technical_suppressed_from_today_count=len(technical),
        parked_count=len(parked),
        active_personal_today_count=len([reminder for reminder in active if should_show_on_today(reminder)]),
        last_checked_at=now,
    )


def archive_stale_generated(session: Session, *, days: int = STALE_GENERATED_REMINDER_DAYS) -> ReminderHygieneResult:
    now = utc_now()
    archived = 0
    for reminder in _active_reminders(session):
        if not is_stale_generated(reminder, now, days):
            continue
        reminder.status = "archived"
        reminder.updated_at = now
        session.add(reminder)
        archived += 1
    session.commit()
    record_audit_log(session, actor="user", module="reminders", action="archive_stale_generated_reminders", object_type="reminder", after={"archived": archived, "days": days})
    return ReminderHygieneResult(archived=archived, summary=get_hygiene_summary(session))


def snooze_old_reminders(session: Session, *, days: int = STALE_GENERATED_REMINDER_DAYS, snooze_days: int = 7) -> ReminderHygieneResult:
    now = utc_now()
    cutoff = now - timedelta(days=days)
    snooze_until = now + timedelta(days=snooze_days)
    snoozed = 0
    for reminder in _active_reminders(session):
        created_at = _aware(reminder.created_at) or now
        if created_at >= cutoff:
            continue
        reminder.status = "snoozed"
        reminder.snoozed_until = snooze_until
        reminder.updated_at = now
        session.add(reminder)
        snoozed += 1
    session.commit()
    record_audit_log(session, actor="user", module="reminders", action="snooze_old_reminders", object_type="reminder", after={"snoozed": snoozed, "days": days})
    return ReminderHygieneResult(snoozed=snoozed, summary=get_hygiene_summary(session))


def complete_resolved_source_reminders(session: Session) -> ReminderHygieneResult:
    completed = 0
    now = utc_now()
    for reminder in _active_reminders(session):
        if reminder.source_object_type not in {"ReviewItem", "review_item"} or reminder.source_object_id is None:
            continue
        review = session.get(ReviewItem, reminder.source_object_id)
        if not review or review.status not in {"resolved", "dismissed"}:
            continue
        reminder.status = "completed" if review.status == "resolved" else "dismissed"
        reminder.completed_at = now if review.status == "resolved" else reminder.completed_at
        reminder.updated_at = now
        session.add(reminder)
        completed += 1
    session.commit()
    record_audit_log(session, actor="user", module="reminders", action="complete_resolved_source_reminders", object_type="reminder", after={"completed": completed})
    return ReminderHygieneResult(completed=completed, summary=get_hygiene_summary(session))


def dedupe_reminders(session: Session) -> ReminderHygieneResult:
    now = utc_now()
    duplicate_ids = _duplicate_ids(_active_reminders(session))
    for reminder_id in duplicate_ids:
        reminder = session.get(Reminder, reminder_id)
        if reminder is None:
            continue
        reminder.status = "archived"
        reminder.updated_at = now
        session.add(reminder)
    session.commit()
    record_audit_log(session, actor="user", module="reminders", action="dedupe_reminders", object_type="reminder", after={"deduped": len(duplicate_ids)})
    return ReminderHygieneResult(deduped=len(duplicate_ids), summary=get_hygiene_summary(session))


def run_reminder_hygiene(session: Session) -> ReminderHygieneResult:
    completed_result = complete_resolved_source_reminders(session)
    dedupe_result = dedupe_reminders(session)
    archive_result = archive_stale_generated(session)
    summary = get_hygiene_summary(session)
    record_system_log(
        session,
        level="info",
        module="reminders",
        message="Reminder hygiene completed",
        details={"completed": completed_result.completed, "deduped": dedupe_result.deduped, "archived": archive_result.archived},
    )
    return ReminderHygieneResult(
        completed=completed_result.completed,
        deduped=dedupe_result.deduped,
        archived=archive_result.archived,
        summary=summary,
    )
