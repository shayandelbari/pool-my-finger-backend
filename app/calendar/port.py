"""What a calendar connection can do. Only an implementation of this talks to Google."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from app.calendar.events import SwimEvent


class InvalidAuthCode(Exception):
    """Google refused the one-time code."""


class NeedsReconnect(Exception):
    """Google refused the refresh token."""


class CalendarUnavailable(Exception):
    """Google did not answer."""


@dataclass(frozen=True)
class GoogleAccount:
    email: str
    subject: str
    refresh_token: str
    scopes: list[str]


@dataclass(frozen=True)
class EventChange:
    event_id: str
    deleted: bool
    starts_at: datetime | None = None
    ends_at: datetime | None = None


@dataclass(frozen=True)
class BusySpan:
    start: datetime
    end: datetime


class CalendarPort(Protocol):
    def exchange(self, code: str) -> GoogleAccount:
        """Turn a one-time code into a refresh token. Access tokens are not returned."""

    def create_calendar(self, refresh_token: str) -> str:
        """Make the Pool My Finger calendar and return its id."""

    def calendar_exists(self, refresh_token: str, calendar_id: str) -> bool:
        """Whether the Pool My Finger calendar is still there (the user may delete it)."""

    def revoke(self, refresh_token: str) -> None:
        """Tell Google the refresh token is no longer used."""

    def delete_calendar(self, refresh_token: str, calendar_id: str) -> None:
        """Delete the Pool My Finger calendar."""

    def upsert(self, refresh_token: str, calendar_id: str, event: SwimEvent) -> None:
        """Create or replace one swim's event."""

    def delete_event(self, refresh_token: str, calendar_id: str, event_id: str) -> None:
        """Remove one swim's event."""

    def changes(
        self, refresh_token: str, calendar_id: str, sync_token: str | None
    ) -> tuple[list[EventChange], str]:
        """What changed since sync_token, and the token to use next time."""

    def busy(self, refresh_token: str, start: datetime, end: datetime) -> list[BusySpan]:
        """Busy stretches on the user's primary calendar."""
