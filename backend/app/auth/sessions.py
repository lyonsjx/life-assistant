from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException, Request, status
from sqlmodel import Session, select

from ..models import AuthSession, AuthSessionRead, UserAuth, utc_now
from .password import hash_token, verify_password
from .tokens import access_expiry, make_access_token, make_refresh_token, now_utc, parse_access_token, refresh_expiry


def get_auth_user(session: Session) -> UserAuth | None:
    return session.exec(select(UserAuth).order_by(UserAuth.id)).first()


def as_aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def auth_is_enabled(session: Session) -> bool:
    user = get_auth_user(session)
    return bool(user and user.auth_enabled and user.password_hash)


def client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()
    return request.client.host if request.client else None


def user_agent(request: Request) -> str | None:
    value = request.headers.get("user-agent")
    return value[:1000] if value else None


def serialize_session(row: AuthSession, *, current_id: int | None = None) -> AuthSessionRead:
    return AuthSessionRead(
        id=row.id or 0,
        user_id=row.user_id,
        device_name=row.device_name,
        ip_address=row.ip_address,
        user_agent=row.user_agent,
        trusted_device=row.trusted_device,
        created_at=row.created_at,
        expires_at=row.expires_at,
        last_seen_at=row.last_seen_at,
        reauthenticated_at=row.reauthenticated_at,
        revoked_at=row.revoked_at,
        current=row.id == current_id,
    )


def create_session(
    session: Session,
    *,
    user: UserAuth,
    request: Request,
    device_name: str | None = None,
    trusted_device: bool = False,
) -> tuple[str, str, AuthSession, datetime]:
    placeholder = AuthSession(
        user_id=user.id or 0,
        session_token_hash="pending",
        refresh_token_hash="pending",
        device_name=device_name,
        ip_address=client_ip(request),
        user_agent=user_agent(request),
        trusted_device=trusted_device,
        expires_at=refresh_expiry(trusted_device=trusted_device),
        last_seen_at=now_utc(),
        reauthenticated_at=now_utc(),
    )
    session.add(placeholder)
    session.commit()
    session.refresh(placeholder)
    expires_at = access_expiry()
    access_token = make_access_token(placeholder.id or 0, expires_at)
    refresh_token = make_refresh_token(placeholder.id or 0)
    placeholder.session_token_hash = hash_token(access_token)
    placeholder.refresh_token_hash = hash_token(refresh_token)
    session.add(placeholder)
    session.commit()
    session.refresh(placeholder)
    return access_token, refresh_token, placeholder, expires_at


def validate_access_token(session: Session, token: str, *, touch_last_seen: bool = False) -> tuple[UserAuth, AuthSession]:
    parsed = parse_access_token(token)
    if parsed is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session token")
    session_id, access_expires_at = parsed
    if access_expires_at <= now_utc():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired")
    row = session.get(AuthSession, session_id)
    if row is None or row.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session revoked")
    if row.session_token_hash != hash_token(token):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session token")
    if as_aware(row.expires_at) <= now_utc():
        row.revoked_at = now_utc()
        session.add(row)
        session.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired")
    user = session.get(UserAuth, row.user_id)
    if user is None or not user.auth_enabled:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication is not configured")
    if touch_last_seen:
        row.last_seen_at = now_utc()
        session.add(row)
        session.commit()
        session.refresh(row)
    return user, row


def validate_refresh_token(session: Session, token: str) -> tuple[UserAuth, AuthSession]:
    token_hash = hash_token(token)
    row = session.exec(select(AuthSession).where(AuthSession.refresh_token_hash == token_hash)).first()
    if row is None or row.revoked_at is not None or as_aware(row.expires_at) <= now_utc():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")
    user = session.get(UserAuth, row.user_id)
    if user is None or not user.auth_enabled:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication is not configured")
    return user, row


def refresh_session_token(session: Session, row: AuthSession) -> tuple[str, datetime]:
    expires_at = access_expiry()
    access_token = make_access_token(row.id or 0, expires_at)
    row.session_token_hash = hash_token(access_token)
    row.last_seen_at = now_utc()
    session.add(row)
    session.commit()
    session.refresh(row)
    return access_token, expires_at


def revoke_session(session: Session, row: AuthSession) -> AuthSession:
    row.revoked_at = now_utc()
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def reauthenticate_session(session: Session, *, auth_session: AuthSession, user: UserAuth, password: str) -> AuthSession:
    if not verify_password(password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid password")
    auth_session.reauthenticated_at = now_utc()
    auth_session.last_seen_at = now_utc()
    session.add(auth_session)
    session.commit()
    session.refresh(auth_session)
    return auth_session


def has_recent_reauth(auth_session: AuthSession, *, timeout_minutes: int = 10) -> bool:
    if auth_session.reauthenticated_at is None:
        return False
    value = auth_session.reauthenticated_at
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return (now_utc() - value).total_seconds() <= timeout_minutes * 60
