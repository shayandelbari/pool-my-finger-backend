"""Google Calendar behind a fake port. Nothing here calls Google."""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.calendar.crypto import decrypt_token
from app.calendar.events import event_id_for
from app.calendar.port import (
    BusySpan,
    CalendarUnavailable,
    EventChange,
    GoogleAccount,
    InvalidAuthCode,
)
from app.core.auth import get_token_verifier
from app.core.db import get_session
from app.main import app
from app.models.user.calendar_connection import CalendarConnection
from app.models.user.calendar_outbox import CalendarOutbox
from app.models.user.notification import Notification
from app.models.user.profile import Profile
from app.routers.calendar import calendar_key, calendar_now, get_calendar_port
from app.routers.plans import plan_now
from tests.jwt_helpers import USER_ID, FakeKeySource, make_token, make_verifier, new_private_key
from tests.models.test_user_models import add_auth_user
from tests.test_plans import NOW, SWIM_ID, _body, _slot

client = TestClient(app)
private_key = new_private_key()
KEY = Fernet.generate_key().decode()
SCOPES = [
    "https://www.googleapis.com/auth/calendar.app.created",
    "https://www.googleapis.com/auth/calendar.freebusy",
]


class FakeCalendar:
    def __init__(self) -> None:
        self.account = GoogleAccount(
            email="ada@example.com",
            subject="google-sub",
            refresh_token="refresh-secret",
            scopes=SCOPES,
        )
        self.calls: list[tuple] = []
        self.fail: str | None = None
        self.changes_result: tuple[list[EventChange], str] = ([], "sync-1")
        self.busy_result: list[BusySpan] = []

    def exchange(self, code: str) -> GoogleAccount:
        self.calls.append(("exchange", code))
        if code == "bad":
            raise InvalidAuthCode
        if self.fail == "down":
            raise CalendarUnavailable
        return self.account

    def create_calendar(self, refresh_token: str) -> str:
        self.calls.append(("create", refresh_token))
        return "cal-1"

    def revoke(self, refresh_token: str) -> None:
        self.calls.append(("revoke", refresh_token))

    def delete_calendar(self, refresh_token: str, calendar_id: str) -> None:
        self.calls.append(("delete-calendar", calendar_id))

    def upsert(self, refresh_token: str, calendar_id: str, event) -> None:
        self.calls.append(("upsert", event.event_id))
        if self.fail == "upsert":
            raise CalendarUnavailable

    def delete_event(self, refresh_token: str, calendar_id: str, event_id: str) -> None:
        self.calls.append(("delete-event", event_id))

    def changes(self, refresh_token: str, calendar_id: str, sync_token: str | None):
        self.calls.append(("changes", sync_token))
        return self.changes_result

    def busy(self, refresh_token: str, start: datetime, end: datetime) -> list[BusySpan]:
        self.calls.append(("busy",))
        if self.fail == "down":
            raise CalendarUnavailable
        return self.busy_result


@pytest.fixture
def signed_in(session: Session):
    source = FakeKeySource(private_key)
    fake = FakeCalendar()
    clock = {"now": NOW}
    app.dependency_overrides[get_token_verifier] = lambda: make_verifier(source)
    app.dependency_overrides[get_session] = _same(session)
    app.dependency_overrides[get_calendar_port] = lambda: fake
    app.dependency_overrides[calendar_key] = lambda: KEY
    app.dependency_overrides[calendar_now] = lambda: clock["now"]
    app.dependency_overrides[plan_now] = lambda: clock["now"]
    add_auth_user(session, USER_ID)
    session.add(Profile(id=USER_ID, username="ada", timezone="America/Toronto"))
    session.commit()
    _slot(session)
    yield session, fake, clock
    app.dependency_overrides.clear()


def _same(session: Session):
    def override():
        yield session

    return override


def bearer() -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(private_key)}"}


def _connect() -> None:
    created = client.post("/v1/me/calendar/connection", headers=bearer(), json={"code": "one-time"})
    assert created.status_code == 201


def test_connecting_stores_the_refresh_token_encrypted(signed_in):
    session, fake, _clock = signed_in
    created = client.post("/v1/me/calendar/connection", headers=bearer(), json={"code": "one-time"})
    again = client.get("/v1/me/calendar/connection", headers=bearer())
    row = session.get(CalendarConnection, USER_ID)

    assert created.status_code == 201
    assert created.json()["google_account_email"] == "ada@example.com"
    assert "refresh" not in created.text
    assert again.status_code == 200
    assert row is not None
    assert row.refresh_token_encrypted != "refresh-secret"
    assert decrypt_token(row.refresh_token_encrypted, KEY) == "refresh-secret"
    assert ("create", "refresh-secret") in fake.calls


def test_a_planned_swim_is_written_and_a_failure_is_queued(signed_in):
    session, fake, _clock = signed_in
    client.put(
        f"/v1/me/planned-swims/{SWIM_ID}",
        headers=bearer(),
        json=_body(session, date(2026, 11, 30), 12, 13),
    )
    _connect()
    synced = client.get("/v1/me/planned-swims", headers=bearer()).json()["items"][0]
    assert synced["calendar_state"] == "synced"
    assert ("upsert", event_id_for(SWIM_ID)) in fake.calls

    fake.fail = "upsert"
    other = UUID("70000000-0000-0000-0000-000000000002")
    queued = client.put(
        f"/v1/me/planned-swims/{other}",
        headers=bearer(),
        json=_body(session, date(2026, 12, 7), 12, 13),
    )
    outbox = session.exec(select(CalendarOutbox).where(CalendarOutbox.swim_id == other)).first()

    assert queued.status_code == 201
    assert queued.json()["calendar_state"] == "pending"
    assert outbox is not None and outbox.action.value == "upsert"


def test_sync_records_a_deleted_event_and_a_quick_retry_does_not_ask(signed_in):
    session, fake, clock = signed_in
    client.put(
        f"/v1/me/planned-swims/{SWIM_ID}",
        headers=bearer(),
        json=_body(session, date(2026, 11, 30), 12, 13),
    )
    _connect()
    fake.changes_result = (
        [EventChange(event_id=event_id_for(SWIM_ID), deleted=True)],
        "sync-2",
    )
    first = client.post("/v1/me/calendar/sync", headers=bearer())
    changes_after_first = [call for call in fake.calls if call[0] == "changes"]
    clock["now"] = NOW + timedelta(seconds=1)
    client.post("/v1/me/calendar/sync", headers=bearer())
    notice = session.exec(select(Notification)).one()
    swim = client.get("/v1/me/planned-swims", headers=bearer()).json()["items"][0]

    assert first.status_code == 204
    assert len(changes_after_first) == 1
    assert [call for call in fake.calls if call[0] == "changes"] == changes_after_first
    assert notice.kind == "calendar_event_deleted"
    assert notice.resolved_at is None
    assert swim["calendar_state"] == "removed_by_user"

    restored = client.post(f"/v1/me/planned-swims/{SWIM_ID}/calendar/restore", headers=bearer())
    session.refresh(notice)
    assert restored.status_code == 200
    assert restored.json()["calendar_state"] == "synced"
    assert notice.resolved_at is not None


def test_busy_times_and_a_silent_google(signed_in):
    _session, fake, _clock = signed_in
    _connect()
    start = datetime(2026, 11, 30, 15, 0, tzinfo=UTC)
    fake.busy_result = [BusySpan(start=start, end=start + timedelta(hours=1))]
    shown = client.get(
        "/v1/me/calendar/busy",
        headers=bearer(),
        params={"from": start.isoformat(), "to": (start + timedelta(hours=2)).isoformat()},
    )
    fake.fail = "down"
    down = client.get(
        "/v1/me/calendar/busy",
        headers=bearer(),
        params={"from": start.isoformat(), "to": (start + timedelta(hours=2)).isoformat()},
    )

    assert shown.status_code == 200
    assert shown.json()[0]["start"].startswith("2026-11-30T15:00:00")
    assert down.status_code == 503
    assert down.json()["code"] == "calendar_unavailable"


def test_deleting_the_account_revokes_the_connection(signed_in):
    _session, fake, _clock = signed_in
    _connect()
    deleted = client.delete("/v1/me", headers=bearer())

    assert deleted.status_code == 204
    assert ("revoke", "refresh-secret") in fake.calls
    assert client.get("/v1/me/calendar/connection", headers=bearer()).status_code == 404
