from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
import json
from typing import Any

from sqlmodel import Session

from ...models import GarminIntegration
from .auth import decrypt_session_json, env


class GarminClientError(RuntimeError):
    pass


class GarminAuthError(GarminClientError):
    pass


_client_factory: Callable[..., Any] | None = None


def set_garmin_client_factory(factory: Callable[..., Any] | None) -> None:
    """Test hook for mocked python-garminconnect clients."""
    global _client_factory
    _client_factory = factory


def package_available() -> bool:
    try:
        import garminconnect  # noqa: F401
    except Exception:
        return False
    return True


def _call_first(raw_client: Any, names: list[str], *args: Any) -> Any:
    last_error: Exception | None = None
    for name in names:
        method = getattr(raw_client, name, None)
        if not callable(method):
            continue
        try:
            return method(*args)
        except TypeError as exc:
            last_error = exc
            continue
    if last_error is not None:
        raise last_error
    raise AttributeError(f"Garmin client does not expose any of: {', '.join(names)}")


@dataclass
class GarminClientAdapter:
    raw_client: Any

    def get_activities(self, start_date: date, end_date: date) -> list[dict]:
        try:
            data = _call_first(self.raw_client, ["get_activities_by_date"], start_date.isoformat(), end_date.isoformat())
        except Exception:
            data = _call_first(self.raw_client, ["get_activities"], 0, 100)
        return data if isinstance(data, list) else []

    def get_activity_details(self, activity_id: str) -> dict:
        try:
            data = _call_first(self.raw_client, ["get_activity_details", "get_activity"], activity_id)
        except Exception:
            return {}
        return data if isinstance(data, dict) else {}

    def get_daily_steps(self, target_date: date) -> dict | list:
        for names in (["get_steps_data"], ["get_daily_steps"], ["get_stats"], ["get_user_summary"]):
            try:
                data = _call_first(self.raw_client, names, target_date.isoformat())
                if data:
                    return data
            except Exception:
                continue
        return {}

    def get_daily_health(self, target_date: date) -> dict:
        for names in (["get_user_summary"], ["get_stats"], ["get_daily_summary"]):
            try:
                data = _call_first(self.raw_client, names, target_date.isoformat())
                if isinstance(data, dict):
                    return data
            except Exception:
                continue
        return {}

    def get_sleep(self, target_date: date) -> dict:
        for names in (["get_sleep_data"], ["get_sleep"]):
            try:
                data = _call_first(self.raw_client, names, target_date.isoformat())
                if isinstance(data, dict):
                    return data
            except Exception:
                continue
        return {}

    def get_recovery(self, target_date: date) -> dict:
        merged: dict[str, Any] = {}
        for names in (["get_training_readiness"], ["get_training_status"], ["get_recovery_time"], ["get_hrv_data"]):
            try:
                data = _call_first(self.raw_client, names, target_date.isoformat())
                if isinstance(data, dict):
                    merged.update(data)
            except Exception:
                continue
        return merged

    def get_hrv(self, target_date: date) -> dict:
        try:
            data = _call_first(self.raw_client, ["get_hrv_data", "get_hrv"], target_date.isoformat())
        except Exception:
            return {}
        return data if isinstance(data, dict) else {}

    def get_body_battery(self, target_date: date) -> dict | list:
        try:
            return _call_first(self.raw_client, ["get_body_battery", "get_body_battery_events"], target_date.isoformat())
        except Exception:
            return {}

    def get_stress(self, target_date: date) -> dict:
        try:
            data = _call_first(self.raw_client, ["get_stress_data", "get_stress"], target_date.isoformat())
        except Exception:
            return {}
        return data if isinstance(data, dict) else {}

    def get_body(self, target_date: date) -> dict | list:
        for names in (["get_body_composition"], ["get_body_metrics"], ["get_weigh_ins"]):
            try:
                data = _call_first(self.raw_client, names, target_date.isoformat())
                if data:
                    return data
            except Exception:
                continue
        return {}

    def get_devices(self) -> list[dict]:
        for names in (["get_devices"], ["get_device_info"]):
            try:
                data = _call_first(self.raw_client, names)
                if isinstance(data, list):
                    return data
                if isinstance(data, dict):
                    return [data]
            except Exception:
                continue
        return []

    def get_vo2max(self, start_date: date, end_date: date) -> list[dict] | dict:
        for names in (["get_vo2max"], ["get_max_metrics"], ["get_user_summary"]):
            try:
                try:
                    data = _call_first(self.raw_client, names, start_date.isoformat(), end_date.isoformat())
                except TypeError:
                    data = _call_first(self.raw_client, names, end_date.isoformat())
                if data:
                    return data
            except Exception:
                continue
        return {}


def _dump_session(raw_client: Any) -> str | None:
    for attr in ("dump_session", "save_session", "session_data"):
        value = getattr(raw_client, attr, None)
        try:
            data = value() if callable(value) else value
        except Exception:
            continue
        if not data:
            continue
        if isinstance(data, str):
            return data
        try:
            return json.dumps(data, default=str)
        except TypeError:
            continue
    return None


def authenticate_garmin_client(
    *,
    email: str | None = None,
    password: str | None = None,
    integration: GarminIntegration | None = None,
) -> tuple[GarminClientAdapter, str | None]:
    saved_password: str | None = None
    if integration and integration.encrypted_password:
        try:
            saved_password = decrypt_session_json(integration.encrypted_password)
        except Exception:
            saved_password = None

    email = email or env("GARMIN_EMAIL") or (integration.garmin_account_email if integration else None)
    password = password or env("GARMIN_PASSWORD") or saved_password

    if _client_factory is not None:
        raw = _client_factory(email=email, password=password, integration=integration)
        return GarminClientAdapter(raw), _dump_session(raw)

    if not email or not password:
        if integration and integration.encrypted_session_json:
            # python-garminconnect session restore APIs vary across versions; keep the
            # encrypted session available for future compatible clients, but do not
            # pretend passwordless restore is supported when the installed package
            # does not expose a stable API.
            try:
                decrypt_session_json(integration.encrypted_session_json)
            except Exception:
                pass
        raise GarminAuthError("Garmin credentials are not configured. Enter them for this sync or set GARMIN_EMAIL/GARMIN_PASSWORD.")

    try:
        from garminconnect import Garmin
    except Exception as exc:
        raise GarminClientError("python-garminconnect is not installed. Install the garminconnect package to enable Garmin imports.") from exc

    raw_client = Garmin(email, password)
    try:
        raw_client.login()
    except Exception as exc:
        raise GarminAuthError("Garmin authentication failed.") from exc
    return GarminClientAdapter(raw_client), _dump_session(raw_client)


def get_authenticated_client(session: Session, *, email: str | None = None, password: str | None = None) -> tuple[GarminClientAdapter, GarminIntegration | None, str | None]:
    from .sync import get_or_create_integration

    integration = get_or_create_integration(session)
    adapter, session_json = authenticate_garmin_client(email=email, password=password, integration=integration)
    return adapter, integration, session_json
