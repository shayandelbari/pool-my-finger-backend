"""The public catalog routes, against the in-memory database."""

from collections.abc import Iterator
from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.db import get_session
from app.main import app
from app.models.pool.opening_hours import OpeningHours
from app.models.pool.pool import Access, Pool
from app.models.pool.pool_type import PoolType
from app.models.pool.region import Region
from app.models.pool.swim_period import SwimPeriod
from app.models.pool.swim_slot import Audience, DayOfWeek, SlotSource, SwimSlot
from app.models.scraper.page_snapshot import PageSnapshot
from app.models.scraper.scrape_target import ScrapeTarget
from app.pools.service import catalog_now

client = TestClient(app)
# Monday 30 November 2026, 09:00 in Montréal. The slot below starts at 10:00.
NOW = datetime(2026, 11, 30, 9, 0, tzinfo=ZoneInfo("America/Toronto"))


@pytest.fixture
def catalog(session: Session) -> Iterator[dict[str, int]]:
    app.dependency_overrides[get_session] = _same_session(session)
    app.dependency_overrides[catalog_now] = lambda: NOW
    ids = _seed(session)
    yield ids
    app.dependency_overrides.clear()


def _same_session(session: Session):
    def override() -> Iterator[Session]:
        yield session

    return override


def _seed(session: Session) -> dict[str, int]:
    region = Region(code="RDPPAT", name="Le Plateau-Mont-Royal")
    pool_type = PoolType(code="PISI", name="Indoor pool")
    session.add(region)
    session.add(pool_type)
    session.flush()
    assert region.id is not None and pool_type.id is not None

    aviron = _pool(session, region.id, pool_type.id, "pool-aviron", "Aviron", "a")
    bassin = _pool(session, region.id, pool_type.id, "pool-bassin", "Bassin", "b")
    period = SwimPeriod(
        pool_id=aviron,
        activity="free swim",
        label="Autumn",
        valid_from=date(2026, 11, 1),
        valid_until=date(2026, 12, 31),
        source_snapshot_id=_snapshot_id(session, aviron),
    )
    session.add(period)
    session.flush()
    assert period.id is not None
    slot = SwimSlot(
        period_id=period.id,
        weekday=DayOfWeek.MONDAY,
        start_time=time(10, 0),
        end_time=time(11, 0),
        audience=Audience.ADULTS,
        audience_label="Adults",
        source=SlotSource.PAGE,
    )
    session.add(slot)
    session.add(
        OpeningHours(
            pool_id=aviron,
            weekday=DayOfWeek.MONDAY,
            opens=time(8, 0),
            closes=time(21, 0),
            source_snapshot_id=_snapshot_id(session, aviron),
        )
    )
    session.flush()
    assert slot.id is not None
    return {"aviron": aviron, "bassin": bassin, "slot": slot.id}


def _pool(
    session: Session, region_id: int, type_id: int, source_id: str, name: str, mark: str
) -> int:
    target = ScrapeTarget(source_id=source_id, url=f"https://montreal.ca/en/places/{source_id}")
    session.add(target)
    session.flush()
    assert target.id is not None
    snapshot = PageSnapshot(
        target_id=target.id,
        content_hash=mark * 64,
        data_hash=mark * 64,
        notes_hash=mark * 64,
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
        source_id=source_id,
        source_url=f"https://montreal.ca/en/places/{source_id}",
        name=name,
        region_id=region_id,
        pool_type_id=type_id,
        street_address="1 rue Example",
        postal_code=None,
        latitude=45.5,
        longitude=-73.5,
        phone=None,
        image_url="https://example.com/hidden.jpg",
        access=Access.FREE,
        fees_note=None,
        external_schedule_url=None,
        closure_notice=None,
        closure_source=None,
        last_verified_at=datetime(2026, 11, 30, 8, 0, tzinfo=UTC),
        source_snapshot_id=snapshot.id,
    )
    session.add(pool)
    session.flush()
    assert pool.id is not None
    return pool.id


def _snapshot_id(session: Session, pool_id: int) -> int:
    pool = session.get(Pool, pool_id)
    assert pool is not None
    return pool.source_snapshot_id


def test_pools_are_named_in_order_and_keep_nulls(catalog: dict[str, int]):
    response = client.get("/v1/pools?days=1")

    assert response.status_code == 200
    body = response.json()
    assert [pool["name"] for pool in body] == ["Aviron", "Bassin"]
    aviron = body[0]
    assert aviron["id"] == catalog["aviron"]
    assert aviron["postal_code"] is None
    assert aviron["phone"] is None
    assert aviron["fees_note"] is None
    assert aviron["external_schedule_url"] is None
    assert aviron["closure"] is None
    assert "image_url" not in aviron
    assert aviron["region"] == {
        "id": aviron["region"]["id"],
        "code": "RDPPAT",
        "name": "Le Plateau-Mont-Royal",
    }
    assert aviron["pool_type"] == {"code": "PISI", "name": "Indoor pool"}
    assert len(aviron["days"]) == 1
    day = aviron["days"][0]
    assert day["date"] == "2026-11-30"
    assert day["weekday"] == "monday"
    assert day["closed"] is False
    assert day["sessions"][0]["slot_id"] == catalog["slot"]
    assert day["sessions"][0]["audience"] == "adults"
    assert day["sessions"][0]["lanes"] == "unknown"
    assert day["sessions"][0]["state"] == "on"
    assert body[1]["days"][0]["sessions"] == []


def test_days_zero_sends_an_empty_day_list(catalog: dict[str, int]):
    response = client.get("/v1/pools")

    assert response.status_code == 200
    assert response.json()[0]["days"] == []


def test_days_outside_the_limit_is_a_validation_error(catalog: dict[str, int]):
    response = client.get("/v1/pools?days=8")

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["data"] is None
    assert body["fields"][0]["path"] == "days"


def test_an_unknown_pool_is_not_found(catalog: dict[str, int]):
    response = client.get("/v1/pools/999")

    assert response.status_code == 404
    assert response.json() == {
        "code": "not_found",
        "detail": "Pool not found.",
        "data": None,
        "fields": None,
    }


def test_a_list_etag_answers_304_when_nothing_changed(catalog: dict[str, int]):
    first = client.get("/v1/pools?days=1")
    tag = first.headers["etag"]

    again = client.get("/v1/pools?days=1", headers={"If-None-Match": tag})

    assert again.status_code == 304
    assert again.content == b""
    assert again.headers["etag"] == tag


def test_pool_detail_carries_the_week_and_no_later_timetable(catalog: dict[str, int]):
    response = client.get(f"/v1/pools/{catalog['aviron']}")

    assert response.status_code == 200
    body = response.json()
    assert len(body["days"]) == 7
    assert body["upcoming"] == []
    assert body["notes"] == []
    assert body["opening_hours"][0]["weekday"] == "monday"
    assert body["periods"][0]["label"] == "Autumn"
    assert "is_cancelled" not in body["periods"][0]["slots"][0]
    assert body["periods"][0]["slots"][0]["lanes"] == "unknown"
    tag = response.headers["etag"]
    cached = client.get(f"/v1/pools/{catalog['aviron']}", headers={"If-None-Match": tag})
    assert cached.status_code == 304


def test_slot_dates_are_the_mondays_still_ahead(catalog: dict[str, int]):
    response = client.get(
        f"/v1/pools/{catalog['aviron']}/slots/{catalog['slot']}/dates",
        params={"from": "2026-11-30", "to": "2026-12-14"},
    )

    assert response.status_code == 200
    assert response.json() == ["2026-11-30", "2026-12-07", "2026-12-14"]


def test_a_reversed_date_range_is_rejected(catalog: dict[str, int]):
    response = client.get(
        f"/v1/pools/{catalog['aviron']}/slots/{catalog['slot']}/dates",
        params={"from": "2026-12-14", "to": "2026-11-30"},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert response.json()["fields"][0]["path"] == "from"


def test_dates_outside_the_period_are_rejected(catalog: dict[str, int]):
    response = client.get(
        f"/v1/pools/{catalog['aviron']}/slots/{catalog['slot']}/dates",
        params={"from": "2026-10-01", "to": "2026-11-30"},
    )

    assert response.status_code == 422
    assert response.json()["fields"][0]["path"] == "from"


def test_a_missing_slot_is_not_found(catalog: dict[str, int]):
    response = client.get(
        f"/v1/pools/{catalog['aviron']}/slots/999/dates",
        params={"from": "2026-11-30", "to": "2026-12-14"},
    )

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_a_time_listed_under_lane_swimming_too_is_one_session_with_lanes(session: Session):
    # Père-Marquette lists Monday 19:30 under "For families" and "For lane swimming";
    # the page is imported by the scraper, then served.
    from tests.scraper.fakes import FakeSite, add_target
    from tests.scraper.test_importing import MARQUETTE, MARQUETTE_NOTHING_CANCELLED, sync

    site = FakeSite()
    site.serve(add_target(session, MARQUETTE), MARQUETTE_NOTHING_CANCELLED)
    sync(session, site)
    app.dependency_overrides[get_session] = _same_session(session)
    app.dependency_overrides[catalog_now] = lambda: NOW
    try:
        response = client.get("/v1/pools", params={"days": 7})
    finally:
        app.dependency_overrides.clear()

    (pool,) = response.json()
    monday = next(day for day in pool["days"] if day["date"] == "2026-11-30")
    at_1930 = [s for s in monday["sessions"] if s["start_time"] == "19:30:00"]
    assert [(s["audience"], s["lanes"]) for s in at_1930] == [("families", "yes")]
    for day in pool["days"]:  # no day lists one time twice
        times = [(s["start_time"], s["end_time"]) for s in day["sessions"]]
        assert len(times) == len(set(times)), day["date"]
