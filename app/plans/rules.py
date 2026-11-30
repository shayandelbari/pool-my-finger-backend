"""Whether a session can be planned. No database and no network."""

from datetime import date, datetime, time, timedelta
from uuid import UUID, uuid5
from zoneinfo import ZoneInfo

from app.core.limits import SERIES_HORIZON_WEEKS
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


def _window(slot: SlotFact, day: date, zone: ZoneInfo) -> tuple[datetime, datetime]:
    start = datetime.combine(day, slot.start_time, tzinfo=zone)
    end = datetime.combine(day, slot.end_time, tzinfo=zone)
    if slot.end_time <= slot.start_time:
        end += timedelta(days=1)
    return start, end
