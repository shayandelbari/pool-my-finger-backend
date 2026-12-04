"""Google Calendar behind a fake port. Nothing here calls Google."""

from datetime import UTC, date, datetime, time, timedelta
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
from app.calendar.service import refresh_pools, retry_outbox, sync_all
from app.core.auth import get_token_verifier
from app.core.db import get_session
from app.core.tokens import AuthUser
from app.main import app
from app.models.pool.pool import Pool
from app.models.user.calendar_connection import CalendarConnection
from app.models.user.calendar_outbox import CalendarOutbox
from app.models.user.notification import Notification
from app.models.user.profile import Profile
from app.models.user.scheduled_swim import ScheduledSwim
from app.routers.calendar import calendar_key, calendar_now, get_calendar_port
from app.routers.plans import plan_now
from tests.jwt_helpers import USER_ID, FakeKeySource, make_token, make_verifier, new_private_key
from tests.models.test_user_models import add_auth_user
from tests.test_plans import NOW, SWIM_ID, _add_slot, _at, _body, _slot, _slot_id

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
        self.calendars = 0
        self.still_exists = True
        self.events: list = []

    def exchange(self, code: str) -> GoogleAccount:
        self.calls.append(("exchange", code))
        if code == "bad":
            raise InvalidAuthCode
        if self.fail == "down":
            raise CalendarUnavailable
        return self.account

    def create_calendar(self, refresh_token: str) -> str:
        self.calls.append(("create", refresh_token))
        self.calendars += 1
        return f"cal-{self.calendars}"

    def calendar_exists(self, refresh_token: str, calendar_id: str) -> bool:
        self.calls.append(("exists", calendar_id))
        return self.still_exists

    def revoke(self, refresh_token: str) -> None:
        self.calls.append(("revoke", refresh_token))

    def delete_calendar(self, refresh_token: str, calendar_id: str) -> None:
        self.calls.append(("delete-calendar", calendar_id))

    def upsert(self, refresh_token: str, calendar_id: str, event) -> None:
        self.calls.append(("upsert", event.event_id))
        if self.fail == "upsert":
            raise CalendarUnavailable
        self.events.append(event)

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


def _plan(session: Session, swim_id: UUID = SWIM_ID, day: date = date(2026, 11, 30)) -> None:
    planned = client.put(
        f"/v1/me/planned-swims/{swim_id}", headers=bearer(), json=_body(session, day, 12, 13)
    )
    assert planned.status_code == 201


def test_the_event_carries_the_pool_address(signed_in):
    session, fake, _clock = signed_in
    _connect()
    _plan(session)

    assert fake.events[-1].location == "1 rue Example"
    assert fake.events[-1].title == "Swim · Aviron"


def test_reconnecting_the_same_account_keeps_its_calendar(signed_in):
    session, fake, _clock = signed_in
    _connect()
    _plan(session)
    row = session.get(CalendarConnection, USER_ID)
    assert row is not None
    row.status = "needs_reconnect"
    session.add(
        Notification(
            id=UUID("80000000-0000-0000-0000-000000000001"),
            profile_id=USER_ID,
            kind="calendar_needs_reconnect",
            message="Reconnect Google Calendar.",
            created_at=NOW,
        )
    )
    session.commit()

    _connect()
    session.refresh(row)
    notice = session.exec(select(Notification)).one()

    assert row.calendar_id == "cal-1"
    assert row.status == "active"
    assert fake.calendars == 1
    assert ("exists", "cal-1") in fake.calls
    assert notice.resolved_at is not None


def test_a_deleted_calendar_or_another_account_gets_a_new_calendar(signed_in):
    session, fake, _clock = signed_in
    _connect()
    _plan(session)
    fake.still_exists = False
    _connect()
    row = session.get(CalendarConnection, USER_ID)
    assert row is not None and row.calendar_id == "cal-2"

    fake.account = GoogleAccount(
        email="ben@example.com", subject="other-sub", refresh_token="other-secret", scopes=SCOPES
    )
    _connect()
    session.refresh(row)
    swim = session.get(ScheduledSwim, SWIM_ID)

    assert row.calendar_id == "cal-3"
    assert row.google_account_email == "ben@example.com"
    assert ("revoke", "refresh-secret") in fake.calls  # the first account's grant
    assert swim is not None and swim.calendar_state == "synced"  # written to the new one


def test_disconnecting_resets_the_swims_and_drops_waiting_writes(signed_in):
    session, fake, _clock = signed_in
    _connect()
    fake.fail = "upsert"
    _plan(session)
    assert session.exec(select(CalendarOutbox)).all()

    deleted = client.delete("/v1/me/calendar/connection", headers=bearer())
    swim = client.get("/v1/me/planned-swims", headers=bearer()).json()["items"][0]

    assert deleted.status_code == 204
    assert swim["calendar_state"] == "none"
    assert session.exec(select(CalendarOutbox)).all() == []


def test_retrying_the_outbox_writes_waits_longer_and_drops_what_is_gone(signed_in):
    session, fake, _clock = signed_in
    _connect()
    fake.fail = "upsert"
    _plan(session)
    user = AuthUser(id=USER_ID)

    failed = retry_outbox(session, port=fake, key=KEY, now=NOW)
    job = session.exec(select(CalendarOutbox)).one()
    assert failed.failed == 1
    assert job.attempts == 1
    assert job.next_attempt_at == NOW + timedelta(minutes=2)

    not_due = retry_outbox(session, port=fake, key=KEY, now=NOW + timedelta(minutes=1))
    assert not_due.summary() == {"written": 0, "failed": 0, "waiting": 0, "dropped": 0}

    fake.fail = None
    written = retry_outbox(session, port=fake, key=KEY, now=NOW + timedelta(minutes=3))
    swim = session.get(ScheduledSwim, SWIM_ID)
    assert written.written == 1
    assert swim is not None and swim.calendar_state == "synced"
    assert session.exec(select(CalendarOutbox)).all() == []

    fake.fail = "upsert"
    client.delete(f"/v1/me/planned-swims/{SWIM_ID}", headers=bearer())
    session.add(
        CalendarOutbox(
            id=UUID("80000000-0000-0000-0000-000000000002"),
            profile_id=user.id,
            swim_id=SWIM_ID,
            event_id=event_id_for(SWIM_ID),
            action="upsert",
            next_attempt_at=NOW,
        )
    )
    session.flush()
    dropped = retry_outbox(session, port=fake, key=KEY, now=NOW + timedelta(minutes=4))
    assert dropped.dropped == 1


def test_an_import_rewrites_the_events_at_the_pools_it_changed(signed_in):
    session, fake, _clock = signed_in
    _connect()
    _plan(session)
    pool = session.exec(select(Pool)).one()
    assert pool.id is not None
    before = len(fake.events)

    report = refresh_pools(session, {pool.id}, port=fake, key=KEY, now=NOW)
    elsewhere = refresh_pools(session, {pool.id + 1}, port=fake, key=KEY, now=NOW)

    assert report.written == 1
    assert len(fake.events) == before + 1
    assert elsewhere.written == 0


def test_a_swim_across_back_to_back_sessions_is_rewritten_once(signed_in):
    session, fake, _clock = signed_in
    _connect()
    first = _slot_id(session)
    second = _add_slot(session, time(13, 0), time(14, 0))
    planned = client.put(
        f"/v1/me/planned-swims/{SWIM_ID}",
        headers=bearer(),
        json={
            "slot_ids": [first, second],
            "starts_at": _at(date(2026, 11, 30), 12).isoformat(),
            "ends_at": _at(date(2026, 11, 30), 13, 30).isoformat(),
        },
    )
    pool = session.exec(select(Pool)).one()
    assert planned.status_code == 201 and pool.id is not None
    before = len(fake.events)

    report = refresh_pools(session, {pool.id}, port=fake, key=KEY, now=NOW)

    assert report.written == 1
    assert len(fake.events) == before + 1
    assert fake.events[-1].location == "1 rue Example"


def test_syncing_every_connection(signed_in):
    session, fake, _clock = signed_in
    _connect()
    _plan(session)
    fake.changes_result = ([EventChange(event_id=event_id_for(SWIM_ID), deleted=True)], "s-2")

    report = sync_all(session, port=fake, key=KEY, now=NOW + timedelta(minutes=5))
    swim = session.get(ScheduledSwim, SWIM_ID)

    assert report.written == 1
    assert swim is not None and swim.calendar_state == "removed_by_user"
