"""Apple Health import, against the in-memory database."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.auth import get_token_verifier
from app.core.db import get_session
from app.main import app
from app.models.user.profile import Profile
from app.models.user.swim_session import SwimSession
from app.routers.healthkit import health_now
from app.routers.swims import swim_now
from tests.jwt_helpers import USER_ID, FakeKeySource, make_token, make_verifier, new_private_key
from tests.models.test_user_models import add_auth_user

client = TestClient(app)
private_key = new_private_key()
NOW = datetime(2026, 12, 3, 15, 0, tzinfo=UTC)
STARTED = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
WORKOUT = UUID("50000000-0000-0000-0000-000000000001")
SWIM_ID = UUID("50000000-0000-0000-0000-000000000010")
OTHER_SWIM = UUID("50000000-0000-0000-0000-000000000011")
NO_PROFILE = UUID("50000000-0000-0000-0000-0000000000b1")
BEN_ID = UUID("50000000-0000-0000-0000-0000000000b2")
STEP = "50000000-0000-0000-0000-000000000020"


@pytest.fixture
def signed_in(session: Session) -> Iterator[Session]:
    source = FakeKeySource(private_key)
    app.dependency_overrides[get_token_verifier] = lambda: make_verifier(source)
    app.dependency_overrides[get_session] = _same_session(session)
    app.dependency_overrides[health_now] = lambda: NOW
    app.dependency_overrides[swim_now] = lambda: NOW
    add_auth_user(session, USER_ID)
    add_auth_user(session, NO_PROFILE)
    session.add(Profile(id=USER_ID, username="ada", timezone="America/Toronto"))
    session.commit()
    yield session
    app.dependency_overrides.clear()


def _same_session(session: Session):
    def override() -> Iterator[Session]:
        yield session

    return override


def bearer(user_id: UUID = USER_ID) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(private_key, sub=str(user_id))}"}


def workout_body(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "swim_id": str(SWIM_ID),
        "started_at": STARTED.isoformat(),
        "ended_at": (STARTED + timedelta(minutes=30)).isoformat(),
        "distance_meters": 1500,
    }
    body.update(overrides)
    return body


def test_an_import_creates_a_pre_filled_apple_health_swim(signed_in: Session):
    imported = client.put(
        f"/v1/me/health-workouts/{WORKOUT}", headers=bearer(), json=workout_body()
    )
    swims = client.get("/v1/me/swims", headers=bearer())

    assert imported.status_code == 201
    assert imported.json()["healthkit_uuid"] == str(WORKOUT)
    assert imported.json()["swim_id"] == str(SWIM_ID)
    assert imported.json()["ended_at"].startswith("2026-12-03T12:30:00")
    swim = swims.json()["items"][0]
    assert swim["id"] == str(SWIM_ID)
    assert swim["is_health_kit"] is True
    assert swim["total_meters"] == 1500
    assert swim["total_seconds"] == 1800
    assert swim["workout"] == {"version": 1, "items": []}


def test_the_same_workout_again_changes_nothing(signed_in: Session):
    client.put(f"/v1/me/health-workouts/{WORKOUT}", headers=bearer(), json=workout_body())

    again = client.put(
        f"/v1/me/health-workouts/{WORKOUT}",
        headers=bearer(),
        json=workout_body(swim_id=str(OTHER_SWIM), distance_meters=9000),
    )

    assert again.status_code == 200
    assert again.json()["swim_id"] == str(SWIM_ID)
    assert again.json()["distance_meters"] == 1500
    assert len(signed_in.exec(select(SwimSession)).all()) == 1


def test_a_deleted_swim_can_be_imported_again(signed_in: Session):
    # Accepted for now (decided 2026-12-03): the HealthKit id lives on the swim, so it goes
    # with a deleted swim. The app only re-reads old workouts after a reinstall or the
    # 90-day import.
    client.put(f"/v1/me/health-workouts/{WORKOUT}", headers=bearer(), json=workout_body())
    client.delete(f"/v1/me/swims/{SWIM_ID}", headers=bearer())

    again = client.put(
        f"/v1/me/health-workouts/{WORKOUT}",
        headers=bearer(),
        json=workout_body(swim_id=str(OTHER_SWIM)),
    )

    assert again.status_code == 201
    assert again.json()["swim_id"] == str(OTHER_SWIM)


def test_another_person_can_import_a_workout_with_the_same_id(signed_in: Session):
    add_auth_user(signed_in, BEN_ID)
    signed_in.add(Profile(id=BEN_ID, username="ben", timezone="America/Toronto"))
    signed_in.commit()
    client.put(f"/v1/me/health-workouts/{WORKOUT}", headers=bearer(), json=workout_body())

    theirs = client.put(
        f"/v1/me/health-workouts/{WORKOUT}",
        headers=bearer(BEN_ID),
        json=workout_body(swim_id=str(OTHER_SWIM)),
    )

    assert theirs.status_code == 201


def test_completing_the_swim_keeps_apple_healths_values(signed_in: Session):
    client.put(f"/v1/me/health-workouts/{WORKOUT}", headers=bearer(), json=workout_body())
    completed = {
        "started_at": STARTED.isoformat(),
        "notes": "felt good",
        "workout": {
            "version": 1,
            "items": [
                {
                    "type": "exercise",
                    "id": STEP,
                    "stroke": "breaststroke",
                    "distance_meters": 400,
                    "duration_seconds": 600,
                }
            ],
        },
    }

    saved = client.put(f"/v1/me/swims/{SWIM_ID}", headers=bearer(), json=completed)
    moved = client.put(
        f"/v1/me/swims/{SWIM_ID}",
        headers=bearer(),
        json={**completed, "started_at": (STARTED - timedelta(hours=1)).isoformat()},
    )

    assert saved.status_code == 200
    assert saved.json()["notes"] == "felt good"
    assert saved.json()["is_health_kit"] is True
    assert saved.json()["total_meters"] == 1500
    assert saved.json()["total_seconds"] == 1800
    assert moved.status_code == 409
    assert moved.json()["code"] == "health_swim_locked"


@pytest.mark.parametrize(
    "overrides",
    [
        {"ended_at": (STARTED - timedelta(minutes=1)).isoformat()},
        {
            "started_at": (NOW + timedelta(hours=1)).isoformat(),
            "ended_at": (NOW + timedelta(hours=2)).isoformat(),
        },
        {"ended_at": (STARTED + timedelta(hours=9)).isoformat()},
        {"distance_meters": -1},
    ],
)
def test_impossible_workouts_are_refused(signed_in: Session, overrides: dict[str, object]):
    response = client.put(
        f"/v1/me/health-workouts/{WORKOUT}", headers=bearer(), json=workout_body(**overrides)
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert signed_in.exec(select(SwimSession)).all() == []


def test_a_swim_id_already_used_is_id_conflict(signed_in: Session):
    signed_in.add(SwimSession(id=SWIM_ID, profile_id=USER_ID, started_at=STARTED))
    signed_in.commit()

    response = client.put(
        f"/v1/me/health-workouts/{WORKOUT}", headers=bearer(), json=workout_body()
    )

    assert response.status_code == 409
    assert response.json()["code"] == "id_conflict"


def test_an_import_needs_a_profile(signed_in: Session):
    response = client.put(
        f"/v1/me/health-workouts/{WORKOUT}", headers=bearer(NO_PROFILE), json=workout_body()
    )

    assert response.status_code == 404
    assert response.json()["code"] == "profile_missing"
