"""Logged-swim routes, against the in-memory database."""

from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.auth import get_token_verifier
from app.core.db import get_session
from app.core.limits import REQUEST_BODY_MAX_BYTES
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
from app.models.user.swim_session import SwimSession
from app.routers.swims import swim_now
from tests.jwt_helpers import USER_ID, FakeKeySource, make_token, make_verifier, new_private_key
from tests.models.test_user_models import add_auth_user

client = TestClient(app)
private_key = new_private_key()
NOW = datetime(2026, 11, 30, 15, 0, tzinfo=UTC)
SWIM_ID = UUID("30000000-0000-0000-0000-000000000001")
OTHER_SWIM = UUID("30000000-0000-0000-0000-000000000002")
PLANNED_ID = UUID("30000000-0000-0000-0000-000000000010")
STEP = "40000000-0000-0000-0000-000000000001"


@pytest.fixture
def signed_in(session: Session) -> Iterator[Session]:
    source = FakeKeySource(private_key)
    app.dependency_overrides[get_token_verifier] = lambda: make_verifier(source)
    app.dependency_overrides[get_session] = _same_session(session)
    app.dependency_overrides[swim_now] = lambda: NOW
    add_auth_user(session, USER_ID)
    session.add(Profile(id=USER_ID, username="ada", timezone="America/Toronto"))
    session.commit()
    yield session
    app.dependency_overrides.clear()


def _same_session(session: Session):
    def override() -> Iterator[Session]:
        yield session

    return override


def bearer() -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(private_key)}"}


def swim_body(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "started_at": (NOW - timedelta(hours=1)).isoformat(),
        "pool_length_meters": 25,
        "notes": "easy",
        "workout": {
            "version": 1,
            "items": [
                {
                    "type": "exercise",
                    "id": STEP,
                    "stroke": "front_crawl",
                    "distance_meters": 400,
                    "duration_seconds": 480,
                    "rest_after_seconds": 30,
                }
            ],
        },
    }
    body.update(overrides)
    return body


def test_put_saves_a_swim_and_computes_totals(signed_in: Session):
    created = client.put(f"/v1/me/swims/{SWIM_ID}", headers=bearer(), json=swim_body())
    listed = client.get("/v1/me/swims", headers=bearer())

    assert created.status_code == 201
    assert created.json()["total_meters"] == 400
    # The 30 s rest after the only exercise has nothing after it, so it does not count.
    assert created.json()["total_seconds"] == 480
    assert created.json()["is_health_kit"] is False
    assert created.json()["pool_name"] is None
    assert listed.status_code == 200
    assert listed.json()["next_cursor"] is None
    assert listed.json()["items"][0]["id"] == str(SWIM_ID)


def test_a_second_put_replaces_the_swim(signed_in: Session):
    client.put(f"/v1/me/swims/{SWIM_ID}", headers=bearer(), json=swim_body())

    replaced = client.put(
        f"/v1/me/swims/{SWIM_ID}",
        headers=bearer(),
        json=swim_body(notes="faster", workout={"version": 1, "items": []}),
    )

    assert replaced.status_code == 200
    assert replaced.json()["notes"] == "faster"
    assert replaced.json()["total_meters"] == 0


def test_read_only_fields_sent_back_are_ignored(signed_in: Session):
    response = client.put(
        f"/v1/me/swims/{SWIM_ID}",
        headers=bearer(),
        json=swim_body(is_health_kit=True, total_meters=1, pool_name="Nope"),
    )

    assert response.status_code == 201
    assert response.json()["is_health_kit"] is False
    assert response.json()["total_meters"] == 400


def test_a_health_swim_is_locked(signed_in: Session):
    signed_in.add(
        SwimSession(
            id=SWIM_ID,
            profile_id=USER_ID,
            started_at=NOW - timedelta(hours=2),
            is_health_kit=True,
        )
    )
    signed_in.commit()

    response = client.put(f"/v1/me/swims/{SWIM_ID}", headers=bearer(), json=swim_body())

    assert response.status_code == 409
    assert response.json()["code"] == "health_swim_locked"


def test_a_health_swim_can_be_completed_but_keeps_its_values(signed_in: Session):
    started = NOW - timedelta(hours=2)
    signed_in.add(
        SwimSession(
            id=SWIM_ID,
            profile_id=USER_ID,
            started_at=started,
            is_health_kit=True,
            total_meters=1500,
            total_seconds=2400,
        )
    )
    signed_in.commit()

    response = client.put(
        f"/v1/me/swims/{SWIM_ID}",
        headers=bearer(),
        json=swim_body(started_at=started.isoformat(), notes="felt strong"),
    )

    assert response.status_code == 200
    assert response.json()["notes"] == "felt strong"
    assert response.json()["workout"]["items"][0]["stroke"] == "front_crawl"
    # Distance and time came from Apple Health and stay, whatever the workout adds up to.
    assert response.json()["total_meters"] == 1500
    assert response.json()["total_seconds"] == 2400
    assert response.json()["is_health_kit"] is True


def test_a_body_over_the_size_limit_is_413():
    response = client.post(
        "/v1/me/swims/totals",
        content=b"x" * (REQUEST_BODY_MAX_BYTES + 1),
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json()["code"] == "payload_too_large"


def test_another_users_swim_id_is_404(signed_in: Session):
    client.put(f"/v1/me/swims/{SWIM_ID}", headers=bearer(), json=swim_body())
    other = UUID("2b7c1f0e-6a4d-4c1e-9a53-5f0d7c2e8b42")
    add_auth_user(signed_in, other)
    signed_in.add(Profile(id=other, username="ben", timezone="America/Toronto"))
    signed_in.commit()

    response = client.put(
        f"/v1/me/swims/{SWIM_ID}",
        headers={"Authorization": f"Bearer {make_token(private_key, sub=str(other))}"},
        json=swim_body(),
    )

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_a_start_in_the_future_is_422(signed_in: Session):
    response = client.put(
        f"/v1/me/swims/{SWIM_ID}",
        headers=bearer(),
        json=swim_body(started_at=(NOW + timedelta(minutes=1)).isoformat()),
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_a_workout_step_inside_a_set_cannot_carry_its_own_rest(signed_in: Session):
    workout = {
        "version": 1,
        "items": [
            {
                "type": "set",
                "id": "50000000-0000-0000-0000-000000000001",
                "rounds": 2,
                "items": [
                    {
                        "type": "exercise",
                        "id": STEP,
                        "stroke": "kick",
                        "distance_meters": 50,
                        "rest_after_seconds": 10,
                    }
                ],
            }
        ],
    }

    response = client.put(
        f"/v1/me/swims/{SWIM_ID}", headers=bearer(), json=swim_body(workout=workout)
    )

    assert response.status_code == 422


def test_totals_preview_saves_nothing(signed_in: Session):
    response = client.post("/v1/me/swims/totals", headers=bearer(), json=swim_body()["workout"])
    listed = client.get("/v1/me/swims", headers=bearer())

    assert response.status_code == 200
    assert response.json() == {"total_meters": 400, "total_seconds": 480}
    assert listed.json()["items"] == []


def test_delete_is_204_twice(signed_in: Session):
    client.put(f"/v1/me/swims/{SWIM_ID}", headers=bearer(), json=swim_body())

    first = client.delete(f"/v1/me/swims/{SWIM_ID}", headers=bearer())
    second = client.delete(f"/v1/me/swims/{OTHER_SWIM}", headers=bearer())

    assert first.status_code == 204
    assert second.status_code == 204


def test_a_planned_swim_can_be_logged_once(signed_in: Session):
    slot_id = _slot(signed_in)
    start = NOW - timedelta(hours=2)
    signed_in.add(
        ScheduledSwim(
            id=PLANNED_ID,
            profile_id=USER_ID,
            slot_id=slot_id,
            on_date=date(2026, 11, 30),
            starts_at=start,
            ends_at=start + timedelta(hours=1),
        )
    )
    signed_in.commit()

    first = client.put(
        f"/v1/me/swims/{SWIM_ID}",
        headers=bearer(),
        json=swim_body(scheduled_swim_id=str(PLANNED_ID)),
    )
    second = client.put(
        f"/v1/me/swims/{OTHER_SWIM}",
        headers=bearer(),
        json=swim_body(scheduled_swim_id=str(PLANNED_ID)),
    )

    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()["code"] == "planned_swim_already_logged"


def _slot(session: Session) -> int:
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
    session.flush()
    assert slot.id is not None
    return slot.id
