"""A week's target, shortened in the week a goal set mid-week starts."""

from datetime import UTC, date, datetime
from uuid import UUID

import pytest

from app.goals.target import days_left, shortened, week_target
from app.models.user.goal import Goal, GoalType
from tests.jwt_helpers import USER_ID

ZONE = "America/Toronto"
MONDAY = date(2026, 11, 30)
NEXT_MONDAY = date(2026, 12, 7)


def _goal(goal_type: GoalType, value: int | None, created: datetime, effective: date) -> Goal:
    return Goal(
        id=UUID("70000000-0000-0000-0000-000000000001"),
        profile_id=USER_ID,
        type=goal_type,
        goal_value=value,
        effective_at=effective,
        created_at=created,
    )


@pytest.mark.parametrize(
    ("goal_type", "value", "days", "target"),
    [
        (GoalType.FREQUENCY, 5, 2, 1),  # Saturday
        (GoalType.FREQUENCY, 3, 2, 1),
        (GoalType.FREQUENCY, 4, 5, 3),  # Wednesday
        (GoalType.FREQUENCY, 1, 1, 1),  # never below one step
        (GoalType.DISTANCE_METERS, 2000, 2, 600),
        (GoalType.DISTANCE_METERS, 1050, 1, 200),  # 150 m is half way: rounds up
        (GoalType.DISTANCE_METERS, 100, 1, 100),
        (GoalType.TIME_MINS, 120, 3, 45),  # Friday
        (GoalType.TIME_MINS, 30, 1, 15),
    ],
)
def test_a_first_week_target_is_shortened_to_the_days_left(
    goal_type: GoalType, value: int, days: int, target: int
):
    assert shortened(goal_type, value, days) == target


def test_a_goal_set_on_saturday_covers_two_days_then_the_full_goal():
    # Saturday 5 December 2026, 10:00 in Montréal.
    goal = _goal(GoalType.FREQUENCY, 5, datetime(2026, 12, 5, 15, 0, tzinfo=UTC), MONDAY)

    assert days_left(goal, MONDAY, ZONE) == 2
    assert week_target(goal, MONDAY, ZONE) == 1
    assert week_target(goal, NEXT_MONDAY, ZONE) == 5


def test_a_goal_set_on_monday_is_the_full_goal():
    goal = _goal(GoalType.FREQUENCY, 5, datetime(2026, 11, 30, 15, 0, tzinfo=UTC), MONDAY)

    assert week_target(goal, MONDAY, ZONE) == 5


def test_the_day_follows_the_profile_time_zone():
    # 03:00 UTC Monday 7 December is still Sunday evening in Montréal: one day left.
    goal = _goal(GoalType.FREQUENCY, 7, datetime(2026, 12, 7, 3, 0, tzinfo=UTC), MONDAY)

    assert days_left(goal, MONDAY, ZONE) == 1


def test_a_change_for_next_monday_is_never_shortened():
    # Saved on Thursday, applies from next Monday.
    goal = _goal(GoalType.FREQUENCY, 4, datetime(2026, 12, 3, 15, 0, tzinfo=UTC), NEXT_MONDAY)

    assert week_target(goal, NEXT_MONDAY, ZONE) == 4


def test_no_goal_has_no_target():
    cleared = _goal(GoalType.NO_GOAL, None, datetime(2026, 12, 3, 15, 0, tzinfo=UTC), MONDAY)

    assert week_target(None, MONDAY, ZONE) is None
    assert week_target(cleared, MONDAY, ZONE) is None


def test_naive_times_are_read_as_utc():
    goal = _goal(GoalType.FREQUENCY, 5, datetime(2026, 12, 5, 15, 0), MONDAY)

    assert week_target(goal, MONDAY, ZONE) == 1
