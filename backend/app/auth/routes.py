from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlmodel import Session, select

from ..config import is_production, login_password_reset_available, login_password_reset_code
from ..core.audit_log import record_audit_log
from ..database import get_session
from ..models import (
    AuthLoginRequest,
    AuthPasswordResetRequest,
    AuthRefreshRequest,
    AuthSession,
    AuthSessionRead,
    AuthSetupRequest,
    AuthStatus,
    AuthTokenResponse,
    ChangePasswordRequest,
    LoginAttempt,
    LoginAttemptRead,
    ReauthRequest,
    UserAuth,
    UserAuthRead,
    utc_now,
)
from ..security.settings import get_security_setting
from .dependencies import get_current_auth
from .password import hash_password, verify_password
from .rate_limit import login_is_rate_limited, record_login_attempt
from .sessions import (
    auth_is_enabled,
    client_ip,
    create_session,
    get_auth_user,
    reauthenticate_session,
    refresh_session_token,
    revoke_session,
    serialize_session,
    user_agent,
    validate_refresh_token,
)


router = APIRouter(prefix="/auth", tags=["auth"])


def token_response(access_token: str, refresh_token: str, access_expires_at, user: UserAuth, auth_session: AuthSession) -> AuthTokenResponse:
    user_read = UserAuthRead(
        id=user.id or 0,
        username=user.username,
        display_name=user.display_name,
        auth_enabled=user.auth_enabled,
        password_set_at=user.password_set_at,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )
    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_at=access_expires_at,
        refresh_expires_at=auth_session.expires_at,
        user=user_read,
        session=serialize_session(auth_session, current_id=auth_session.id),
    )


@router.get("/status", response_model=AuthStatus)
def auth_status(session: Session = Depends(get_session)) -> AuthStatus:
    user = get_auth_user(session)
    local_enabled = bool(get_security_setting(session, "local_network_access_enabled", False))
    return AuthStatus(
        auth_configured=bool(user and user.password_hash),
        auth_enabled=bool(user and user.auth_enabled),
        username=user.username if user else None,
        display_name=user.display_name if user else None,
        local_network_access_enabled=local_enabled,
        requires_setup=not bool(user and user.password_hash),
        password_reset_available=login_password_reset_available(),
    )


@router.post("/setup", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def setup_auth(payload: AuthSetupRequest, request: Request, session: Session = Depends(get_session)) -> AuthTokenResponse:
    existing = get_auth_user(session)
    if existing and existing.auth_enabled and existing.password_hash:
        raise HTTPException(status_code=409, detail="Authentication is already configured")
    user = existing or UserAuth(username=payload.username, password_hash="")
    user.username = payload.username
    user.display_name = payload.display_name
    user.password_hash = hash_password(payload.password)
    user.password_set_at = utc_now()
    user.auth_enabled = True
    user.updated_at = utc_now()
    session.add(user)
    session.commit()
    session.refresh(user)
    access_token, refresh_token, auth_session, access_expires_at = create_session(session, user=user, request=request, device_name=payload.device_name)
    record_audit_log(session, actor="user", module="auth", action="auth_setup_completed", object_type="user_auth", object_id=user.id, after={"username": user.username})
    return token_response(access_token, refresh_token, access_expires_at, user, auth_session)


@router.post("/login", response_model=AuthTokenResponse)
def login(payload: AuthLoginRequest, request: Request, session: Session = Depends(get_session)) -> AuthTokenResponse:
    if login_is_rate_limited(session, username=payload.username, ip_address=client_ip(request)):
        record_login_attempt(session, username=payload.username, ip_address=client_ip(request), user_agent=user_agent(request), success=False, failure_reason="rate_limited")
        raise HTTPException(status_code=429, detail="Too many failed login attempts. Try again later.")
    user = session.exec(select(UserAuth).where(UserAuth.username == payload.username)).first()
    if user is None or not user.auth_enabled or not verify_password(payload.password, user.password_hash):
        record_login_attempt(session, username=payload.username, ip_address=client_ip(request), user_agent=user_agent(request), success=False, failure_reason="invalid_credentials")
        raise HTTPException(status_code=401, detail="Invalid username or password")
    record_login_attempt(session, username=payload.username, ip_address=client_ip(request), user_agent=user_agent(request), success=True)
    access_token, refresh_token, auth_session, access_expires_at = create_session(
        session,
        user=user,
        request=request,
        device_name=payload.device_name,
        trusted_device=payload.trusted_device and bool(get_security_setting(session, "trusted_device_sessions_enabled", True)),
    )
    record_audit_log(session, actor="user", module="auth", action="login_success", object_type="auth_session", object_id=auth_session.id, after={"trusted_device": auth_session.trusted_device})
    return token_response(access_token, refresh_token, access_expires_at, user, auth_session)


@router.post("/reset-password", response_model=AuthTokenResponse)
def reset_password_from_login(payload: AuthPasswordResetRequest, request: Request, session: Session = Depends(get_session)) -> AuthTokenResponse:
    if not login_password_reset_available():
        raise HTTPException(
            status_code=503,
            detail="Password reset is not enabled. Set LOGIN_PASSWORD_RESET_CODE in Railway, redeploy, then use that code here.",
        )
    user = get_auth_user(session)
    if user is None:
        raise HTTPException(status_code=404, detail="No auth user exists yet. Use first-time setup instead.")
    if payload.username and payload.username != user.username:
        record_login_attempt(session, username=payload.username, ip_address=client_ip(request), user_agent=user_agent(request), success=False, failure_reason="invalid_reset")
        raise HTTPException(status_code=401, detail="Invalid username or reset code")

    configured_code = login_password_reset_code()
    if is_production() and not configured_code:
        raise HTTPException(
            status_code=503,
            detail="Production password reset requires LOGIN_PASSWORD_RESET_CODE to be set.",
        )
    if configured_code and not secrets.compare_digest(payload.reset_code or "", configured_code):
        record_login_attempt(session, username=user.username, ip_address=client_ip(request), user_agent=user_agent(request), success=False, failure_reason="invalid_reset")
        raise HTTPException(status_code=401, detail="Invalid username or reset code")

    user.password_hash = hash_password(payload.new_password)
    user.password_set_at = utc_now()
    user.auth_enabled = True
    user.updated_at = utc_now()
    session.add(user)

    active_sessions = session.exec(select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked_at == None)).all()  # noqa: E711
    for row in active_sessions:
        row.revoked_at = utc_now()
        session.add(row)
    session.commit()
    session.refresh(user)

    access_token, refresh_token, auth_session, access_expires_at = create_session(
        session,
        user=user,
        request=request,
        device_name=payload.device_name,
        trusted_device=payload.trusted_device and bool(get_security_setting(session, "trusted_device_sessions_enabled", True)),
    )
    record_login_attempt(session, username=user.username, ip_address=client_ip(request), user_agent=user_agent(request), success=True)
    record_audit_log(
        session,
        actor="user",
        module="auth",
        action="password_reset_from_login",
        object_type="user_auth",
        object_id=user.id,
        after={"revoked_sessions": len(active_sessions), "trusted_device": auth_session.trusted_device},
    )
    return token_response(access_token, refresh_token, access_expires_at, user, auth_session)


@router.post("/refresh", response_model=AuthTokenResponse)
def refresh(payload: AuthRefreshRequest, session: Session = Depends(get_session)) -> AuthTokenResponse:
    user, auth_session = validate_refresh_token(session, payload.refresh_token)
    access_token, access_expires_at = refresh_session_token(session, auth_session)
    return token_response(access_token, payload.refresh_token, access_expires_at, user, auth_session)


@router.post("/logout")
def logout(auth: tuple[UserAuth, AuthSession] = Depends(get_current_auth), session: Session = Depends(get_session)) -> dict[str, str]:
    _, auth_session = auth
    db_session = session.get(AuthSession, auth_session.id)
    if db_session is not None:
        revoke_session(session, db_session)
    record_audit_log(session, actor="user", module="auth", action="logout", object_type="auth_session", object_id=auth_session.id)
    return {"status": "logged_out"}


@router.post("/reauth", response_model=AuthSessionRead)
def reauth(payload: ReauthRequest, auth: tuple[UserAuth, AuthSession] = Depends(get_current_auth), session: Session = Depends(get_session)) -> AuthSessionRead:
    user, auth_session = auth
    db_session = session.get(AuthSession, auth_session.id)
    if db_session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    refreshed = reauthenticate_session(session, auth_session=db_session, user=user, password=payload.password)
    record_audit_log(session, actor="user", module="auth", action="reauth_success", object_type="auth_session", object_id=refreshed.id)
    return serialize_session(refreshed, current_id=refreshed.id)


@router.get("/me", response_model=UserAuthRead | None)
def me(session: Session = Depends(get_session)) -> UserAuth | None:
    return get_auth_user(session)


@router.post("/change-password", response_model=UserAuthRead)
def change_password(payload: ChangePasswordRequest, auth: tuple[UserAuth, AuthSession] = Depends(get_current_auth), session: Session = Depends(get_session)) -> UserAuth:
    user, _ = auth
    db_user = session.get(UserAuth, user.id)
    if db_user is None or not verify_password(payload.current_password, db_user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid current password")
    db_user.password_hash = hash_password(payload.new_password)
    db_user.password_set_at = utc_now()
    db_user.updated_at = utc_now()
    session.add(db_user)
    other_sessions = session.exec(select(AuthSession).where(AuthSession.user_id == db_user.id, AuthSession.revoked_at == None)).all()  # noqa: E711
    for row in other_sessions:
        row.revoked_at = utc_now()
        session.add(row)
    session.commit()
    session.refresh(db_user)
    record_audit_log(session, actor="user", module="auth", action="password_changed", object_type="user_auth", object_id=db_user.id)
    return db_user


@router.post("/lock")
def lock(auth: tuple[UserAuth, AuthSession] = Depends(get_current_auth), session: Session = Depends(get_session)) -> dict[str, str]:
    _, auth_session = auth
    db_session = session.get(AuthSession, auth_session.id)
    if db_session is not None:
        revoke_session(session, db_session)
    record_audit_log(session, actor="user", module="auth", action="lock", object_type="auth_session", object_id=auth_session.id)
    return {"status": "locked"}


@router.get("/sessions", response_model=list[AuthSessionRead])
def sessions(auth: tuple[UserAuth, AuthSession] = Depends(get_current_auth), session: Session = Depends(get_session)) -> list[AuthSessionRead]:
    user, current = auth
    rows = session.exec(select(AuthSession).where(AuthSession.user_id == user.id).order_by(AuthSession.created_at.desc())).all()
    return [serialize_session(row, current_id=current.id) for row in rows]


@router.post("/sessions/{session_id}/revoke", response_model=AuthSessionRead)
def revoke_auth_session(session_id: int, auth: tuple[UserAuth, AuthSession] = Depends(get_current_auth), session: Session = Depends(get_session)) -> AuthSessionRead:
    user, current = auth
    row = session.get(AuthSession, session_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Session not found")
    revoke_session(session, row)
    record_audit_log(session, actor="user", module="auth", action="session_revoked", object_type="auth_session", object_id=row.id)
    return serialize_session(row, current_id=current.id)


@router.post("/sessions/revoke-all-others")
def revoke_all_other_sessions(auth: tuple[UserAuth, AuthSession] = Depends(get_current_auth), session: Session = Depends(get_session)) -> dict[str, int]:
    user, current = auth
    rows = session.exec(select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.id != current.id, AuthSession.revoked_at == None)).all()  # noqa: E711
    for row in rows:
        row.revoked_at = utc_now()
        session.add(row)
    session.commit()
    record_audit_log(session, actor="user", module="auth", action="revoke_all_other_sessions", object_type="auth_session", object_id=current.id, after={"count": len(rows)})
    return {"revoked": len(rows)}


@router.patch("/sessions/{session_id}/trusted", response_model=AuthSessionRead)
def set_trusted_session(session_id: int, trusted_device: bool, auth: tuple[UserAuth, AuthSession] = Depends(get_current_auth), session: Session = Depends(get_session)) -> AuthSessionRead:
    user, current = auth
    row = session.get(AuthSession, session_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Session not found")
    row.trusted_device = trusted_device
    row.updated_at = utc_now() if hasattr(row, "updated_at") else None
    session.add(row)
    session.commit()
    session.refresh(row)
    record_audit_log(session, actor="user", module="auth", action="session_trusted_changed", object_type="auth_session", object_id=row.id, after={"trusted_device": trusted_device})
    return serialize_session(row, current_id=current.id)


@router.get("/login-attempts", response_model=list[LoginAttemptRead])
def login_attempts(auth: tuple[UserAuth, AuthSession] = Depends(get_current_auth), session: Session = Depends(get_session)) -> list[LoginAttempt]:
    return list(session.exec(select(LoginAttempt).order_by(LoginAttempt.created_at.desc()).limit(100)).all())
