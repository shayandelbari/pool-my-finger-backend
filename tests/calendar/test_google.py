"""The real Google client, against fake Google answers (httpx.MockTransport). No network."""

import json
from datetime import UTC, datetime
from urllib.parse import parse_qs
from uuid import UUID

import httpx
import pytest

from app.calendar.events import swim_event
from app.calendar.google import GoogleCalendar
from app.calendar.port import CalendarUnavailable, NeedsReconnect
from app.core.config import Settings

CALENDAR = "https://www.googleapis.com/calendar/v3/calendars/cal-1"
SWIM = UUID("70000000-0000-0000-0000-000000000001")
START = datetime(2026, 12, 7, 17, 0, tzinfo=UTC)


def _client(handler) -> tuple[GoogleCalendar, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == "/token":
            form = parse_qs(request.content.decode())
            if form.get("grant_type") == ["refresh_token"]:
                if form.get("refresh_token") == ["revoked"]:
                    return httpx.Response(400, json={"error": "invalid_grant"})
                return httpx.Response(200, json={"access_token": "access-1"})
        return handler(request)

    settings = Settings(google_oauth_client_id="web-client", google_oauth_client_secret="s3cret")
    client = httpx.Client(transport=httpx.MockTransport(record))
    return GoogleCalendar(settings, client=client), seen


def _event():
    return swim_event(
        SWIM,
        pool_name="Piscine Test",
        state="on",
        message=None,
        location="123 rue Test",
        starts_at=START,
        ends_at=START.replace(hour=18),
    )


def _google_calls(seen: list[httpx.Request]) -> list[tuple[str, str]]:
    return [(r.method, r.url.path) for r in seen if r.url.host == "www.googleapis.com"]


def test_the_code_exchange_sends_an_empty_redirect_uri():
    forms: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/token":
            forms.append(parse_qs(request.content.decode(), keep_blank_values=True))
            return httpx.Response(
                200, json={"access_token": "a", "refresh_token": "r", "scope": "x y"}
            )
        return httpx.Response(200, json={"email": "ada@example.com", "sub": "sub-1"})

    settings = Settings(google_oauth_client_id="web-client", google_oauth_client_secret="s3cret")
    calendar = GoogleCalendar(settings, client=httpx.Client(transport=httpx.MockTransport(handler)))
    account = calendar.exchange("one-time")

    assert forms[0]["grant_type"] == ["authorization_code"]
    assert forms[0]["redirect_uri"] == [""]
    assert (account.email, account.subject, account.refresh_token) == (
        "ada@example.com",
        "sub-1",
        "r",
    )
    assert account.scopes == ["x", "y"]


def test_a_new_event_is_created_with_our_id():
    def google(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id": SWIM.hex})

    calendar, seen = _client(google)
    calendar.upsert("refresh", "cal-1", _event())
    post = [r for r in seen if r.method == "POST" and r.url.host == "www.googleapis.com"][0]
    body = json.loads(post.content)

    assert _google_calls(seen) == [("POST", "/calendar/v3/calendars/cal-1/events")]
    assert body["id"] == SWIM.hex
    assert body["status"] == "confirmed"
    assert body["location"] == "123 rue Test"


def test_an_event_google_already_has_is_replaced_and_restored():
    def google(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(409, json={"error": {"code": 409}})
        return httpx.Response(200, json={"id": SWIM.hex})

    calendar, seen = _client(google)
    calendar.upsert("refresh", "cal-1", _event())
    put = [r for r in seen if r.method == "PUT"][0]

    assert _google_calls(seen) == [
        ("POST", "/calendar/v3/calendars/cal-1/events"),
        ("PUT", f"/calendar/v3/calendars/cal-1/events/{SWIM.hex}"),
    ]
    assert json.loads(put.content)["status"] == "confirmed"


def test_deleting_an_event_that_is_already_gone_is_fine():
    calendar, _seen = _client(lambda request: httpx.Response(410))
    calendar.delete_event("refresh", "cal-1", SWIM.hex)
    calendar.delete_calendar("refresh", "cal-1")


def test_a_google_error_is_unavailable_and_a_refused_token_needs_reconnect():
    calendar, _seen = _client(lambda request: httpx.Response(500))
    with pytest.raises(CalendarUnavailable):
        calendar.upsert("refresh", "cal-1", _event())
    with pytest.raises(NeedsReconnect):
        calendar.upsert("revoked", "cal-1", _event())


def test_changes_reads_every_page_and_keeps_the_last_sync_token():
    def google(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("pageToken") == "page-2":
            return httpx.Response(
                200,
                json={
                    "items": [{"id": "b", "status": "cancelled"}],
                    "nextSyncToken": "sync-2",
                },
            )
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": "a",
                        "status": "confirmed",
                        "start": {"dateTime": "2026-12-07T17:00:00Z"},
                        "end": {"dateTime": "2026-12-07T18:00:00Z"},
                    }
                ],
                "nextPageToken": "page-2",
            },
        )

    calendar, _seen = _client(google)
    changes, token = calendar.changes("refresh", "cal-1", "sync-1")

    assert [(c.event_id, c.deleted) for c in changes] == [("a", False), ("b", True)]
    assert changes[0].starts_at == START
    assert token == "sync-2"


def test_an_expired_sync_token_lists_the_whole_calendar_again():
    asked: list[str | None] = []

    def google(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.params.get("syncToken"))
        if request.url.params.get("syncToken") == "old":
            return httpx.Response(410)
        return httpx.Response(200, json={"items": [], "nextSyncToken": "fresh"})

    calendar, _seen = _client(google)
    changes, token = calendar.changes("refresh", "cal-1", "old")

    assert asked == ["old", None]
    assert changes == []
    assert token == "fresh"


def test_calendar_exists():
    calendar, _seen = _client(lambda request: httpx.Response(404))
    assert calendar.calendar_exists("refresh", "cal-1") is False
    calendar, _seen = _client(lambda request: httpx.Response(200, json={"id": "cal-1"}))
    assert calendar.calendar_exists("refresh", "cal-1") is True
