from __future__ import annotations

from datetime import datetime

from sqlmodel import Session

from ..core.review_queue import create_review_item
from ..core.system_log import record_system_log
from ..models import Reminder
from .service import trigger_due_reminders


def run_reminder_trigger_check(session: Session, now: datetime | None = None) -> list[Reminder]:
    try:
        return trigger_due_reminders(session, now=now)
    except Exception as exc:  # pragma: no cover - defensive startup/request guard.
        record_system_log(
            session,
            level="error",
            module="reminders",
            message="Reminder trigger job failed",
            details={"error": str(exc)},
        )
        create_review_item(
            session,
            source_module="reminders",
            source_object_type="trigger_job",
            source_object_id=0,
            title="Reminder trigger job failed",
            description=str(exc),
            severity="important",
            action_url="/reminders",
        )
        return []

