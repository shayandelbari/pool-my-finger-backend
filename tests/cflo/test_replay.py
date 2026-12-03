"""Replaying finished weeks into C.Flo ratings."""

from datetime import date, timedelta

import pytest

from app.cflo import rules
from app.cflo.replay import WeekInput, WeekState, replay

FIRST = date(2026, 1, 5)  # a Monday


def _weeks(*done: float | None, target: int = 2) -> list[WeekInput]:
    """One week per value, from FIRST: a number is a 2-swim goal week, None is no goal."""
    return [
        WeekInput(
            week_start=FIRST + timedelta(weeks=i),
            goal_type=None if value is None else "frequency",
            target=None if value is None else target,
            done=0 if value is None else value,
        )
        for i, value in enumerate(done)
    ]


def _states(results) -> list[str]:
    return [str(result.state) for result in results]


def test_c_flo_starts_with_the_first_goal():
    results = replay(_weeks(None, None, 2))

    assert len(results) == 1
    assert results[0].week_start == FIRST + timedelta(weeks=2)
    assert results[0].rating > rules.START_RATING


def test_each_scored_week_builds_on_the_last():
    results = replay(_weeks(2, 2, 1))

    rating = rules.START_RATING
    for scored_weeks, (done, result) in enumerate(zip((2, 2, 1), results, strict=True)):
        week = rules.score_week(
            rating,
            goal_type="frequency",
            target=2,
            done=done,
            scored_weeks=scored_weeks,
            returning=False,
            after_miss=False,
        )
        assert result.rating == pytest.approx(week.rating)
        assert result.change == pytest.approx(week.change)
        rating = week.rating


def test_flex_then_two_misses_then_a_pause():
    results = replay(_weeks(2, 2, 0, 0, 0, 0, 0))

    assert _states(results) == ["scored", "scored", "flex", "missed", "missed", "paused", "paused"]
    flex, miss, third = results[2], results[3], results[4]
    assert flex.change == 0
    assert miss.change < 0
    assert third.change < 0
    assert results[5].rating == third.rating
    assert results[6].change == 0


def test_a_flex_week_is_free_again_after_8_weeks():
    # Flex in week 1; a miss 5 weeks later is a normal miss; 8 weeks after the flex it's free.
    results = replay(_weeks(2, 0, 2, 2, 2, 2, 0, 2, 2, 0, 2))

    assert _states(results)[1] == "flex"
    assert _states(results)[6] == "missed"
    assert _states(results)[9] == "flex"


def test_the_first_miss_is_normal_when_no_flex_is_free():
    results = replay(_weeks(0, 2, 0, 0, 0))

    # Week 0 used the flex; weeks 2 to 4 are misses, and the third pauses.
    assert _states(results) == ["flex", "scored", "missed", "missed", "missed"]


def test_coming_back_takes_the_return_dip_then_bigger_steps():
    # Flex, two misses (paused from the next week), 8 weeks away, then back.
    weeks = _weeks(2, 2, 2, 0, 0, 0, *([0] * 8), 2, 2, 2, 2, 2)
    results = replay(weeks)

    paused_at = results[5].rating
    back = results[14]
    assert _states(results)[6:14] == ["paused"] * 8
    assert back.state is WeekState.SCORED
    assert back.returning
    dip = rules.return_dip(8)
    assert dip == 2
    expected = rules.score_week(
        paused_at - dip,
        goal_type="frequency",
        target=2,
        done=2,
        scored_weeks=5,
        returning=True,
        after_miss=False,
    )
    assert back.rating == pytest.approx(expected.rating)
    assert back.change == pytest.approx(expected.rating - paused_at)
    assert [result.returning for result in results[14:]] == [True, True, True, True, False]


def test_no_goal_works_like_a_pause():
    results = replay(_weeks(2, 2, None, None, None, None, 2))

    assert _states(results) == ["scored", "scored", *["no_goal"] * 4, "scored"]
    assert all(result.change == 0 for result in results[2:6])
    before = results[1].rating
    back = results[6]
    assert back.returning
    # Four weeks away: a dip of 1 before the week is scored.
    expected = rules.score_week(
        before - 1,
        goal_type="frequency",
        target=2,
        done=2,
        scored_weeks=2,
        returning=True,
        after_miss=False,
    )
    assert back.rating == pytest.approx(expected.rating)


def test_a_goal_set_again_without_swimming_stays_paused():
    results = replay(_weeks(2, None, 0, 0, 0, 0))

    assert _states(results) == ["scored", "no_goal", "paused", "paused", "paused", "paused"]
    assert results[-1].rating == results[0].rating


def test_meeting_the_goal_after_a_flex_week_is_a_comeback():
    results = replay(_weeks(2, 0, 2))

    after_flex = rules.score_week(
        results[1].rating,
        goal_type="frequency",
        target=2,
        done=2,
        scored_weeks=1,
        returning=False,
        after_miss=True,
    )
    assert results[2].change == pytest.approx(after_flex.change)


def test_a_late_log_changes_every_week_after_it():
    before = replay(_weeks(2, 0, 0, 2, 2))
    after = replay(_weeks(2, 2, 0, 2, 2))

    assert all(a.rating != b.rating for a, b in zip(after[1:], before[1:], strict=True))


def test_the_rating_never_drops_below_the_floor():
    # A hard goal and repeated misses with flex weeks spaced out.
    results = replay(_weeks(*([0, 0, 1] * 30), target=10))

    assert min(result.rating for result in results) >= rules.FLOOR_RATING


def test_a_shortened_first_week_is_scored_against_its_own_target():
    # A 5-swim goal set on a Saturday: 1 swim that week, then the full goal.
    weeks = [
        WeekInput(FIRST, "frequency", 1, 1),
        WeekInput(FIRST + timedelta(weeks=1), "frequency", 5, 5),
    ]

    first = replay(weeks)[0]

    expected = rules.score_week(
        rules.START_RATING,
        goal_type="frequency",
        target=1,
        done=1,
        scored_weeks=0,
        returning=False,
        after_miss=False,
    )
    assert first.change == pytest.approx(expected.change)
