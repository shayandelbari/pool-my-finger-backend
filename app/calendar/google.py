"""The Google Calendar HTTP client. Tests never construct this; they pass a fake port."""

from datetime import datetime

import httpx

from app.calendar.events import SwimEvent
from app.calendar.port import (
    BusySpan,
    CalendarUnavailable,
    EventChange,
    GoogleAccount,
    InvalidAuthCode,
    NeedsReconnect,
)
from app.core.config import Settings

_TOKEN_URL = "https://oauth2.googleapis.com/token"
_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
_TOKENINFO_URL = "https://www.googleapis.com/oauth2/v3/tokeninfo"
_CALENDARS = "https://www.googleapis.com/calendar/v3/calendars"
_FREEBUSY = "https://www.googleapis.com/calendar/v3/freeBusy"


class GoogleCalendar:
    """Talks to Google. Access tokens live only for the length of one call."""

    def __init__(self, settings: Settings, client: httpx.Client | None = None) -> None:
        self._client_id = settings.google_oauth_client_id
        self._secret = settings.google_oauth_client_secret.get_secret_value()
        self._client = client or httpx.Client(timeout=20.0)

    def exchange(self, code: str) -> GoogleAccount:
        token = self._form(
            _TOKEN_URL,
            {
                "code": code,
                "client_id": self._client_id,
                "client_secret": self._secret,
                "grant_type": "authorization_code",
            },
        )
        refresh = token.get("refresh_token")
        access = token.get("access_token")
        if not isinstance(refresh, str) or not isinstance(access, str):
            raise InvalidAuthCode
        info = self._get(_TOKENINFO_URL, params={"access_token": access})
        scopes = str(token.get("scope", "")).split()
        return GoogleAccount(
            email=str(info.get("email", "")),
            subject=str(info.get("sub", "")),
            refresh_token=refresh,
            scopes=scopes,
        )

    def create_calendar(self, refresh_token: str) -> str:
        created = self._json(
            "POST",
            _CALENDARS,
            refresh_token,
            json={"summary": "Pool My Finger"},
        )
        calendar_id = created.get("id")
        if not isinstance(calendar_id, str):
            raise CalendarUnavailable
        return calendar_id

    def revoke(self, refresh_token: str) -> None:
        self._form(_REVOKE_URL, {"token": refresh_token})

    def delete_calendar(self, refresh_token: str, calendar_id: str) -> None:
        self._json("DELETE", f"{_CALENDARS}/{calendar_id}", refresh_token)

    def upsert(self, refresh_token: str, calendar_id: str, event: SwimEvent) -> None:
        body = {
            "summary": event.title,
            "description": event.description,
            "location": event.location,
            "start": {"dateTime": event.starts_at.isoformat()},
            "end": {"dateTime": event.ends_at.isoformat()},
            "extendedProperties": {"private": {"pmf_swim_id": str(event.swim_id)}},
        }
        self._json(
            "PUT",
            f"{_CALENDARS}/{calendar_id}/events/{event.event_id}",
            refresh_token,
            json=body,
        )

    def delete_event(self, refresh_token: str, calendar_id: str, event_id: str) -> None:
        self._json("DELETE", f"{_CALENDARS}/{calendar_id}/events/{event_id}", refresh_token)

    def changes(
        self, refresh_token: str, calendar_id: str, sync_token: str | None
    ) -> tuple[list[EventChange], str]:
        params: dict[str, str] = {"showDeleted": "true"}
        if sync_token:
            params["syncToken"] = sync_token
        payload = self._json(
            "GET", f"{_CALENDARS}/{calendar_id}/events", refresh_token, params=params
        )
        found: list[EventChange] = []
        for item in payload.get("items", []):
            if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                continue
            start = _moment(item.get("start"))
            end = _moment(item.get("end"))
            found.append(
                EventChange(
                    event_id=item["id"],
                    deleted=item.get("status") == "cancelled",
                    starts_at=start,
                    ends_at=end,
                )
            )
        token = payload.get("nextSyncToken")
        return found, token if isinstance(token, str) else (sync_token or "")

    def busy(self, refresh_token: str, start: datetime, end: datetime) -> list[BusySpan]:
        payload = self._json(
            "POST",
            _FREEBUSY,
            refresh_token,
            json={
                "timeMin": start.isoformat(),
                "timeMax": end.isoformat(),
                "items": [{"id": "primary"}],
            },
        )
        calendars = payload.get("calendars", {})
        primary = calendars.get("primary", {}) if isinstance(calendars, dict) else {}
        spans = []
        for item in primary.get("busy", []) if isinstance(primary, dict) else []:
            if isinstance(item, dict):
                spans.append(BusySpan(start=_parse(item.get("start")), end=_parse(item.get("end"))))
        return spans

    def _json(self, method: str, url: str, refresh_token: str, **kwargs: object) -> dict:
        access = self._access(refresh_token)
        try:
            response = self._client.request(
                method, url, headers={"Authorization": f"Bearer {access}"}, **kwargs
            )
        except httpx.HTTPError as error:
            raise CalendarUnavailable from error
        if response.status_code == 401:
            raise NeedsReconnect
        if response.status_code >= 500 or response.status_code == 429:
            raise CalendarUnavailable
        if response.status_code >= 400:
            raise CalendarUnavailable
        if not response.content:
            return {}
        body = response.json()
        return body if isinstance(body, dict) else {}

    def _access(self, refresh_token: str) -> str:
        token = self._form(
            _TOKEN_URL,
            {
                "refresh_token": refresh_token,
                "client_id": self._client_id,
                "client_secret": self._secret,
                "grant_type": "refresh_token",
            },
        )
        access = token.get("access_token")
        if not isinstance(access, str):
            raise NeedsReconnect
        return access

    def _form(self, url: str, data: dict[str, str]) -> dict:
        try:
            response = self._client.post(url, data=data)
        except httpx.HTTPError as error:
            raise CalendarUnavailable from error
        if response.status_code == 400:
            raise InvalidAuthCode if "code" in data else NeedsReconnect
        if response.status_code >= 400:
            raise CalendarUnavailable
        body = response.json()
        return body if isinstance(body, dict) else {}

    def _get(self, url: str, *, params: dict[str, str]) -> dict:
        try:
            response = self._client.get(url, params=params)
        except httpx.HTTPError as error:
            raise CalendarUnavailable from error
        if response.status_code >= 400:
            raise InvalidAuthCode
        body = response.json()
        return body if isinstance(body, dict) else {}


def _moment(value: object) -> datetime | None:
    if not isinstance(value, dict):
        return None
    raw = value.get("dateTime")
    return _parse(raw) if isinstance(raw, str) else None


def _parse(value: object) -> datetime:
    if not isinstance(value, str):
        raise CalendarUnavailable
    return datetime.fromisoformat(value.replace("Z", "+00:00"))
