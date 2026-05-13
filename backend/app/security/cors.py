from __future__ import annotations

from collections.abc import Callable

from fastapi import Request, Response
from sqlmodel import Session
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from ..auth.sessions import auth_is_enabled
from ..config import backend_public_url, frontend_public_url
from .local_network import origin_is_allowed


class DynamicCORSMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, session_factory: Callable[[Request], object]):
        super().__init__(app)
        self.session_factory = session_factory

    async def dispatch(self, request: Request, call_next) -> Response:
        origin = request.headers.get("origin")
        allowed = False
        with self.session_factory(request) as session:
            allowed = origin_is_allowed(session, origin, auth_enabled=auth_is_enabled(session))

        if request.method == "OPTIONS":
            response = Response(status_code=200 if allowed else 403)
        else:
            response = await call_next(request)

        if origin and allowed:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Credentials"] = "true"
            response.headers["Access-Control-Allow-Methods"] = "GET,POST,PATCH,PUT,DELETE,OPTIONS"
            response.headers["Access-Control-Allow-Headers"] = request.headers.get("access-control-request-headers", "Authorization,Content-Type")
            response.headers["Vary"] = "Origin"
        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        connect_sources = ["'self'", "http://localhost:8000", "http://127.0.0.1:8000"]
        if backend_public_url():
            connect_sources.append(backend_public_url())  # type: ignore[arg-type]
        if frontend_public_url():
            connect_sources.append(frontend_public_url())  # type: ignore[arg-type]
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Content-Security-Policy", f"default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src {' '.join(connect_sources)}")
        return response
