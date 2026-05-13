from __future__ import annotations

from sqlmodel import Session, select

from ..core.review_queue import create_review_item
from ..core.system_log import record_system_log
from ..models import ReviewItem, SystemLog


def is_not_found_error(exc: Exception) -> bool:
    message = str(exc).lower()
    return "404" in message or "not found" in message or "gone" in message


def is_sync_token_gone_error(exc: Exception) -> bool:
    message = str(exc).lower()
    return "410" in message or "sync token" in message and "gone" in message


def record_calendar_error(
    session: Session,
    *,
    message: str,
    error: Exception | str,
    source_object_type: str | None = None,
    source_object_id: int | None = None,
    details: dict | None = None,
    create_review: bool = False,
) -> SystemLog:
    error_message = str(error)
    log = record_system_log(
        session,
        level="error",
        module="calendar",
        message=message,
        details={**(details or {}), "error": error_message},
    )
    repeated_count = len(
        list(
            session.exec(
                select(SystemLog).where(
                    SystemLog.module == "calendar",
                    SystemLog.level == "error",
                    SystemLog.message == message,
                )
            ).all()
        )
    )
    existing_review = None
    if source_object_type and source_object_id is not None:
        existing_review = session.exec(
            select(ReviewItem).where(
                ReviewItem.source_module == "calendar",
                ReviewItem.source_object_type == source_object_type,
                ReviewItem.source_object_id == source_object_id,
                ReviewItem.status == "open",
            )
        ).first()
    if create_review or repeated_count >= 2 or existing_review is not None:
        create_review_item(
            session,
            source_module="calendar",
            source_object_type=source_object_type,
            source_object_id=source_object_id,
            title=message,
            description=error_message,
            severity="important",
            action_url="/calendar",
        )
    return log
