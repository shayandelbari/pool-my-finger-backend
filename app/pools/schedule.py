"""Turn stored periods, slots and hours into dated days.

No database and no network: the same rules build a pool's days and the dates a
slot can be planned on. "Today" is whatever `now` the caller passes, in `zone`
(America/Toronto in production).
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.models.pool.swim_slot import DayOfWeek
from app.models.pool.wire import (
    Lanes,
    OpeningHoursOut,
    PoolDayOut,
    SessionOut,
    SessionState,
    SwimPeriodOut,
    SwimSlotOut,
    WireAudience,
)

# Monday first: a week starts on Monday (docs/contract/api-contract.md).
_WEEKDAYS = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)


@dataclass(frozen=True)
class SlotFact:
    id: int
    weekday: str
    start_time: time
    end_time: time
    audience: str
    audience_label: str
    min_age: int | None
    max_age: int | None
    lane_count: int | None
    source: str
    notice: str | None
    is_cancelled: bool
    lanes: str = "unknown"
    removed_at: datetime | None = None


@dataclass(frozen=True)
class PeriodFact:
    id: int
    activity: str
    label: str
    valid_from: date
    valid_until: date | None
    slots: tuple[SlotFact, ...]
    removed_at: datetime | None = None


@dataclass(frozen=True)
class HoursFact:
    weekday: str | None
    opens: time
    closes: time
    valid_from: date | None
    valid_until: date | None
    is_closed: bool


@dataclass(frozen=True)
class NoteFact:
    id: int
    kind: str
    text: str
    language: str
    possibly_stale: bool = False
    needs_review: bool = False


@dataclass(frozen=True)
class PoolSchedule:
    closure_notice: str | None
    closure_source: str | None
    last_verified_at: datetime
    periods: tuple[PeriodFact, ...]
    opening_hours: tuple[HoursFact, ...]
    notes: tuple[NoteFact, ...]


def weekday_name(day: date) -> str:
    return _WEEKDAYS[day.weekday()]


def build_days(
    facts: PoolSchedule, *, start: date, count: int, now: datetime, zone: ZoneInfo
) -> list[PoolDayOut]:
    return [
        _day(facts, start + timedelta(days=offset), now=now, zone=zone) for offset in range(count)
    ]


def detail_periods(facts: PoolSchedule, *, start: date, days: int) -> list[SwimPeriodOut]:
    end = start + timedelta(days=days - 1)
    covering = [
        period
        for period in facts.periods
        if period.removed_at is None
        and _overlaps(period.valid_from, period.valid_until, start, end)
    ]
    covering.sort(key=lambda period: (period.valid_from, period.id))
    return [_period_out(period) for period in covering]


def detail_hours(facts: PoolSchedule, *, start: date, days: int) -> list[OpeningHoursOut]:
    end = start + timedelta(days=days - 1)
    seen = {weekday_name(start + timedelta(days=offset)) for offset in range(days)}
    kept = [
        hours
        for hours in facts.opening_hours
        if (hours.weekday is None or hours.weekday in seen)
        and _overlaps(hours.valid_from, hours.valid_until, start, end)
    ]
    return [
        OpeningHoursOut(
            weekday=DayOfWeek(hours.weekday) if hours.weekday is not None else None,
            opens=hours.opens,
            closes=hours.closes,
            valid_from=hours.valid_from,
            valid_until=hours.valid_until,
            is_closed=hours.is_closed,
        )
        for hours in kept
    ]


def plannable_dates(
    slot: SlotFact,
    facts: PoolSchedule,
    *,
    start: date,
    end: date,
    now: datetime,
    zone: ZoneInfo,
) -> list[date]:
    dates: list[date] = []
    day = start
    while day <= end:
        if _can_plan(slot, facts, day, now=now, zone=zone):
            dates.append(day)
        day += timedelta(days=1)
    return dates


def occurrence_state(
    slot: SlotFact, on: date, facts: PoolSchedule, *, now: datetime, zone: ZoneInfo
) -> str:
    """How this slot stands on `on`: on, cancelled, pool_closed, or removed.

    `removed` is for a planned swim that still points at a dropped slot. Catalog
    days never list that slot.
    """
    if slot.removed_at is not None:
        return "removed"
    if _day_is_closed(facts, on):
        return "pool_closed"
    if _cancelled_on(slot, on, facts.last_verified_at, now, zone):
        return "cancelled"
    return "on"


def _day(facts: PoolSchedule, on: date, *, now: datetime, zone: ZoneInfo) -> PoolDayOut:
    closed = _day_is_closed(facts, on)
    sessions: list[SessionOut] = []
    if not closed:
        period = _period_on(facts, on)
        if period is not None:
            name = weekday_name(on)
            running = [
                item for item in period.slots if item.removed_at is None and item.weekday == name
            ]
            running.sort(key=lambda item: (item.start_time, item.id))
            sessions = [_session(item, on, facts, now=now, zone=zone) for item in running]
    return PoolDayOut(
        date=on,
        weekday=DayOfWeek(weekday_name(on)),
        closed=closed,
        notice=_closed_notice(facts, on) if closed else None,
        sessions=sessions,
    )


def _session(
    slot: SlotFact, on: date, facts: PoolSchedule, *, now: datetime, zone: ZoneInfo
) -> SessionOut:
    state = occurrence_state(slot, on, facts, now=now, zone=zone)
    return SessionOut(
        slot_id=slot.id,
        start_time=slot.start_time,
        end_time=slot.end_time,
        audience=_wire_audience(slot.audience),
        lanes=Lanes(slot.lanes),
        audience_label=slot.audience_label,
        min_age=slot.min_age,
        max_age=slot.max_age,
        lane_count=slot.lane_count,
        state=SessionState(state),
        notice=slot.notice,
        original_start_time=None,
        original_end_time=None,
        source=slot.source,  # type: ignore[arg-type]
    )


def _period_out(period: PeriodFact) -> SwimPeriodOut:
    slots = [item for item in period.slots if item.removed_at is None]
    slots.sort(key=lambda item: (_WEEKDAYS.index(item.weekday), item.start_time, item.id))
    return SwimPeriodOut(
        id=period.id,
        activity=period.activity,
        label=period.label,
        valid_from=period.valid_from,
        valid_until=period.valid_until,
        slots=[_slot_out(item) for item in slots],
    )


def _slot_out(slot: SlotFact) -> SwimSlotOut:
    return SwimSlotOut(
        id=slot.id,
        weekday=DayOfWeek(slot.weekday),
        start_time=slot.start_time,
        end_time=slot.end_time,
        audience=_wire_audience(slot.audience),
        lanes=Lanes(slot.lanes),
        audience_label=slot.audience_label,
        min_age=slot.min_age,
        max_age=slot.max_age,
        lane_count=slot.lane_count,
    )


def _wire_audience(audience: str) -> WireAudience:
    """A row still holding the legacy `lane_swimming` audience (written by an older
    version during a deploy) reads as `other`; its `lanes` column already says yes."""
    return WireAudience("other" if audience == "lane_swimming" else audience)


def _can_plan(
    slot: SlotFact, facts: PoolSchedule, on: date, *, now: datetime, zone: ZoneInfo
) -> bool:
    period = _period_on(facts, on)
    if period is None or not any(item.id == slot.id for item in period.slots):
        return False
    if slot.weekday != weekday_name(on):
        return False
    if occurrence_state(slot, on, facts, now=now, zone=zone) != "on":
        return False
    return _ends_at(on, slot.end_time, slot.start_time, zone) > _in_zone(now, zone)


def _day_is_closed(facts: PoolSchedule, on: date) -> bool:
    if facts.closure_notice:
        return True
    return any(_hours_cover(hours, on) and hours.is_closed for hours in facts.opening_hours)


def _closed_notice(facts: PoolSchedule, on: date) -> str | None:
    if facts.closure_notice:
        return facts.closure_notice
    if not _day_is_closed(facts, on):
        return None
    for note in facts.notes:
        if note.kind in ("closure", "hours"):
            return note.text
    return None


def _period_on(facts: PoolSchedule, on: date) -> PeriodFact | None:
    covering = [
        period
        for period in facts.periods
        if period.removed_at is None and _covers(period.valid_from, period.valid_until, on)
    ]
    if not covering:
        return None
    return max(covering, key=lambda period: (period.valid_from, period.id))


def _cancelled_on(
    slot: SlotFact, on: date, verified_at: datetime, now: datetime, zone: ZoneInfo
) -> bool:
    """The page's "Cancelled" mark means one occurrence: the next start after the check.

    Once that occurrence has ended and the pool has not been checked again, the
    mark is stale and nothing is cancelled.
    """
    if not slot.is_cancelled:
        return False
    found = _first_start_after(slot, verified_at, zone)
    if found is None:
        return False
    cancelled_on, end_at = found
    if end_at <= _in_zone(now, zone):
        return False
    return on == cancelled_on


def _first_start_after(
    slot: SlotFact, after: datetime, zone: ZoneInfo
) -> tuple[date, datetime] | None:
    after_local = _in_zone(after, zone)
    day = after_local.date()
    for offset in range(8):
        candidate = day + timedelta(days=offset)
        if weekday_name(candidate) != slot.weekday:
            continue
        start_at = datetime.combine(candidate, slot.start_time, tzinfo=zone)
        if start_at > after_local:
            return candidate, _ends_at(candidate, slot.end_time, slot.start_time, zone)
    return None


def _ends_at(day: date, end: time, start: time, zone: ZoneInfo) -> datetime:
    end_at = datetime.combine(day, end, tzinfo=zone)
    if end <= start:
        end_at += timedelta(days=1)
    return end_at


def _hours_cover(hours: HoursFact, on: date) -> bool:
    if hours.weekday is not None and hours.weekday != weekday_name(on):
        return False
    return _covers(hours.valid_from, hours.valid_until, on)


def _covers(valid_from: date | None, valid_until: date | None, on: date) -> bool:
    if valid_from is not None and on < valid_from:
        return False
    if valid_until is not None and on > valid_until:
        return False
    return True


def _overlaps(valid_from: date | None, valid_until: date | None, start: date, end: date) -> bool:
    if valid_until is not None and valid_until < start:
        return False
    if valid_from is not None and valid_from > end:
        return False
    return True


def _in_zone(moment: datetime, zone: ZoneInfo) -> datetime:
    if moment.tzinfo is None:
        return moment.replace(tzinfo=ZoneInfo("UTC")).astimezone(zone)
    return moment.astimezone(zone)
