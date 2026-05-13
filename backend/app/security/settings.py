from __future__ import annotations

import json
from typing import Any

from sqlmodel import Session, select

from ..models import SecuritySetting, utc_now


DEFAULT_SECURITY_SETTINGS: dict[str, tuple[Any, str]] = {
    "local_network_access_enabled": (False, "Whether the backend may be intentionally exposed to trusted LAN clients."),
    "bind_host": ("127.0.0.1", "Recommended host for the backend server."),
    "bind_port": (8000, "Recommended backend port."),
    "require_auth_for_local_network": (True, "Require authentication whenever LAN access is enabled."),
    "reauth_timeout_minutes": (10, "How long recent authentication is valid for sensitive actions."),
    "trusted_device_sessions_enabled": (True, "Allow trusted devices to keep refresh sessions longer."),
    "allow_wildcard_cors": (False, "Unsafe debug-only escape hatch; denied when authentication is enabled."),
}


def encode_setting(value: Any) -> str:
    return json.dumps(value, default=str, sort_keys=True)


def decode_setting(value_json: str, default: Any = None) -> Any:
    try:
        return json.loads(value_json)
    except json.JSONDecodeError:
        return default


def seed_default_security_settings(session: Session) -> None:
    for key, (value, description) in DEFAULT_SECURITY_SETTINGS.items():
        existing = session.exec(select(SecuritySetting).where(SecuritySetting.key == key)).first()
        if existing is None:
            session.add(SecuritySetting(key=key, value_json=encode_setting(value), description=description))
    session.commit()


def get_security_setting(session: Session, key: str, default: Any = None) -> Any:
    seed_default_security_settings(session)
    setting = session.exec(select(SecuritySetting).where(SecuritySetting.key == key)).first()
    if setting is None:
        return default
    return decode_setting(setting.value_json, default)


def set_security_setting(session: Session, key: str, value: Any, description: str | None = None) -> SecuritySetting:
    seed_default_security_settings(session)
    setting = session.exec(select(SecuritySetting).where(SecuritySetting.key == key)).first()
    if setting is None:
        setting = SecuritySetting(key=key, value_json=encode_setting(value), description=description)
    else:
        setting.value_json = encode_setting(value)
        if description is not None:
            setting.description = description
        setting.updated_at = utc_now()
    session.add(setting)
    session.commit()
    session.refresh(setting)
    return setting


def list_security_settings(session: Session) -> list[SecuritySetting]:
    seed_default_security_settings(session)
    return list(session.exec(select(SecuritySetting).order_by(SecuritySetting.key)).all())

