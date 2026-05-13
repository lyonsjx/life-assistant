from __future__ import annotations

from datetime import timedelta

from sqlmodel import Session, select

from ..core.review_queue import create_review_item
from ..core.system_log import record_system_log
from ..models import LoginAttempt
from .tokens import now_utc


MAX_FAILURES = 5
WINDOW_MINUTES = 15


def login_is_rate_limited(session: Session, *, username: str, ip_address: str | None) -> bool:
    cutoff = now_utc() - timedelta(minutes=WINDOW_MINUTES)
    statement = select(LoginAttempt).where(
        LoginAttempt.username == username,
        LoginAttempt.success == False,  # noqa: E712
        LoginAttempt.created_at >= cutoff,
    )
    if ip_address:
        statement = statement.where(LoginAttempt.ip_address == ip_address)
    failures = session.exec(statement).all()
    return len(failures) >= MAX_FAILURES


def record_login_attempt(
    session: Session,
    *,
    username: str,
    ip_address: str | None,
    user_agent: str | None,
    success: bool,
    failure_reason: str | None = None,
) -> LoginAttempt:
    attempt = LoginAttempt(
        username=username,
        ip_address=ip_address,
        user_agent=user_agent,
        success=success,
        failure_reason=failure_reason,
    )
    session.add(attempt)
    session.commit()
    session.refresh(attempt)
    if not success and login_is_rate_limited(session, username=username, ip_address=ip_address):
        record_system_log(
            session,
            level="warning",
            module="auth",
            message="Repeated failed login attempts",
            details={"username": username, "ip_address": ip_address},
        )
        create_review_item(
            session,
            source_module="auth",
            source_object_type="login_attempt",
            source_object_id=attempt.id,
            title="Repeated failed login attempts",
            description="Several failed login attempts were recorded for the local app.",
            severity="important",
            action_url="/settings/security",
        )
    return attempt

