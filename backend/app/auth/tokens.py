from __future__ import annotations

from datetime import datetime, timedelta, timezone
import secrets


ACCESS_TOKEN_MINUTES = 30
REFRESH_TOKEN_DAYS = 30
TRUSTED_REFRESH_TOKEN_DAYS = 90


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def make_access_token(session_id: int, expires_at: datetime) -> str:
    expires_ts = int(expires_at.timestamp())
    return f"la_at_{session_id}_{expires_ts}_{secrets.token_urlsafe(32)}"


def make_refresh_token(session_id: int) -> str:
    return f"la_rt_{session_id}_{secrets.token_urlsafe(48)}"


def parse_access_token(token: str) -> tuple[int, datetime] | None:
    parts = token.split("_", 4)
    if len(parts) != 5 or parts[0] != "la" or parts[1] != "at":
        return None
    try:
        session_id = int(parts[2])
        expires_at = datetime.fromtimestamp(int(parts[3]), timezone.utc)
    except ValueError:
        return None
    return session_id, expires_at


def access_expiry() -> datetime:
    return now_utc() + timedelta(minutes=ACCESS_TOKEN_MINUTES)


def refresh_expiry(*, trusted_device: bool = False) -> datetime:
    days = TRUSTED_REFRESH_TOKEN_DAYS if trusted_device else REFRESH_TOKEN_DAYS
    return now_utc() + timedelta(days=days)

