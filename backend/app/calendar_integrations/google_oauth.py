from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
from urllib.parse import urlencode

import httpx
from cryptography.fernet import Fernet, InvalidToken

from ..config import backend_public_url


GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
DEFAULT_GOOGLE_CALENDAR_SCOPES = "openid email https://www.googleapis.com/auth/calendar"
DEFAULT_GOOGLE_CALENDAR_NAME = "Life Assistant"


def _read_local_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    values: dict[str, str] = {}
    for raw_line in path.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            values[key] = value
    return values


def _local_env() -> dict[str, str]:
    backend_dir = Path(__file__).resolve().parents[2]
    values = _read_local_env_file(backend_dir / ".env")
    values.update(_read_local_env_file(backend_dir / ".env.local"))
    return values


def _env(name: str, default: str = "") -> str:
    if name in os.environ:
        return os.getenv(name) or default
    values = _local_env()
    if name in values:
        return values[name]
    return default


@dataclass(frozen=True)
class GoogleOAuthConfig:
    client_id: str
    client_secret: str
    redirect_uri: str
    scopes: list[str]
    encryption_secret: str
    encryption_secret_candidates: tuple[str, ...]
    calendar_name: str

    @property
    def configured(self) -> bool:
        return bool(self.client_id and self.client_secret and self.redirect_uri)


def get_google_oauth_config() -> GoogleOAuthConfig:
    client_id = _env("GOOGLE_CLIENT_ID", "")
    client_secret = _env("GOOGLE_CLIENT_SECRET", "")
    default_redirect = f"{backend_public_url().rstrip('/')}/calendar/google/callback" if backend_public_url() else "http://localhost:8000/calendar/google/callback"
    redirect_uri = _env("GOOGLE_REDIRECT_URI", default_redirect)
    scopes = _env("GOOGLE_CALENDAR_SCOPES", DEFAULT_GOOGLE_CALENDAR_SCOPES).split()
    calendar_name = _env("GOOGLE_CALENDAR_NAME", DEFAULT_GOOGLE_CALENDAR_NAME)
    raw_encryption_candidates = [
        _env("CALENDAR_TOKEN_ENCRYPTION_KEY"),
        _env("LIFE_ASSISTANT_TOKEN_KEY"),
        _env("ENCRYPTION_KEY"),
        client_secret,
        "life-assistant-local-calendar-token-key",
    ]
    encryption_candidates = tuple(dict.fromkeys(secret for secret in raw_encryption_candidates if secret))
    encryption_secret = encryption_candidates[0]
    return GoogleOAuthConfig(
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=redirect_uri,
        scopes=scopes,
        encryption_secret=encryption_secret,
        encryption_secret_candidates=encryption_candidates,
        calendar_name=calendar_name,
    )


def _fernet_from_secret(secret: str) -> Fernet:
    digest = hashlib.sha256(secret.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _fernet(config: GoogleOAuthConfig) -> Fernet:
    return _fernet_from_secret(config.encryption_secret)


def encrypt_token(value: str | None, config: GoogleOAuthConfig | None = None) -> str | None:
    if not value:
        return None
    return _fernet(config or get_google_oauth_config()).encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_token(value: str | None, config: GoogleOAuthConfig | None = None) -> str | None:
    if not value:
        return None
    oauth_config = config or get_google_oauth_config()
    candidates = tuple(dict.fromkeys((oauth_config.encryption_secret, *oauth_config.encryption_secret_candidates)))
    last_error: InvalidToken | None = None
    for secret in candidates:
        try:
            return _fernet_from_secret(secret).decrypt(value.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            last_error = exc
            continue
    raise RuntimeError("Stored Google Calendar token could not be decrypted. Check CALENDAR_TOKEN_ENCRYPTION_KEY/ENCRYPTION_KEY and do not rotate it after connecting Google Calendar.") from last_error


def build_oauth_state(config: GoogleOAuthConfig | None = None) -> str:
    oauth_config = config or get_google_oauth_config()
    nonce = secrets.token_urlsafe(18)
    issued_at = str(int(datetime.now(timezone.utc).timestamp()))
    payload = f"{nonce}.{issued_at}"
    signature = hmac.new(oauth_config.encryption_secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{signature}"


def verify_oauth_state(state: str, config: GoogleOAuthConfig | None = None, max_age_seconds: int = 600) -> bool:
    oauth_config = config or get_google_oauth_config()
    parts = state.split(".")
    if len(parts) != 3:
        return False
    nonce, issued_at, provided_signature = parts
    payload = f"{nonce}.{issued_at}"
    expected_signature = hmac.new(oauth_config.encryption_secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_signature, provided_signature):
        return False
    try:
        issued = datetime.fromtimestamp(int(issued_at), tz=timezone.utc)
    except ValueError:
        return False
    return datetime.now(timezone.utc) - issued <= timedelta(seconds=max_age_seconds)


def build_authorization_url(config: GoogleOAuthConfig | None = None) -> str:
    oauth_config = config or get_google_oauth_config()
    query = urlencode(
        {
            "client_id": oauth_config.client_id,
            "redirect_uri": oauth_config.redirect_uri,
            "response_type": "code",
            "scope": " ".join(oauth_config.scopes),
            "access_type": "offline",
            "include_granted_scopes": "true",
            "prompt": "consent",
            "state": build_oauth_state(oauth_config),
        }
    )
    return f"{GOOGLE_AUTH_URL}?{query}"


def exchange_code_for_tokens(code: str, config: GoogleOAuthConfig | None = None) -> dict:
    oauth_config = config or get_google_oauth_config()
    response = httpx.post(
        GOOGLE_TOKEN_URL,
        data={
            "client_id": oauth_config.client_id,
            "client_secret": oauth_config.client_secret,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": oauth_config.redirect_uri,
        },
        timeout=20,
    )
    if response.status_code >= 400:
        raise RuntimeError(response.text)
    return response.json()


def parse_email_from_id_token(id_token: str | None) -> str | None:
    if not id_token:
        return None
    parts = id_token.split(".")
    if len(parts) < 2:
        return None
    payload = parts[1] + "=" * (-len(parts[1]) % 4)
    try:
        decoded = base64.urlsafe_b64decode(payload.encode("utf-8"))
        claims = json.loads(decoded)
    except (ValueError, json.JSONDecodeError):
        return None
    email = claims.get("email")
    return email if isinstance(email, str) else None
