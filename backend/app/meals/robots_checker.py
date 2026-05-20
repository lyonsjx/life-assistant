from __future__ import annotations

import ipaddress
import socket
import threading
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import httpx

from ..config import is_production


BROWSER_USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:126.0) Gecko/20100101 Firefox/126.0"
USER_AGENT = BROWSER_USER_AGENT
BLOCKED_PATH_HINTS = ("/login", "/signin", "/sign-in", "/account", "/checkout", "/cart", "/wp-admin")


@dataclass
class RobotsResult:
    robots_url: str
    checked: bool = False
    allowed: bool = True
    sitemaps: list[str] = field(default_factory=list)
    error_message: str | None = None
    parser: RobotFileParser | None = None


def normalize_source_url(source_url: str) -> str:
    parsed = urlparse(source_url.strip())
    if not parsed.scheme:
        parsed = urlparse(f"https://{source_url.strip()}")
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Only http and https recipe sites can be imported.")
    if not parsed.netloc:
        raise ValueError("Recipe site URL must include a domain.")
    normalized_path = parsed.path or "/"
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), normalized_path, "", "", ""))


def normalized_domain(source_url: str) -> str:
    return urlparse(normalize_source_url(source_url)).netloc.lower()


def normalized_url(value: str) -> str:
    parsed = urlparse(normalize_source_url(value))
    path = parsed.path.rstrip("/") or "/"
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), path, "", parsed.query, ""))


def same_domain(url: str, domain: str) -> bool:
    return urlparse(url).netloc.lower() == domain.lower()


def fetch_headers(url: str) -> dict[str, str]:
    parsed = urlparse(normalize_source_url(url))
    root = f"{parsed.scheme}://{parsed.netloc}/"
    return {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": root,
    }


def blocked_access_message(url: str, status_code: int) -> str:
    domain = urlparse(normalize_source_url(url)).netloc.lower()
    return f"{domain} refused automated access (HTTP {status_code}). Some sites actively block scrapers. Try a specific recipe URL after browsing the site yourself, or use a different source."


def _resolve_host_addresses(host: str, timeout_seconds: float) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    addresses: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
    errors: list[BaseException] = []

    def resolve() -> None:
        try:
            addresses.extend(ipaddress.ip_address(info[4][0]) for info in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM))
        except BaseException as exc:  # pragma: no cover - re-raised in caller.
            errors.append(exc)

    thread = threading.Thread(target=resolve, daemon=True)
    thread.start()
    thread.join(timeout_seconds)
    if thread.is_alive():
        raise TimeoutError(f"Timed out resolving recipe site host: {host}")
    if errors:
        raise errors[0]
    return list(dict.fromkeys(addresses))


def block_private_target(url: str, *, allow_private: bool = False, resolve_dns: bool = True, dns_timeout_seconds: float = 3) -> None:
    parsed = urlparse(normalize_source_url(url))
    host = parsed.hostname or ""
    if allow_private or not is_production():
        return
    try:
        addresses = [ipaddress.ip_address(host)]
    except ValueError:
        if not resolve_dns:
            return
        try:
            addresses = _resolve_host_addresses(host, dns_timeout_seconds)
        except TimeoutError as exc:
            raise ValueError(f"Could not resolve recipe site host quickly enough: {host}") from exc
        except (socket.gaierror, OSError) as exc:
            raise ValueError(f"Could not resolve recipe site host: {host}") from exc
    for address in addresses:
        if address.is_private or address.is_loopback or address.is_link_local or address.is_reserved or address.is_multicast:
            raise ValueError("Private, localhost, and internal network recipe import targets are blocked in production.")


def fetch_text(url: str, *, timeout: float = 15) -> tuple[str, str, str]:
    block_private_target(url)
    response = httpx.get(url, follow_redirects=True, timeout=timeout, headers=fetch_headers(url))
    if response.status_code in {401, 402, 403, 451}:
        raise RuntimeError(blocked_access_message(url, response.status_code))
    response.raise_for_status()
    return response.text, str(response.url), response.headers.get("content-type", "")


def fetch_robots(source_url: str) -> RobotsResult:
    normalized = normalize_source_url(source_url)
    robots_url = urljoin(normalized, "/robots.txt")
    result = RobotsResult(robots_url=robots_url)
    try:
        text, final_url, _ = fetch_text(robots_url, timeout=10)
        parser = RobotFileParser()
        parser.set_url(final_url)
        parser.parse(text.splitlines())
        result.checked = True
        result.allowed = parser.can_fetch(USER_AGENT, normalized)
        result.sitemaps = list(parser.site_maps() or [])
        result.parser = parser
    except Exception as exc:
        result.checked = True
        result.allowed = True
        result.error_message = str(exc)
    return result


def path_is_allowed(url: str, robots: RobotsResult | None) -> bool:
    path = urlparse(url).path.lower()
    if any(hint in path for hint in BLOCKED_PATH_HINTS):
        return False
    if robots and robots.parser is not None:
        return robots.parser.can_fetch(USER_AGENT, url)
    return True
