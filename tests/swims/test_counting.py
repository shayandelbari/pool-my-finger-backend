"""Which swims count toward the goal and C.Flo."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest

from app.swims.counting import counted, long_enough

ZONE = "America/Toronto"
# Tuesday 1 December 2026, 08:00 in Montréal.
MORNING = datetime(2026, 12, 1, 13, 0, tzinfo=UTC)


@dataclass
class Swim:
    started_at: datetime
    total_meters: int = 1000
    total_seconds: int = 30 * 60
    name: str = ""


@pytest.mark.parametrize(
    ("meters", "seconds", "counts"),
    [
        (300, 0, True),  # distance only, at the line
        (299, 0, False),
        (0, 15 * 60, True),  # time only, at the line
        (0, 15 * 60 - 1, False),
        (200, 10 * 60, False),  # neither
        (200, 20 * 60, True),  # the time is enough
        (0, 0, False),  # no workout
    ],
)
def test_a_swim_needs_15_minutes_or_300_metres(meters: int, seconds: int, counts: bool):
    assert long_enough(Swim(MORNING, total_meters=meters, total_seconds=seconds)) is counts


def test_short_swims_are_left_out():
    short = Swim(MORNING, total_meters=100, total_seconds=5 * 60, name="short")
    real = Swim(MORNING + timedelta(hours=3), name="real")

    assert [swim.name for swim in counted([short, real], ZONE)] == ["real"]


def test_at_most_two_swims_count_on_one_day():
    swims = [Swim(MORNING + timedelta(hours=3 * i), name=str(i)) for i in range(3)]

    assert [swim.name for swim in counted(swims, ZONE)] == ["0", "1"]


def test_a_second_swim_needs_an_hours_break_after_the_first_ends():
    first = Swim(MORNING, total_seconds=30 * 60, name="first")
    # Starts 59 minutes after the first one ends: too soon.
    too_soon = Swim(MORNING + timedelta(minutes=89), name="too soon")
    # Starts exactly an hour after the first one ends.
    later = Swim(MORNING + timedelta(minutes=90), name="later")

    assert [swim.name for swim in counted([later, too_soon, first], ZONE)] == ["first", "later"]


def test_a_short_swim_doesnt_use_up_the_day():
    short = Swim(MORNING, total_meters=100, total_seconds=5 * 60, name="short")
    second = Swim(MORNING + timedelta(minutes=30), name="a")
    third = Swim(MORNING + timedelta(hours=3), name="b")

    assert [swim.name for swim in counted([short, second, third], ZONE)] == ["a", "b"]


def test_days_follow_the_profile_time_zone():
    # 23:30 and 00:45 in Montréal are two days, so both count without a break rule.
    late = Swim(datetime(2026, 12, 2, 4, 30, tzinfo=UTC), total_seconds=15 * 60, name="late")
    early = Swim(datetime(2026, 12, 2, 5, 45, tzinfo=UTC), name="early")
    third = Swim(datetime(2026, 12, 2, 12, 0, tzinfo=UTC), name="third")
    fourth = Swim(datetime(2026, 12, 2, 18, 0, tzinfo=UTC), name="fourth")

    # 1 Dec: late. 2 Dec: early and third; fourth is the day's third swim.
    assert [swim.name for swim in counted([fourth, third, early, late], ZONE)] == [
        "late",
        "early",
        "third",
    ]


def test_naive_times_are_read_as_utc():
    naive = Swim(MORNING.replace(tzinfo=None), name="naive")

    assert counted([naive], ZONE) == [naive]
