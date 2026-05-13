from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

from sqlmodel import Session, select

from ..config import cors_allowed_origins, is_production
from ..models import AllowedOrigin, LocalNetworkSettings, TrustedNetwork
from .settings import get_security_setting


DEFAULT_ALLOWED_ORIGINS = {
    "http://localhost:5173",
    "http://127.0.0.1:5173",
}

LOCAL_DEV_ORIGIN_HOSTS = {"localhost", "127.0.0.1", "::1"}


def detected_lan_ip() -> str | None:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        try:
            hostname = socket.gethostname()
            return socket.gethostbyname(hostname)
        except OSError:
            return None


def configured_allowed_origins(session: Session) -> set[str]:
    rows = session.exec(select(AllowedOrigin).where(AllowedOrigin.enabled == True)).all()  # noqa: E712
    return {row.origin.rstrip("/") for row in rows} | cors_allowed_origins()


def local_network_settings(session: Session) -> LocalNetworkSettings:
    port = int(get_security_setting(session, "bind_port", 8000))
    lan_ip = detected_lan_ip()
    trusted = list(session.exec(select(TrustedNetwork).where(TrustedNetwork.enabled == True)).all())  # noqa: E712
    return LocalNetworkSettings(
        local_network_access_enabled=bool(get_security_setting(session, "local_network_access_enabled", False)),
        bind_host=str(get_security_setting(session, "bind_host", "127.0.0.1")),
        bind_port=port,
        allowed_origins=sorted(DEFAULT_ALLOWED_ORIGINS | configured_allowed_origins(session)),
        trusted_networks=trusted,
        require_auth_for_local_network=bool(get_security_setting(session, "require_auth_for_local_network", True)),
        detected_local_url=f"http://{lan_ip}:{port}" if lan_ip else None,
    )


def origin_host(origin: str) -> str | None:
    try:
        return urlparse(origin).hostname
    except Exception:
        return None


def origin_is_local_dev(origin: str) -> bool:
    if is_production():
        return False
    try:
        parsed = urlparse(origin)
    except Exception:
        return False
    return parsed.scheme == "http" and (parsed.hostname or "") in LOCAL_DEV_ORIGIN_HOSTS


def origin_is_in_trusted_network(origin: str, networks: list[TrustedNetwork]) -> bool:
    host = origin_host(origin)
    if not host:
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    for network in networks:
        try:
            if ip in ipaddress.ip_network(network.cidr_range, strict=False):
                return True
        except ValueError:
            continue
    return False


def origin_is_allowed(session: Session, origin: str | None, *, auth_enabled: bool) -> bool:
    if not origin:
        return True
    clean = origin.rstrip("/")
    if is_production() and clean == "*":
        return False
    if origin_is_local_dev(clean):
        return True
    if clean in DEFAULT_ALLOWED_ORIGINS or clean in configured_allowed_origins(session):
        return True
    if clean == "*":
        return bool(get_security_setting(session, "allow_wildcard_cors", False)) and not auth_enabled
    settings = local_network_settings(session)
    if settings.local_network_access_enabled and origin_is_in_trusted_network(clean, settings.trusted_networks):
        return True
    return False
