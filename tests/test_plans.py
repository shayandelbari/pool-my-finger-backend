"""Planned swims and weekly series."""

from datetime import UTC, date, datetime, time
from uuid import UUID, uuid5
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.auth import get_token_verifier
from app.core.db import get_session
from app.main import app
from app.models.pool.pool import Access, Pool
from app.models.pool.pool_type import PoolType
from app.models.pool.region import Region
from app.models.pool.swim_period import SwimPeriod
from app.models.pool.swim_slot import Audience, DayOfWeek, SlotSource, SwimSlot
from app.models.scraper.page_snapshot import PageSnapshot
from app.models.scraper.scrape_target import ScrapeTarget
from app.models.user.profile import Profile
from app.models.user.scheduled_swim import ScheduledSwim
from app.models.user.scheduled_swim_part import ScheduledSwimPart
from app.models.user.scheduled_swim_series import ScheduledSwimSeries
from app.models.user.swim_group import SwimGroup
from app.models.user.swim_session import SwimSession
from app.routers.plans import plan_now
from tests.jwt_helpers import USER_ID, FakeKeySource, make_token, make_verifier, new_private_key
from tests.models.test_user_models import add_auth_user

client = TestClient(app)
private_key = new_private_key()
# Monday 30 November 2026, 10:00 in Montréal.
NOW = datetime(2026, 11, 30, 15, 0, tzinfo=UTC)
ZONE = ZoneInfo("America/Toronto")
SWIM_ID = UUID("70000000-0000-0000-0000-000000000001")
OTHER_ID = UUID("70000000-0000-0000-0000-000000000002")
SERIES_ID = UUID("70000000-0000-0000-0000-000000000010")
BEN_ID = UUID("70000000-0000-0000-0000-0000000000b1")
LOG_ID = UUID("70000000-0000-0000-0000-000000000020")


@pytest.fixture
def signed_in(session: Session):
    source = FakeKeySource(private_key)
    app.dependency_overrides[get_token_verifier] = lambda: make_verifier(source)
    app.dependency_overrides[get_session] = _same(session)
    app.dependency_overrides[plan_now] = lambda: NOW
    add_auth_user(session, USER_ID)
    add_auth_user(session, BEN_ID)
    session.add(Profile(id=USER_ID, username="ada", display_name="Ada", timezone="America/Toronto"))
    session.add(Profile(id=BEN_ID, username="ben", display_name="Ben", timezone="America/Toronto"))
    session.commit()
    _slot(session)
    yield session
    app.dependency_overrides.clear()


def _same(session: Session):
    def override():
        yield session

    return override


def bearer(user_id: UUID = USER_ID) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(private_key, sub=str(user_id))}"}


def _at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=ZONE)


def _body(
    session: Session, day: date, start: int, end: int, *, minute: int = 0
) -> dict[str, object]:
    return {
        "slot_ids": [_slot_id(session)],
        "starts_at": _at(day, start, minute).isoformat(),
        "ends_at": _at(day, end, minute).isoformat(),
    }


def _slot_id(session: Session) -> int:
    slot = session.exec(select(SwimSlot)).one()
    assert slot.id is not None
    return slot.id


def test_put_plans_the_swim_and_the_same_body_changes_nothing(signed_in: Session):
    body = _body(signed_in, date(2026, 11, 30), 12, 13)
    created = client.put(f"/v1/me/planned-swims/{SWIM_ID}", headers=bearer(), json=body)
    again = client.put(f"/v1/me/planned-swims/{SWIM_ID}", headers=bearer(), json=body)
    listed = client.get("/v1/me/planned-swims", headers=bearer())

    assert created.status_code == 201
    swim = created.json()
    assert swim["pool_name"] == "Aviron"
    assert swim["series_id"] is None
    assert swim["calendar_state"] == "none"
    assert swim["swimming_with"] == []
    assert swim["schedule_status"]["state"] == "on"
    assert "slot_id" not in swim
    assert swim["parts"][0]["slot_id"] == _slot_id(signed_in)
    assert swim["parts"][0]["position"] == 1
    assert swim["parts"][0]["audience"] == "adults"
    assert swim["schedule_status"]["checked_at"].startswith("2026-11-30T08:00:00")
    assert again.status_code == 200
    assert again.json()["id"] == str(SWIM_ID)
    assert listed.json()["next_cursor"] is None
    assert listed.json()["items"][0]["id"] == str(SWIM_ID)


def test_a_different_body_conflicts_and_a_second_swim_is_already_planned(signed_in: Session):
    first = _body(signed_in, date(2026, 11, 30), 12, 13)
    client.put(f"/v1/me/planned-swims/{SWIM_ID}", headers=bearer(), json=first)
    conflict = client.put(
        f"/v1/me/planned-swims/{SWIM_ID}",
        headers=bearer(),
        json=_body(signed_in, date(2026, 11, 30), 12, 12),
    )
    duplicate = client.put(f"/v1/me/planned-swims/{OTHER_ID}", headers=bearer(), json=first)

    assert conflict.status_code == 409
    assert conflict.json()["code"] == "id_conflict"
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "already_planned"
    assert duplicate.json()["data"]["scheduled_swim_id"] == str(SWIM_ID)


def test_impossible_plans_are_refused(signed_in: Session):
    missing = client.put(
        f"/v1/me/planned-swims/{SWIM_ID}",
        headers=bearer(),
        json={
            "slot_ids": [999],
            "starts_at": _at(date(2026, 11, 30), 12).isoformat(),
            "ends_at": _at(date(2026, 11, 30), 13).isoformat(),
        },
    )
    wrong_day = client.put(
        f"/v1/me/planned-swims/{SWIM_ID}",
        headers=bearer(),
        json=_body(signed_in, date(2026, 12, 1), 12, 13),
    )
    started = client.put(
        f"/v1/me/planned-swims/{SWIM_ID}",
        headers=bearer(),
        json=_body(signed_in, date(2026, 11, 30), 9, 10, minute=30),
    )
    ended = client.put(
        f"/v1/me/planned-swims/{OTHER_ID}",
        headers=bearer(),
        json=_body(signed_in, date(2026, 11, 30), 8, 9),
    )
    outside = client.put(
        f"/v1/me/planned-swims/{SWIM_ID}",
        headers=bearer(),
        json=_body(signed_in, date(2026, 11, 30), 12, 14),
    )

    assert missing.json()["code"] == "slot_not_found"
    assert wrong_day.json()["code"] == "slot_not_on_date"
    assert started.json()["code"] == "starts_in_past"
    assert ended.json()["code"] == "slot_ended"
    assert outside.json()["code"] == "validation_error"


def test_a_cancelled_session_cannot_be_planned(signed_in: Session):
    slot = signed_in.exec(select(SwimSlot)).one()
    slot.is_cancelled = True
    signed_in.commit()

    refused = client.put(
        f"/v1/me/planned-swims/{SWIM_ID}",
        headers=bearer(),
        json=_body(signed_in, date(2026, 11, 30), 12, 13),
    )

    assert refused.status_code == 422
    assert refused.json()["code"] == "session_cancelled"


def test_a_series_stops_at_the_horizon_and_a_retry_returns_the_same_ids(signed_in: Session):
    body = {
        "slot_ids": [_slot_id(signed_in)],
        "first_date": "2026-11-30",
        "start_time": "12:00:00",
        "end_time": "13:00:00",
    }
    created = client.put(f"/v1/me/planned-series/{SERIES_ID}", headers=bearer(), json=body)
    again = client.put(f"/v1/me/planned-series/{SERIES_ID}", headers=bearer(), json=body)
    changed = client.put(
        f"/v1/me/planned-series/{SERIES_ID}",
        headers=bearer(),
        json=body | {"start_time": "12:15:00"},
    )

    assert created.status_code == 201
    swims = created.json()
    assert swims[0]["id"] == str(uuid5(SERIES_ID, "2026-11-30"))
    assert swims[-1]["id"] == str(uuid5(SERIES_ID, "2027-02-22"))
    assert len(swims) == 13
    assert again.status_code == 200
    assert [item["id"] for item in again.json()] == [item["id"] for item in swims]
    assert changed.status_code == 409
    assert changed.json()["code"] == "id_conflict"


def test_patch_stays_inside_the_session(signed_in: Session):
    client.put(
        f"/v1/me/planned-swims/{SWIM_ID}",
        headers=bearer(),
        json=_body(signed_in, date(2026, 11, 30), 12, 13),
    )
    moved = client.patch(
        f"/v1/me/planned-swims/{SWIM_ID}",
        headers=bearer(),
        json={
            "starts_at": _at(date(2026, 11, 30), 12, 15).isoformat(),
            "ends_at": _at(date(2026, 11, 30), 12, 45).isoformat(),
        },
    )
    outside = client.patch(
        f"/v1/me/planned-swims/{SWIM_ID}",
        headers=bearer(),
        json={"ends_at": _at(date(2026, 11, 30), 14).isoformat()},
    )

    assert moved.status_code == 200
    assert moved.json()["starts_at"].startswith("2026-11-30T17:15:00")
    assert outside.status_code == 422


def test_delete_unlinks_a_log_and_future_ends_the_series(signed_in: Session):
    created = client.put(
        f"/v1/me/planned-series/{SERIES_ID}",
        headers=bearer(),
        json={
            "slot_ids": [_slot_id(signed_in)],
            "first_date": "2026-11-30",
            "start_time": "12:00:00",
            "end_time": "13:00:00",
        },
    )
    second = created.json()[1]["id"]
    signed_in.add(
        SwimSession(
            id=LOG_ID,
            profile_id=USER_ID,
            started_at=NOW,
            scheduled_swim_id=UUID(second),
        )
    )
    signed_in.commit()

    future = client.delete(f"/v1/me/planned-swims/{second}?scope=future", headers=bearer())
    joined = client.delete(f"/v1/me/planned-swims/{second}?scope=join", headers=bearer())
    remaining = client.get("/v1/me/planned-swims", headers=bearer())
    log = signed_in.get(SwimSession, LOG_ID)
    series = signed_in.get(ScheduledSwimSeries, SERIES_ID)

    assert future.status_code == 204
    assert joined.status_code == 422
    assert [item["id"] for item in remaining.json()["items"]] == [created.json()[0]["id"]]
    assert log is not None and log.scheduled_swim_id is None
    assert series is not None and series.last_date == date(2026, 12, 6)


def test_someone_elses_swim_is_not_found_and_a_missing_delete_is_204(signed_in: Session):
    client.put(
        f"/v1/me/planned-swims/{SWIM_ID}",
        headers=bearer(),
        json=_body(signed_in, date(2026, 11, 30), 12, 13),
    )
    theirs = client.patch(
        f"/v1/me/planned-swims/{SWIM_ID}",
        headers=bearer(BEN_ID),
        json={"starts_at": _at(date(2026, 11, 30), 12, 10).isoformat()},
    )
    gone = client.delete(f"/v1/me/planned-swims/{OTHER_ID}", headers=bearer())

    assert theirs.status_code == 404
    assert theirs.json()["code"] == "not_found"
    assert gone.status_code == 204


def test_swimming_with_names_the_group_and_an_accepted_buddy(signed_in: Session):
    client.put(
        f"/v1/me/planned-swims/{SWIM_ID}",
        headers=bearer(),
        json=_body(signed_in, date(2026, 11, 30), 12, 13),
    )
    group_id = UUID("70000000-0000-0000-0000-000000000099")
    slot_id = _slot_id(signed_in)
    signed_in.add(SwimGroup(id=group_id, slot_id=slot_id, on_date=date(2026, 11, 30)))
    ada = signed_in.exec(
        select(ScheduledSwimPart).where(ScheduledSwimPart.scheduled_swim_id == SWIM_ID)
    ).one()
    ada.group_id = group_id
    signed_in.add(
        ScheduledSwim(
            id=OTHER_ID,
            profile_id=BEN_ID,
            on_date=date(2026, 11, 30),
            starts_at=_at(date(2026, 11, 30), 12),
            ends_at=_at(date(2026, 11, 30), 13),
        )
    )
    signed_in.add(
        ScheduledSwimPart(
            scheduled_swim_id=OTHER_ID,
            position=1,
            slot_id=slot_id,
            profile_id=BEN_ID,
            on_date=date(2026, 11, 30),
            group_id=group_id,
        )
    )
    signed_in.commit()

    stranger = client.get("/v1/me/planned-swims", headers=bearer()).json()["items"][0]
    client.post("/v1/me/buddies", headers=bearer(), json={"username": "ben"})
    incoming = client.get("/v1/me/buddies", headers=bearer(BEN_ID)).json()[0]["id"]
    client.post(f"/v1/me/buddies/{incoming}/accept", headers=bearer(BEN_ID))
    friend = client.get("/v1/me/planned-swims", headers=bearer()).json()["items"][0]

    assert stranger["swimming_with"] == [
        {"swim_buddy_id": None, "username": "ben", "display_name": "Ben"}
    ]
    assert friend["swimming_with"][0]["username"] == "ben"
    assert friend["swimming_with"][0]["swim_buddy_id"] == incoming


def _slot(session: Session) -> None:
    region = Region(code="RDPPAT", name="Le Plateau-Mont-Royal")
    pool_type = PoolType(code="PISI", name="Indoor pool")
    session.add(region)
    session.add(pool_type)
    session.flush()
    assert region.id is not None and pool_type.id is not None
    target = ScrapeTarget(source_id="pool-aviron", url="https://montreal.ca/en/places/pool-aviron")
    session.add(target)
    session.flush()
    assert target.id is not None
    snapshot = PageSnapshot(
        target_id=target.id,
        content_hash="a" * 64,
        data_hash="a" * 64,
        notes_hash="a" * 64,
        raw_html=b"<html></html>",
        parsed={},
        parser_version=1,
        content="A pool.",
        http_status=200,
    )
    session.add(snapshot)
    session.flush()
    assert snapshot.id is not None
    pool = Pool(
        source_id="pool-aviron",
        source_url=target.url,
        name="Aviron",
        region_id=region.id,
        pool_type_id=pool_type.id,
        street_address="1 rue Example",
        latitude=45.5,
        longitude=-73.5,
        access=Access.FREE,
        last_verified_at=datetime(2026, 11, 30, 8, 0, tzinfo=UTC),
        source_snapshot_id=snapshot.id,
    )
    session.add(pool)
    session.flush()
    assert pool.id is not None
    period = SwimPeriod(
        pool_id=pool.id,
        activity="free swim",
        label="Autumn",
        valid_from=date(2026, 11, 1),
        source_snapshot_id=snapshot.id,
    )
    session.add(period)
    session.flush()
    assert period.id is not None
    session.add(
        SwimSlot(
            period_id=period.id,
            weekday=DayOfWeek.MONDAY,
            start_time=time(8, 0),
            end_time=time(13, 0),
            audience=Audience.ADULTS,
            audience_label="Adults",
            source=SlotSource.PAGE,
        )
    )
    session.commit()


def _add_slot(session: Session, start: time, end: time, *, cancelled: bool = False) -> int:
    period = session.exec(select(SwimPeriod)).one()
    assert period.id is not None
    slot = SwimSlot(
        period_id=period.id,
        weekday=DayOfWeek.MONDAY,
        start_time=start,
        end_time=end,
        audience=Audience.EVERYONE,
        audience_label="All ages",
        source=SlotSource.PAGE,
        is_cancelled=cancelled,
    )
    session.add(slot)
    session.commit()
    assert slot.id is not None
    return slot.id


def test_back_to_back_sessions_are_one_swim(signed_in: Session):
    first = _slot_id(signed_in)
    second = _add_slot(signed_in, time(13, 0), time(14, 0))
    created = client.put(
        f"/v1/me/planned-swims/{SWIM_ID}",
        headers=bearer(),
        json={
            "slot_ids": [first, second],
            "starts_at": _at(date(2026, 11, 30), 12).isoformat(),
            "ends_at": _at(date(2026, 11, 30), 13, 30).isoformat(),
        },
    )
    later = _add_slot(signed_in, time(13, 20), time(14, 20))
    gap = client.put(
        f"/v1/me/planned-swims/{OTHER_ID}",
        headers=bearer(),
        json={
            "slot_ids": [first, later],
            "starts_at": _at(date(2026, 11, 30), 12).isoformat(),
            "ends_at": _at(date(2026, 11, 30), 13, 40).isoformat(),
        },
    )

    assert created.status_code == 201
    swim = created.json()
    assert swim["schedule_status"]["state"] == "on"
    assert [part["slot_id"] for part in swim["parts"]] == [first, second]
    assert [part["audience"] for part in swim["parts"]] == ["adults", "everyone"]
    assert gap.status_code == 422
    assert gap.json()["code"] == "parts_not_joined"


def test_a_series_keeps_the_sessions_that_run_and_says_the_swim_is_shorter(signed_in: Session):
    first = _slot_id(signed_in)
    second = _add_slot(signed_in, time(13, 0), time(14, 0), cancelled=True)
    created = client.put(
        f"/v1/me/planned-series/{SERIES_ID}",
        headers=bearer(),
        json={
            "slot_ids": [first, second],
            "first_date": "2026-11-30",
            "start_time": "12:00:00",
            "end_time": "13:30:00",
        },
    )
    notices = client.get("/v1/me/notifications", headers=bearer())

    assert created.status_code == 201
    swims = created.json()
    assert [part["slot_id"] for part in swims[0]["parts"]] == [first]
    assert swims[0]["schedule_status"]["state"] == "shortened"
    assert [part["slot_id"] for part in swims[1]["parts"]] == [first, second]
    assert notices.json()["items"][0]["kind"] == "swim_shortened"
    assert notices.json()["items"][0]["data"]["dropped"][0]["slot_id"] == second
