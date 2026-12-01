"""Which logged swims count toward the weekly goal and C.Flo (decided 2026-11-26 by Brett).

Pure: no database or network. A swim that doesn't count still shows in the swim list and
in History and Progress; it only adds nothing to the goal.

- A swim counts when it lasts at least 15 minutes or covers at least 300 m. A swim logged
  with only a distance or only a time is judged on that one value.
- At most 2 swims count on one day (in the profile's time zone), and a second swim counts
  only when it starts at least 1 hour after the first counted swim ends. The end is the
  start plus the swim's total time, so a swim with no time ends when it starts.
- Within a day, swims are taken in start order: the earliest ones that qualify count.
"""

from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

MIN_SECONDS = 15 * 60
MIN_METERS = 300
MAX_PER_DAY = 2
MIN_BREAK = timedelta(hours=1)


class Countable(Protocol):
    @property
    def started_at(self) -> datetime: ...

    @property
    def total_meters(self) -> int: ...

    @property
    def total_seconds(self) -> int: ...


def long_enough(swim: Countable) -> bool:
    """At least 15 minutes or at least 300 m."""
    return swim.total_seconds >= MIN_SECONDS or swim.total_meters >= MIN_METERS


def counted[S: Countable](swims: Iterable[S], timezone: str) -> list[S]:
    """The swims that count, in start order."""
    zone = ZoneInfo(timezone)
    by_day: dict[date, list[S]] = {}
    for swim in sorted(swims, key=lambda swim: _utc(swim.started_at)):
        by_day.setdefault(_utc(swim.started_at).astimezone(zone).date(), []).append(swim)
    kept: list[S] = []
    for day in sorted(by_day):
        kept.extend(_counted_on_one_day(by_day[day]))
    return kept


def _counted_on_one_day[S: Countable](swims: list[S]) -> list[S]:
    kept: list[S] = []
    last_end: datetime | None = None
    for swim in swims:
        if len(kept) == MAX_PER_DAY:
            break
        if not long_enough(swim):
            continue
        start = _utc(swim.started_at)
        if last_end is not None and start - last_end < MIN_BREAK:
            continue
        kept.append(swim)
        last_end = start + timedelta(seconds=swim.total_seconds)
    return kept


def _utc(moment: datetime) -> datetime:
    # SQLite hands back naive datetimes; they are UTC.
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment.astimezone(UTC)
