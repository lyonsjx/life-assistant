from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from ..auth.dependencies import get_current_auth
from ..auth.sessions import auth_is_enabled
from ..core.audit_log import record_audit_log
from ..core.backups import create_database_backup
from ..core.review_queue import create_review_item
from ..core.system_log import record_system_log
from ..database import get_session
from ..models import (
    AllowedOrigin,
    AllowedOriginCreate,
    AllowedOriginRead,
    AuthSession,
    BackupRunRequest,
    LocalNetworkSettings,
    LocalNetworkSettingsUpdate,
    SecuritySetting,
    SecuritySettingRead,
    SecuritySettingUpdate,
    TrustedNetwork,
    TrustedNetworkRead,
    UserAuth,
    utc_now,
)
from .local_network import local_network_settings
from .settings import get_security_setting, list_security_settings, set_security_setting


router = APIRouter(prefix="/security", tags=["security"])


def maybe_backup_security_change(session: Session) -> None:
    try:
        create_database_backup(session, BackupRunRequest(backup_type="database"))
    except Exception as exc:
        record_system_log(session, level="warning", module="security", message="Pre-security-change backup failed", details={"error": str(exc)})


def ensure_no_wildcard_when_auth_enabled(session: Session, origin: str) -> None:
    if origin.strip() == "*" and auth_is_enabled(session):
        record_system_log(session, level="warning", module="security", message="Wildcard CORS origin rejected while auth is enabled")
        create_review_item(
            session,
            source_module="security",
            source_object_type="allowed_origin",
            source_object_id=0,
            title="Wildcard CORS origin was rejected",
            description="Wildcard CORS is not allowed while authentication is enabled.",
            severity="important",
            action_url="/settings/security",
        )
        raise HTTPException(status_code=400, detail="Wildcard CORS is not allowed when authentication is enabled")


@router.get("/settings", response_model=list[SecuritySettingRead])
def security_settings(auth: tuple[UserAuth, AuthSession] = Depends(get_current_auth), session: Session = Depends(get_session)) -> list[SecuritySetting]:
    return list_security_settings(session)


@router.patch("/settings", response_model=list[SecuritySettingRead])
def update_security_settings(
    updates: dict[str, SecuritySettingUpdate],
    auth: tuple[UserAuth, AuthSession] = Depends(get_current_auth),
    session: Session = Depends(get_session),
) -> list[SecuritySetting]:
    maybe_backup_security_change(session)
    before = {item.key: item.value_json for item in list_security_settings(session)}
    for key, update in updates.items():
        if update.value_json is not None:
            if key == "allow_wildcard_cors" and update.value_json.lower() == "true" and auth_is_enabled(session):
                raise HTTPException(status_code=400, detail="Wildcard CORS is not allowed when authentication is enabled")
            set_security_setting(session, key, update.value_json if key.startswith("raw_") else __import__("json").loads(update.value_json), update.description)
    record_audit_log(session, actor="user", module="security", action="security_settings_changed", object_type="security_settings", before=before, after={item.key: item.value_json for item in list_security_settings(session)})
    return list_security_settings(session)


@router.get("/local-network", response_model=LocalNetworkSettings)
def get_local_network(auth: tuple[UserAuth, AuthSession] = Depends(get_current_auth), session: Session = Depends(get_session)) -> LocalNetworkSettings:
    return local_network_settings(session)


@router.patch("/local-network", response_model=LocalNetworkSettings)
def update_local_network(
    update: LocalNetworkSettingsUpdate,
    auth: tuple[UserAuth, AuthSession] = Depends(get_current_auth),
    session: Session = Depends(get_session),
) -> LocalNetworkSettings:
    if update.local_network_access_enabled and not auth_is_enabled(session):
        create_review_item(
            session,
            source_module="security",
            source_object_type="local_network_access",
            source_object_id=0,
            title="Set a password before enabling local network access",
            description="Local network access requires authentication so the app is not exposed on your LAN without a login.",
            severity="important",
            action_url="/settings/security",
        )
        raise HTTPException(status_code=400, detail="Authentication must be configured before enabling local network access")
    maybe_backup_security_change(session)
    before = local_network_settings(session).model_dump()
    for key, value in update.model_dump(exclude_unset=True).items():
        set_security_setting(session, key, value)
    if update.local_network_access_enabled:
        record_system_log(
            session,
            level="warning",
            module="security",
            message="Local network access enabled",
            details={"warning": "Only enable this on trusted networks. Do not expose this app to the public internet."},
        )
    record_audit_log(session, actor="user", module="security", action="local_network_settings_changed", object_type="security_settings", before=before, after=local_network_settings(session).model_dump())
    return local_network_settings(session)


@router.get("/allowed-origins", response_model=list[AllowedOriginRead])
def allowed_origins(auth: tuple[UserAuth, AuthSession] = Depends(get_current_auth), session: Session = Depends(get_session)) -> list[AllowedOrigin]:
    return list(session.exec(select(AllowedOrigin).order_by(AllowedOrigin.origin)).all())


@router.post("/allowed-origins", response_model=AllowedOriginRead, status_code=status.HTTP_201_CREATED)
def add_allowed_origin(
    payload: AllowedOriginCreate,
    auth: tuple[UserAuth, AuthSession] = Depends(get_current_auth),
    session: Session = Depends(get_session),
) -> AllowedOrigin:
    ensure_no_wildcard_when_auth_enabled(session, payload.origin)
    existing = session.exec(select(AllowedOrigin).where(AllowedOrigin.origin == payload.origin.rstrip("/"))).first()
    if existing is not None:
        existing.enabled = payload.enabled
        existing.description = payload.description
        existing.updated_at = utc_now()
        origin = existing
    else:
        origin = AllowedOrigin(origin=payload.origin.rstrip("/"), description=payload.description, enabled=payload.enabled)
    session.add(origin)
    session.commit()
    session.refresh(origin)
    record_audit_log(session, actor="user", module="security", action="allowed_origin_added", object_type="allowed_origin", object_id=origin.id, after=origin.model_dump())
    return origin


@router.delete("/allowed-origins/{origin_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_allowed_origin(
    origin_id: int,
    auth: tuple[UserAuth, AuthSession] = Depends(get_current_auth),
    session: Session = Depends(get_session),
) -> None:
    origin = session.get(AllowedOrigin, origin_id)
    if origin is None:
        raise HTTPException(status_code=404, detail="Allowed origin not found")
    before = origin.model_dump()
    session.delete(origin)
    session.commit()
    record_audit_log(session, actor="user", module="security", action="allowed_origin_removed", object_type="allowed_origin", object_id=origin_id, before=before)

