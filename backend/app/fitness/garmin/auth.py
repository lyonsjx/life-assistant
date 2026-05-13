from __future__ import annotations

import base64
import hashlib
import os
from pathlib import Path

from cryptography.fernet import Fernet


def _read_local_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    values: dict[str, str] = {}
    for raw_line in path.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def local_env() -> dict[str, str]:
    backend_dir = Path(__file__).resolve().parents[3]
    values = _read_local_env_file(backend_dir / ".env")
    values.update(_read_local_env_file(backend_dir / ".env.local"))
    return values


def env(name: str, default: str = "") -> str:
    values = local_env()
    if name in values:
        return values[name]
    return os.getenv(name, default)


def encryption_secret() -> str:
    return env("GARMIN_SESSION_ENCRYPTION_KEY") or env("LIFE_ASSISTANT_TOKEN_KEY") or env("CALENDAR_TOKEN_ENCRYPTION_KEY") or "life-assistant-local-garmin-session-key"


def _fernet() -> Fernet:
    digest = hashlib.sha256(encryption_secret().encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_session_json(value: str | None) -> str | None:
    if not value:
        return None
    return _fernet().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_session_json(value: str | None) -> str | None:
    if not value:
        return None
    return _fernet().decrypt(value.encode("utf-8")).decode("utf-8")

