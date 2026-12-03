"""One week of C.Flo. Expected numbers are worked out by hand from the formulas."""

import pytest

from app.cflo.rules import (
    FLOOR_RATING,
    comeback,
    displayed,
    expected,
    goal_rating,
    return_dip,
    score_week,
    step_size,
    week_score,
)


@pytest.mark.parametrize(
    ("goal_type", "target", "rating"),
    [
        ("frequency", 1, 1000),
        ("frequency", 2, 1120),
        ("frequency", 4, 1240),
        ("distance_meters", 2000, 1120),
        ("time_mins", 60, 1120),
        ("time_mins", 30, 1000),
        ("distance_meters", 500, 900),  # 880 is under the floor
        ("time_mins", 15, 900),
    ],
)
def test_goal_rating_adds_120_per_doubling(goal_type: str, target: int, rating: float):
    assert goal_rating(goal_type, target) == pytest.approx(rating)


def test_expected_score_follows_elo():
    assert expected(1000, 1000) == pytest.approx(0.5)
    assert expected(1400, 1000) == pytest.approx(10 / 11)
    assert expected(1000, 1120) == pytest.approx(1 / (1 + 10**0.3))


@pytest.mark.parametrize(
    ("done", "score"),
    [
        (0, 0.0),
        (1, 0.15 + 0.85 * 0.25**1.4),
        (2, 0.15 + 0.85 * 0.5**1.4),
        (4, 1.0),
        (5, 1 + 0.10 * 0.5**0.5),
        (6, 1.10),
        (10, 1.10),  # capped at 150%
    ],
)
def test_week_score_curve(done: int, score: float):
    assert week_score(done, 4) == pytest.approx(score)


def test_step_size_starts_doubled_and_tapers():
    assert step_size(0, returning=False) == pytest.approx(40)
    assert step_size(4, returning=False) == pytest.approx(30)
    assert step_size(8, returning=False) == pytest.approx(20)
    assert step_size(30, returning=False) == pytest.approx(20)
    assert step_size(30, returning=True) == pytest.approx(30)


def test_comeback_multiplier_slides_to_one():
    assert comeback(0.3) == pytest.approx(1.5)
    assert comeback(0.5) == pytest.approx(1.5)
    assert comeback(0.625) == pytest.approx(1.25)
    assert comeback(0.75) == pytest.approx(1.0)
    assert comeback(0.9) == pytest.approx(1.0)


def _week(rating: float, done: float, **kwargs):
    options = {
        "goal_type": "frequency",
        "target": 2,
        "scored_weeks": 30,
        "returning": False,
        "after_miss": False,
    }
    options.update(kwargs)
    return score_week(rating, done=done, **options)


def test_a_new_swimmer_meeting_the_goal():
    e = 1 / (1 + 10**0.3)

    week = _week(1000, 2, scored_weeks=0)

    assert week.expected == pytest.approx(e)
    assert week.change == pytest.approx(40 * (1 - e))
    assert week.rating == pytest.approx(1000 + 40 * (1 - e))


def test_beating_the_goal_earns_more_than_meeting_it():
    assert _week(1000, 3).change > _week(1000, 2).change


def test_a_miss_costs_half_of_k_times_expected():
    e = expected(1300, 1120)

    week = _week(1300, 0)

    assert week.change == pytest.approx(-0.5 * 20 * e)


def test_meeting_the_goal_earns_at_least_two():
    # Far above the goal, a met week would earn almost nothing.
    week = _week(1900, 2)

    assert week.change == pytest.approx(2)


def test_any_swimming_earns_one_while_building():
    # Expected 0.5 against a 4-swim goal, one swim: below expectation, but they swam.
    week = _week(1240, 1, target=4)

    assert week.expected < 0.75
    assert week.change == pytest.approx(1)


def test_a_partial_week_never_costs_an_established_swimmer():
    week = _week(1500, 1, target=4)

    assert week.expected >= 0.75
    assert week.change == 0


def test_a_comeback_week_is_multiplied():
    plain = _week(1000, 2)
    back = _week(1000, 2, after_miss=True)

    assert back.change == pytest.approx(plain.change * 1.5)


def test_the_rating_never_drops_below_the_floor():
    # A miss here would cost about 1.35.
    week = _week(801, 0)

    assert week.rating == FLOOR_RATING
    assert week.change == pytest.approx(-1)


def test_return_dip_is_one_per_four_weeks_capped_at_ten():
    assert return_dip(3) == 0
    assert return_dip(4) == 1
    assert return_dip(12) == 3
    assert return_dip(200) == 10


def test_displayed_rounds_halves_up():
    assert displayed(1153.5) == 1154
    assert displayed(1153.49) == 1153
