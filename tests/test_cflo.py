"""GET /me/cflo: C.Flo replayed from the goal history and the swims that count."""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest

from app.cflo.replay import WeekInput, replay
from app.cflo.rules import START_RATING, displayed
from app.main import app
from app.routers.goals import goal_now
from app.routers.swims import swim_now
from tests.test_goals import GOAL_ID, NOW, _swim, bearer, client, signed_in  # noqa: F401

# signed_in (from test_goals): a profile in Montréal, the token, and the clocks set to NOW.
pytestmark = pytest.mark.usefixtures("signed_in")

# Monday 16 November 2026, 10:00 in Montréal: two finished weeks before NOW.
TWO_WEEKS_AGO = NOW - timedelta(weeks=2)


def _set_goal(at: datetime, value: int = 2) -> None:
    app.dependency_overrides[goal_now] = lambda: at
    client.put(
        "/v1/me/goal",
        headers=bearer(),
        json={"id": str(GOAL_ID), "type": "frequency", "goal_value": value},
    )
    app.dependency_overrides[goal_now] = lambda: NOW


def _log(*starts: datetime) -> None:
    app.dependency_overrides[swim_now] = lambda: NOW
    for index, started in enumerate(starts):
        swim_id = UUID(f"80000000-0000-0000-0000-0000000000{index:02d}")
        client.put(f"/v1/me/swims/{swim_id}", headers=bearer(), json=_swim(started, 400))


def test_no_goal_means_no_c_flo():
    assert client.get("/v1/me/cflo", headers=bearer()).json() == []


def test_finished_weeks_are_replayed_and_the_current_week_is_left_out():
    _set_goal(TWO_WEEKS_AGO)
    _log(
        TWO_WEEKS_AGO + timedelta(days=1),
        TWO_WEEKS_AGO + timedelta(days=2),
        TWO_WEEKS_AGO + timedelta(days=8),
        NOW - timedelta(hours=1),  # this week: not scored yet
    )

    scores = client.get("/v1/me/cflo", headers=bearer()).json()

    expected = replay(
        [
            WeekInput(date(2026, 11, 16), "frequency", 2, 2),
            WeekInput(date(2026, 11, 23), "frequency", 2, 1),
        ]
    )
    assert scores == [
        {"week_start": "2026-11-16", "score": displayed(expected[0].rating)},
        {"week_start": "2026-11-23", "score": displayed(expected[1].rating)},
    ]


def test_missed_weeks_come_from_the_goal_history():
    # A goal from 2 November and no swims: no cflo rows exist for those weeks.
    _set_goal(NOW - timedelta(weeks=4))

    scores = [week["score"] for week in client.get("/v1/me/cflo", headers=bearer()).json()]

    # Flex week, then two misses (the 3rd pauses), then paused.
    assert len(scores) == 4
    assert scores[0] == displayed(START_RATING)
    assert scores[1] < scores[0]
    assert scores[2] < scores[1]
    assert scores[3] == scores[2]


def test_a_late_log_changes_the_weeks_after_it():
    _set_goal(TWO_WEEKS_AGO)
    _log(TWO_WEEKS_AGO + timedelta(days=8))
    before = client.get("/v1/me/cflo", headers=bearer()).json()

    _log(TWO_WEEKS_AGO + timedelta(days=8), TWO_WEEKS_AGO + timedelta(days=1))
    after = client.get("/v1/me/cflo", headers=bearer()).json()

    assert after[0]["score"] > before[0]["score"]
    assert after[1]["score"] != before[1]["score"]


def test_weeks_limits_how_far_back():
    _set_goal(NOW - timedelta(weeks=4))

    scores = client.get("/v1/me/cflo?weeks=2", headers=bearer()).json()

    assert [week["week_start"] for week in scores] == ["2026-11-16", "2026-11-23"]


def test_the_goal_set_mid_week_is_scored_against_a_shortened_target():
    # Saturday 21 November 2026, 10:00 in Montréal: 2 days left, so 5 swims becomes 1.
    saturday = datetime(2026, 11, 21, 15, 0, tzinfo=UTC)
    _set_goal(saturday, value=5)
    _log(saturday + timedelta(hours=1))

    first = client.get("/v1/me/cflo", headers=bearer()).json()[0]

    expected = replay([WeekInput(date(2026, 11, 16), "frequency", 1, 1)])[0]
    assert first == {"week_start": "2026-11-16", "score": displayed(expected.rating)}
