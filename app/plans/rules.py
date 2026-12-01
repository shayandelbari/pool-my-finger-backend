"""Whether a session can be planned. No database and no network."""

from datetime import date, datetime, time, timedelta
from uuid import UUID, uuid5
from zoneinfo import ZoneInfo

from app.core.limits import MAX_JOIN_GAP_MINUTES, SERIES_HORIZON_WEEKS
from app.pools.schedule import (
    PoolSchedule,
    SlotFact,
    occurrence_state,
    plannable_dates,
    weekday_name,
)


def on_date(starts_at: datetime, zone: ZoneInfo) -> date:
    return as_utc(starts_at).astimezone(zone).date()


def as_utc(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        return moment.replace(tzinfo=ZoneInfo("UTC"))
    return moment.astimezone(ZoneInfo("UTC"))


def swim_id_for(series_id: UUID, day: date) -> UUID:
    """The same series and date always name the same swim, so a retry does not duplicate it."""
    return uuid5(series_id, day.isoformat())


def refusal(
    slot: SlotFact,
    facts: PoolSchedule,
    *,
    valid_from: date,
    valid_until: date | None,
    starts_at: datetime,
    ends_at: datetime,
    now: datetime,
    zone: ZoneInfo,
) -> str | None:
    """A contract error code, `outside_window` when the times leave the slot, or nothing."""
    day = on_date(starts_at, zone)
    if day < valid_from or (valid_until is not None and day > valid_until):
        return "slot_not_on_date"
    if weekday_name(day) != slot.weekday:
        return "slot_not_on_date"
    state = occurrence_state(slot, day, facts, now=now, zone=zone)
    if state == "pool_closed":
        return "slot_not_on_date"
    if state == "cancelled":
        return "session_cancelled"
    if state == "removed":
        return "slot_ended"
    if as_utc(ends_at) <= as_utc(now):
        return "slot_ended"
    if as_utc(starts_at) <= as_utc(now):
        return "starts_in_past"
    window_start, window_end = _window(slot, day, zone)
    if as_utc(ends_at) <= as_utc(starts_at):
        return "outside_window"
    if as_utc(starts_at) < as_utc(window_start) or as_utc(ends_at) > as_utc(window_end):
        return "outside_window"
    return None


def series_days(
    slot: SlotFact,
    facts: PoolSchedule,
    *,
    first: date,
    valid_until: date | None,
    now: datetime,
    zone: ZoneInfo,
) -> list[date]:
    """Dates from `first` through the earlier of the period end and the horizon."""
    last = first + timedelta(weeks=SERIES_HORIZON_WEEKS)
    if valid_until is not None and valid_until < last:
        last = valid_until
    return plannable_dates(slot, facts, start=first, end=last, now=now, zone=zone)


def wall_time(moment: datetime, zone: ZoneInfo) -> time:
    return as_utc(moment).astimezone(zone).timetz().replace(tzinfo=None)


_RUNNING = {"on", "partial_closure", "changed"}
_RANK = {
    "removed": 0,
    "pool_closed": 1,
    "cancelled": 2,
    "partial_closure": 3,
    "changed": 4,
    "on": 5,
}


def overall_state(states: list[str]) -> str:
    """The swim's status: shortened when some sessions still run and others don't."""
    if not states:
        return "removed"
    running = [state for state in states if state in _RUNNING]
    if running and len(running) < len(states):
        return "shortened"
    return min(states, key=lambda state: _RANK.get(state, 0))


def parts_not_joined(slots: list[SlotFact], pool_ids: list[int]) -> bool:
    """True when these sessions cannot be one swim.

    One session is an ordinary swim. Two or more must be the same pool and weekday,
    in order, with each next start 0 to 15 minutes after the previous end.
    """
    if len(slots) < 2:
        return False
    if len(slots) != len(pool_ids) or len(set(pool_ids)) != 1:
        return True
    if len({slot.id for slot in slots}) != len(slots):
        return True
    if len({slot.weekday for slot in slots}) != 1:
        return True
    for previous, nxt in zip(slots, slots[1:], strict=False):
        gap = gap_minutes(previous, nxt)
        if gap is None or gap < 0 or gap > MAX_JOIN_GAP_MINUTES:
            return True
    return False


def gap_minutes(previous: SlotFact, nxt: SlotFact) -> int | None:
    """Minutes from the end of one session to the start of the next. None overnight."""
    if previous.end_time <= previous.start_time or nxt.end_time <= nxt.start_time:
        return None
    end = datetime.combine(date.min, previous.end_time)
    start = datetime.combine(date.min, nxt.start_time)
    return int((start - end).total_seconds() // 60)


def session_refusal(
    slot: SlotFact,
    facts: PoolSchedule,
    *,
    valid_from: date,
    valid_until: date | None,
    day: date,
    now: datetime,
    zone: ZoneInfo,
) -> str | None:
    """Whether this session can be part of a plan on `day`, ignoring the user's times."""
    if day < valid_from or (valid_until is not None and day > valid_until):
        return "slot_not_on_date"
    if weekday_name(day) != slot.weekday:
        return "slot_not_on_date"
    state = occurrence_state(slot, day, facts, now=now, zone=zone)
    if state == "pool_closed":
        return "slot_not_on_date"
    if state == "cancelled":
        return "session_cancelled"
    if state == "removed":
        return "slot_ended"
    _start, window_end = _window(slot, day, zone)
    if as_utc(window_end) <= as_utc(now):
        return "slot_ended"
    return None


def span_outside(
    first: SlotFact,
    last: SlotFact,
    day: date,
    starts_at: datetime,
    ends_at: datetime,
    zone: ZoneInfo,
) -> bool:
    """The overall start has to sit in the first session and the end in the last."""
    if as_utc(ends_at) <= as_utc(starts_at):
        return True
    first_start, first_end = _window(first, day, zone)
    last_start, last_end = _window(last, day, zone)
    if as_utc(starts_at) < as_utc(first_start) or as_utc(starts_at) > as_utc(first_end):
        return True
    return as_utc(ends_at) < as_utc(last_start) or as_utc(ends_at) > as_utc(last_end)


def fit_span(
    slots: list[SlotFact],
    day: date,
    start_time: time,
    end_time: time,
    zone: ZoneInfo,
) -> tuple[datetime, datetime]:
    """Overall times for the sessions that run, pulled back onto those sessions."""
    starts_at = datetime.combine(day, start_time, tzinfo=zone)
    ends_at = datetime.combine(day, end_time, tzinfo=zone)
    if end_time <= start_time:
        ends_at += timedelta(days=1)
    first_start, first_end = _window(slots[0], day, zone)
    last_start, last_end = _window(slots[-1], day, zone)
    if as_utc(starts_at) < as_utc(first_start) or as_utc(starts_at) > as_utc(first_end):
        starts_at = first_start
    if as_utc(ends_at) < as_utc(last_start) or as_utc(ends_at) > as_utc(last_end):
        ends_at = last_end
    return starts_at, ends_at


def _window(slot: SlotFact, day: date, zone: ZoneInfo) -> tuple[datetime, datetime]:
    start = datetime.combine(day, slot.start_time, tzinfo=zone)
    end = datetime.combine(day, slot.end_time, tzinfo=zone)
    if slot.end_time <= slot.start_time:
        end += timedelta(days=1)
    return start, end
