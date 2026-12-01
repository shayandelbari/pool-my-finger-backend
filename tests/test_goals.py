"""Goal routes and the Monday a week starts on."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.auth import get_token_verifier
from app.core.db import get_session
from app.goals.weeks import week_start
from app.main import app
from app.models.user.profile import Profile
from app.routers.goals import goal_now
from app.routers.swims import swim_now
from tests.jwt_helpers import USER_ID, FakeKeySource, make_token, make_verifier, new_private_key
from tests.models.test_user_models import add_auth_user

client = TestClient(app)
private_key = new_private_key()
# Monday 30 November 2026, 15:00 UTC, which is 10:00 in Montréal.
NOW = datetime(2026, 11, 30, 15, 0, tzinfo=UTC)
GOAL_ID = UUID("60000000-0000-0000-0000-000000000001")
NEXT_ID = UUID("60000000-0000-0000-0000-000000000002")
SWIM_ID = UUID("60000000-0000-0000-0000-000000000010")


@pytest.fixture
def signed_in(session: Session):
    source = FakeKeySource(private_key)
    app.dependency_overrides[get_token_verifier] = lambda: make_verifier(source)
    app.dependency_overrides[get_session] = _same(session)
    app.dependency_overrides[goal_now] = lambda: NOW
    add_auth_user(session, USER_ID)
    session.add(Profile(id=USER_ID, username="ada", timezone="America/Toronto"))
    session.commit()
    yield session
    app.dependency_overrides.clear()


def _same(session: Session):
    def override():
        yield session

    return override


def bearer() -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(private_key)}"}


def test_a_week_starts_on_monday_in_the_profile_zone():
    # 04:00 UTC Monday is still Sunday evening in Montréal.
    sunday_night = datetime(2026, 11, 30, 4, 0, tzinfo=UTC)

    assert week_start(sunday_night, "America/Toronto") == datetime(2026, 11, 23).date()


def test_the_first_goal_applies_this_week_and_the_next_one_waits(signed_in: Session):
    first = client.put(
        "/v1/me/goal",
        headers=bearer(),
        json={"id": str(GOAL_ID), "type": "frequency", "goal_value": 3},
    )
    second = client.put(
        "/v1/me/goal",
        headers=bearer(),
        json={"id": str(NEXT_ID), "type": "frequency", "goal_value": 4},
    )
    current = client.get("/v1/me/goal", headers=bearer())

    assert first.status_code == 201
    assert first.json()["effective_at"] == "2026-11-30"
    assert second.status_code == 201
    assert second.json()["effective_at"] == "2026-12-07"
    body = current.json()
    assert body["week_start"] == "2026-11-30"
    assert body["goal"]["goal_value"] == 3
    assert body["next_goal"]["goal_value"] == 4
    assert body["value_achieved"] == 0


def test_the_same_goal_id_changes_nothing(signed_in: Session):
    client.put(
        "/v1/me/goal",
        headers=bearer(),
        json={"id": str(GOAL_ID), "type": "frequency", "goal_value": 3},
    )

    again = client.put(
        "/v1/me/goal",
        headers=bearer(),
        json={"id": str(GOAL_ID), "type": "frequency", "goal_value": 3},
    )
    changed = client.put(
        "/v1/me/goal",
        headers=bearer(),
        json={"id": str(GOAL_ID), "type": "distance_meters", "goal_value": 1000},
    )

    assert again.status_code == 200
    assert changed.status_code == 409
    assert changed.json()["code"] == "id_conflict"


def test_no_goal_clears_the_current_goal(signed_in: Session):
    client.put(
        "/v1/me/goal",
        headers=bearer(),
        json={"id": str(GOAL_ID), "type": "frequency", "goal_value": 3},
    )
    cleared = client.put(
        "/v1/me/goal",
        headers=bearer(),
        json={"id": str(NEXT_ID), "type": "no_goal", "goal_value": None},
    )
    current = client.get("/v1/me/goal", headers=bearer())

    # A goal is already in effect, so no_goal waits until next Monday.
    assert cleared.json()["effective_at"] == "2026-12-07"
    assert current.json()["goal"]["type"] == "frequency"
    assert current.json()["next_goal"]["type"] == "no_goal"


def test_a_swim_updates_this_weeks_progress(signed_in: Session):
    client.put(
        "/v1/me/goal",
        headers=bearer(),
        json={"id": str(GOAL_ID), "type": "frequency", "goal_value": 3},
    )
    saved = client.put(
        f"/v1/me/swims/{SWIM_ID}",
        headers=bearer(),
        json=_swim(NOW - timedelta(hours=1), meters=400),
    )
    current = client.get("/v1/me/goal", headers=bearer())
    history = client.get("/v1/me/goals", headers=bearer())
    scores = client.get("/v1/me/cflo", headers=bearer())

    assert saved.status_code == 201
    assert current.json()["value_achieved"] == 1
    assert history.json() == []
    # C.Flo only scores finished weeks; this is the first one (tests/test_cflo.py).
    assert scores.json() == []


def test_deleting_the_swim_returns_progress_to_zero(signed_in: Session):
    client.put(
        "/v1/me/goal",
        headers=bearer(),
        json={"id": str(GOAL_ID), "type": "distance_meters", "goal_value": 1000},
    )
    client.put(
        f"/v1/me/swims/{SWIM_ID}",
        headers=bearer(),
        json={
            "started_at": (NOW - timedelta(hours=1)).isoformat(),
            "workout": {
                "version": 1,
                "items": [
                    {
                        "type": "exercise",
                        "id": "60000000-0000-0000-0000-000000000020",
                        "stroke": "front_crawl",
                        "distance_meters": 400,
                        "duration_seconds": 90,
                    }
                ],
            },
        },
    )
    client.delete(f"/v1/me/swims/{SWIM_ID}", headers=bearer())

    assert client.get("/v1/me/goal", headers=bearer()).json()["value_achieved"] == 0


def test_only_swims_that_count_add_to_the_goal(signed_in: Session):
    client.put(
        "/v1/me/goal",
        headers=bearer(),
        json={"id": str(GOAL_ID), "type": "frequency", "goal_value": 3},
    )
    # Monday morning in Montréal: a 200 m swim is too short to count.
    morning = NOW - timedelta(hours=3)
    swims = [
        (morning, 200),
        (morning + timedelta(minutes=10), 400),
        # Starts 10 minutes after the last one: no hour's break, so it doesn't count.
        (morning + timedelta(minutes=20), 400),
        (morning + timedelta(hours=2), 400),
    ]
    for index, (started, meters) in enumerate(swims):
        swim_id = UUID(f"60000000-0000-0000-0000-0000000001{index:02d}")
        client.put(f"/v1/me/swims/{swim_id}", headers=bearer(), json=_swim(started, meters))

    assert client.get("/v1/me/goal", headers=bearer()).json()["value_achieved"] == 2


def test_a_swim_with_no_workout_doesnt_count(signed_in: Session):
    client.put(
        "/v1/me/goal",
        headers=bearer(),
        json={"id": str(GOAL_ID), "type": "frequency", "goal_value": 3},
    )
    saved = client.put(
        f"/v1/me/swims/{SWIM_ID}",
        headers=bearer(),
        json={
            "started_at": (NOW - timedelta(hours=1)).isoformat(),
            "workout": {"version": 1, "items": []},
        },
    )

    assert saved.status_code == 201
    assert client.get("/v1/me/goal", headers=bearer()).json()["value_achieved"] == 0


def _swim(started: datetime, meters: int) -> dict:
    return {
        "started_at": started.isoformat(),
        "workout": {
            "version": 1,
            "items": [
                {
                    "type": "exercise",
                    "id": str(uuid4()),
                    "stroke": "front_crawl",
                    "distance_meters": meters,
                }
            ],
        },
    }


def test_a_goal_set_on_saturday_has_a_shortened_first_week(signed_in: Session):
    # Saturday 5 December 2026, 10:00 in Montréal: two days left in the week.
    saturday = datetime(2026, 12, 5, 15, 0, tzinfo=UTC)
    app.dependency_overrides[goal_now] = lambda: saturday
    client.put(
        "/v1/me/goal",
        headers=bearer(),
        json={"id": str(GOAL_ID), "type": "frequency", "goal_value": 5},
    )
    this_week = client.get("/v1/me/goal", headers=bearer()).json()

    app.dependency_overrides[goal_now] = lambda: saturday + timedelta(days=2)
    next_week = client.get("/v1/me/goal", headers=bearer()).json()

    assert this_week["goal"]["goal_value"] == 5
    assert this_week["week_target"] == 1
    assert next_week["week_start"] == "2026-12-07"
    assert next_week["week_target"] == 5


def test_past_weeks_carry_their_target(signed_in: Session):
    saturday = datetime(2026, 12, 5, 15, 0, tzinfo=UTC)
    app.dependency_overrides[goal_now] = lambda: saturday
    app.dependency_overrides[swim_now] = lambda: saturday
    client.put(
        "/v1/me/goal",
        headers=bearer(),
        json={"id": str(GOAL_ID), "type": "frequency", "goal_value": 5},
    )
    client.put(
        f"/v1/me/swims/{SWIM_ID}",
        headers=bearer(),
        json=_swim(saturday - timedelta(hours=1), meters=400),
    )

    app.dependency_overrides[goal_now] = lambda: saturday + timedelta(days=2)
    history = client.get("/v1/me/goals", headers=bearer()).json()

    assert history == [
        {
            "week_start": "2026-11-30",
            "goal": history[0]["goal"],
            "value_achieved": 1,
            "week_target": 1,
        }
    ]
