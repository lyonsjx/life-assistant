from __future__ import annotations

from ..models import CalendarIntegration, utc_now
from .google_client import token_expiry_from_seconds
from .google_oauth import GoogleOAuthConfig, decrypt_token, encrypt_token, get_google_oauth_config


def store_google_tokens(
    integration: CalendarIntegration,
    *,
    access_token: str | None,
    refresh_token: str | None,
    expires_in: int | None,
    config: GoogleOAuthConfig | None = None,
) -> CalendarIntegration:
    oauth_config = config or get_google_oauth_config()
    if access_token:
        integration.access_token_encrypted = encrypt_token(access_token, oauth_config)
    if refresh_token:
        integration.refresh_token_encrypted = encrypt_token(refresh_token, oauth_config)
    integration.token_expiry = token_expiry_from_seconds(expires_in)
    integration.updated_at = utc_now()
    return integration


def load_access_token(integration: CalendarIntegration, config: GoogleOAuthConfig | None = None) -> str | None:
    return decrypt_token(integration.access_token_encrypted, config or get_google_oauth_config())


def load_refresh_token(integration: CalendarIntegration, config: GoogleOAuthConfig | None = None) -> str | None:
    return decrypt_token(integration.refresh_token_encrypted, config or get_google_oauth_config())
