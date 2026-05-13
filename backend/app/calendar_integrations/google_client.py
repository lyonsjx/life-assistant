from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote

import httpx

from .google_oauth import GOOGLE_TOKEN_URL, GoogleOAuthConfig, get_google_oauth_config


GOOGLE_CALENDAR_API_BASE = "https://www.googleapis.com/calendar/v3"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"


class GoogleCalendarClient:
    def __init__(self, access_token: str, config: GoogleOAuthConfig | None = None) -> None:
        self.access_token = access_token
        self.config = config or get_google_oauth_config()

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }

    def _request(self, method: str, url: str, **kwargs: Any) -> dict:
        response = httpx.request(method, url, headers=self._headers(), timeout=20, **kwargs)
        if response.status_code == 204:
            return {}
        if response.status_code >= 400:
            raise RuntimeError(response.text)
        return response.json()

    def refresh_access_token(self, refresh_token: str) -> dict:
        response = httpx.post(
            GOOGLE_TOKEN_URL,
            data={
                "client_id": self.config.client_id,
                "client_secret": self.config.client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
            timeout=20,
        )
        if response.status_code >= 400:
            raise RuntimeError(response.text)
        return response.json()

    def get_userinfo(self) -> dict:
        return self._request("GET", GOOGLE_USERINFO_URL)

    def list_calendars(self) -> list[dict]:
        calendars: list[dict] = []
        page_token: str | None = None
        while True:
            params = {"showHidden": "true"}
            if page_token:
                params["pageToken"] = page_token
            payload = self._request("GET", f"{GOOGLE_CALENDAR_API_BASE}/users/me/calendarList", params=params)
            calendars.extend(payload.get("items", []))
            page_token = payload.get("nextPageToken")
            if not page_token:
                return calendars

    def create_calendar(self, summary: str) -> dict:
        return self._request("POST", f"{GOOGLE_CALENDAR_API_BASE}/calendars", json={"summary": summary})

    def find_or_create_life_assistant_calendar(self, calendar_name: str | None = None) -> str:
        target_name = calendar_name or self.config.calendar_name
        for calendar in self.list_calendars():
            if calendar.get("summary") == target_name and calendar.get("id"):
                return str(calendar["id"])
        created = self.create_calendar(target_name)
        calendar_id = created.get("id")
        if not calendar_id:
            raise RuntimeError("Google did not return a calendar id")
        return str(calendar_id)

    def _calendar_url(self, calendar_id: str, suffix: str = "") -> str:
        encoded_calendar_id = quote(calendar_id, safe="")
        return f"{GOOGLE_CALENDAR_API_BASE}/calendars/{encoded_calendar_id}{suffix}"

    def create_event(self, calendar_id: str, event: dict) -> dict:
        return self._request("POST", self._calendar_url(calendar_id, "/events"), json=event)

    def update_event(self, calendar_id: str, event_id: str, event: dict) -> dict:
        return self._request("PUT", self._calendar_url(calendar_id, f"/events/{quote(event_id, safe='')}"), json=event)

    def get_event(self, calendar_id: str, event_id: str) -> dict:
        return self._request("GET", self._calendar_url(calendar_id, f"/events/{quote(event_id, safe='')}"))

    def delete_event(self, calendar_id: str, event_id: str) -> None:
        self._request("DELETE", self._calendar_url(calendar_id, f"/events/{quote(event_id, safe='')}"))

    def list_events(
        self,
        calendar_id: str,
        *,
        time_min: datetime | None = None,
        time_max: datetime | None = None,
        sync_token: str | None = None,
        page_token: str | None = None,
    ) -> dict:
        params: dict[str, str] = {
            "maxResults": "2500",
            "singleEvents": "true",
            "showDeleted": "true",
        }
        if page_token:
            params["pageToken"] = page_token
        if sync_token:
            params["syncToken"] = sync_token
        else:
            params["orderBy"] = "startTime"
            if time_min is not None:
                params["timeMin"] = time_min.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
            if time_max is not None:
                params["timeMax"] = time_max.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        return self._request("GET", self._calendar_url(calendar_id, "/events"), params=params)


def token_expiry_from_seconds(expires_in: int | None) -> datetime | None:
    if expires_in is None:
        return None
    return datetime.now(timezone.utc) + timedelta(seconds=max(0, expires_in - 60))
