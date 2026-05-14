from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from sqlmodel import Field, SQLModel, Session, select

from ..core.review_queue import classify_review_item, is_snoozed
from ..models import (
    BackupRun,
    CalendarIntegration,
    FinanceImportRun,
    GarminSyncRun,
    InsightRun,
    Reminder,
    ReviewItem,
    ScheduleRequest,
    utc_now,
)


class DailyAutopilotSummary(SQLModel):
    handled_today: list[str] = Field(default_factory=list)
    queued_or_pending: list[str] = Field(default_factory=list)
    needs_user_action: list[str] = Field(default_factory=list)
    quiet_system_items: list[str] = Field(default_factory=list)
    last_updated_at: datetime = Field(default_factory=utc_now)


def _today_bounds(target_date: date) -> tuple[datetime, datetime]:
    return (
        datetime.combine(target_date, time.min, tzinfo=timezone.utc),
        datetime.combine(target_date, time.max, tzinfo=timezone.utc),
    )


def _plural(count: int, singular: str, plural: str | None = None) -> str:
    return f"{count} {singular if count == 1 else plural or singular + 's'}"


def _append_limited(items: list[str], value: str, limit: int = 6) -> None:
    if value and value not in items and len(items) < limit:
        items.append(value)


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def build_daily_autopilot(session: Session, target_date: date) -> DailyAutopilotSummary:
    start, end = _today_bounds(target_date)
    now = utc_now()
    recent_cutoff = now - timedelta(hours=36)
    summary = DailyAutopilotSummary(last_updated_at=now)

    scheduled_today = list(
        session.exec(
            select(ScheduleRequest).where(
                ScheduleRequest.status == "scheduled",
                ScheduleRequest.updated_at != None,  # noqa: E711
                ScheduleRequest.updated_at >= start,
                ScheduleRequest.updated_at <= end,
            )
        ).all()
    )
    if scheduled_today:
        _append_limited(summary.handled_today, f"Placed {_plural(len(scheduled_today), 'schedule request')} on your calendar.")

    generated_reminders_today = list(
        session.exec(
            select(Reminder).where(
                Reminder.created_at >= start,
                Reminder.created_at <= end,
                Reminder.source_module != "core",
            )
        ).all()
    )
    if generated_reminders_today:
        _append_limited(summary.handled_today, f"Prepared {_plural(len(generated_reminders_today), 'reminder')} for today.")

    calendar = session.exec(select(CalendarIntegration).where(CalendarIntegration.provider == "google").order_by(CalendarIntegration.id.desc())).first()
    last_calendar_sync = _aware(calendar.last_sync_at) if calendar else None
    if calendar and last_calendar_sync and last_calendar_sync >= recent_cutoff:
        _append_limited(summary.handled_today, "Checked Google Calendar recently.")
    elif calendar and calendar.status == "connected":
        _append_limited(summary.queued_or_pending, "Google Calendar is connected and ready for the next sync.")
    elif calendar and calendar.status == "error":
        _append_limited(summary.needs_user_action, "Google Calendar needs a quick reconnect or settings check.")

    latest_garmin = session.exec(select(GarminSyncRun).order_by(GarminSyncRun.created_at.desc())).first()
    latest_garmin_at = _aware(latest_garmin.finished_at or latest_garmin.created_at) if latest_garmin else None
    if latest_garmin and latest_garmin.status == "completed" and latest_garmin_at and latest_garmin_at >= recent_cutoff:
        _append_limited(summary.handled_today, "Garmin data was refreshed recently.")
    elif latest_garmin and latest_garmin.status == "failed":
        _append_limited(summary.needs_user_action, "Garmin sync failed and may need attention.")

    finance_recent = list(
        session.exec(
            select(FinanceImportRun).where(
                FinanceImportRun.started_at >= recent_cutoff,
                FinanceImportRun.status.in_(["completed", "imported", "needs_review", "account_mismatch", "needs_mapping"]),
            )
        ).all()
    )
    if finance_recent:
        reviewed = len([run for run in finance_recent if run.status in {"needs_review", "account_mismatch", "needs_mapping"}])
        if reviewed:
            _append_limited(summary.needs_user_action, f"{_plural(reviewed, 'finance import')} needs account confirmation.")
        else:
            _append_limited(summary.handled_today, f"Processed {_plural(len(finance_recent), 'finance import')} recently.")

    latest_insight_run = session.exec(select(InsightRun).order_by(InsightRun.created_at.desc())).first()
    latest_insight_at = _aware(latest_insight_run.finished_at or latest_insight_run.created_at) if latest_insight_run else None
    if latest_insight_run and latest_insight_run.status == "completed" and latest_insight_at and latest_insight_at >= recent_cutoff:
        _append_limited(summary.handled_today, "Ran the latest insight check.")
    else:
        _append_limited(summary.queued_or_pending, "Insights can run on demand when you want a fresh read.")

    latest_backup = session.exec(select(BackupRun).order_by(BackupRun.created_at.desc())).first()
    if latest_backup and latest_backup.status == "completed":
        _append_limited(summary.quiet_system_items, "Latest backup is recorded.")
    elif latest_backup and latest_backup.status == "failed":
        _append_limited(summary.quiet_system_items, "Backup needs a maintenance check.")

    pending_requests = list(session.exec(select(ScheduleRequest).where(ScheduleRequest.status == "pending")).all())
    if pending_requests:
        modules = {request.source_module for request in pending_requests}
        personal_count = len([request for request in pending_requests if request.source_module in {"fitness", "housework", "meals", "finance", "planner"}])
        if personal_count:
            _append_limited(summary.queued_or_pending, f"{_plural(personal_count, 'planning item')} is waiting for Planner placement.")
        quiet_count = len(pending_requests) - personal_count
        if quiet_count:
            _append_limited(summary.quiet_system_items, f"{_plural(quiet_count, 'background request')} is parked outside your daily list.")
        if "fitness" in modules:
            _append_limited(summary.queued_or_pending, "Fitness has workouts queued for Planner placement.")

    open_reviews = list(session.exec(select(ReviewItem).where(ReviewItem.status == "open").order_by(ReviewItem.priority_score.desc(), ReviewItem.created_at.desc()).limit(100)).all())
    active_reviews = [item for item in open_reviews if not is_snoozed(item)]
    personal_today = [item for item in active_reviews if classify_review_item(item) == ("personal", "today")]
    system_items = [item for item in active_reviews if classify_review_item(item)[0] != "personal"]
    if personal_today:
        _append_limited(summary.needs_user_action, f"{_plural(len(personal_today), 'personal review item')} needs a decision.")
    if system_items:
        _append_limited(summary.quiet_system_items, f"{_plural(len(system_items), 'maintenance item')} is parked in System Maintenance.")

    if not summary.handled_today and not summary.queued_or_pending and not summary.needs_user_action:
        _append_limited(summary.handled_today, "Nothing urgent. The app is keeping the routine pieces parked.")

    return summary
