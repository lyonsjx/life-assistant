from __future__ import annotations

from collections.abc import Callable
from datetime import timezone

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from ..auth.sessions import auth_is_enabled, has_recent_reauth, validate_access_token
from ..config import auth_required
from .settings import get_security_setting


OPEN_PATHS = (
    "/health",
    "/auth/status",
    "/auth/setup",
    "/auth/login",
    "/auth/reset-password",
    "/auth/refresh",
    "/calendar/google/callback",
    "/core/health/production",
    "/core/health/mobile-summary",
)

OPEN_PREFIXES = (
    "/docs",
    "/redoc",
    "/openapi.json",
    "/static/",
)

SENSITIVE_RULES: tuple[tuple[str | None, str], ...] = (
    ("DELETE", "/core/backups/"),
    ("POST", "/core/restores/restore"),
    ("POST", "/settings/export-settings"),
    ("POST", "/settings/reset-module"),
    ("POST", "/settings/reset-demo-data"),
    ("DELETE", "/housework/photos/"),
    ("DELETE", "/finance/transactions/"),
    ("POST", "/fitness/garmin/clear-session"),
    ("POST", "/calendar/google/disconnect"),
    ("POST", "/assistant/history/clear"),
    ("DELETE", "/assistant/conversations/"),
    ("POST", "/auth/change-password"),
    ("PATCH", "/security/settings"),
    ("PATCH", "/security/local-network"),
    ("POST", "/security/allowed-origins"),
    ("DELETE", "/security/allowed-origins/"),
)


def is_open_path(path: str) -> bool:
    return path in OPEN_PATHS or any(path.startswith(prefix) for prefix in OPEN_PREFIXES)


def is_sensitive_path(method: str, path: str) -> bool:
    for rule_method, prefix in SENSITIVE_RULES:
        if rule_method is not None and method != rule_method:
            continue
        if path.startswith(prefix):
            return True
    return False


class AuthMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, session_factory: Callable[[Request], object]):
        super().__init__(app)
        self.session_factory = session_factory

    async def dispatch(self, request: Request, call_next):
        if request.method == "OPTIONS" or is_open_path(request.url.path):
            return await call_next(request)

        with self.session_factory(request) as session:
            if not auth_is_enabled(session):
                if auth_required():
                    return JSONResponse({"detail": "Authentication setup required"}, status_code=401)
                return await call_next(request)

            header = request.headers.get("authorization", "")
            scheme, _, token = header.partition(" ")
            if scheme.lower() != "bearer" or not token:
                return JSONResponse({"detail": "Authentication required"}, status_code=401)
            try:
                user, auth_session = validate_access_token(session, token)
            except Exception as exc:
                detail = getattr(exc, "detail", "Authentication required")
                status_code = getattr(exc, "status_code", 401)
                return JSONResponse({"detail": detail}, status_code=status_code)

            if is_sensitive_path(request.method, request.url.path):
                timeout = int(get_security_setting(session, "reauth_timeout_minutes", 10))
                if not has_recent_reauth(auth_session, timeout_minutes=timeout):
                    return JSONResponse({"detail": "Recent authentication required", "reauth_required": True}, status_code=403)

            request.state.auth_user = user
            request.state.auth_session = auth_session
            request.state.auth_session_id = auth_session.id
        return await call_next(request)
