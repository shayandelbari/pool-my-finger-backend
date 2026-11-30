"""Plan a swim or a weekly series. Takes a session and does not commit."""

from datetime import datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlmodel import Session

from app.core.config import get_settings
from app.core.errors import APIError, FieldError
from app.core.page import Page
from app.core.tokens import AuthUser
from app.models.pool.swim_slot import SwimSlot
from app.models.user.notification import Notification
from app.models.user.scheduled_swim import ScheduledSwim
from app.models.user.scheduled_swim_series import ScheduledSwimSeries
from app.models.user.swim_group import SwimGroup
from app.plans import rules, store
from app.plans.rules import as_utc
from app.plans.wire import (
    Companion,
    PlannedSwim,
    PlanSeries,
    PlanSwim,
    ScheduleState,
    ScheduleStatus,
    SwimPatch,
)
from app.pools.schedule import SlotFact, occurrence_state
from app.pools.store import load as load_catalog
from app.pools.store import schedule_of
from app.profiles import store as profiles


def list_planned(
    session: Session,
    user: AuthUser,
    *,
    starts_from: datetime | None,
    starts_to: datetime | None,
    now: datetime,
) -> Page[PlannedSwim]:
    rows = store.list_swims(session, user.id, starts_from=starts_from, starts_to=starts_to)
    return Page(items=[_out(session, row, now) for row in rows])


def plan_swim(
    session: Session,
    user: AuthUser,
    swim_id: UUID,
    body: PlanSwim,
    *,
    now: datetime,
    port: object | None = None,
    key: str = "",
) -> tuple[int, PlannedSwim]:
    _require_profile(session, user)
    existing = store.get_swim(session, swim_id)
    if existing is not None:
        if existing.profile_id != user.id:
            raise APIError(404, "not_found", "That swim wasn't found.")
        if _same_swim(existing, body):
            return 200, _out(session, existing, now)
        raise APIError(409, "id_conflict", "This swim already exists with different details.")
    slot, period, facts, fact = _live_slot(session, body.slot_id)
    zone = _zone()
    _refuse(
        fact, facts, period.valid_from, period.valid_until, body.starts_at, body.ends_at, now, zone
    )
    day = rules.on_date(body.starts_at, zone)
    taken = store.swim_on(session, user.id, slot.id or body.slot_id, day)
    if taken is not None:
        raise APIError(
            409,
            "already_planned",
            "You already planned that session.",
            data={"scheduled_swim_id": str(taken.id)},
        )
    row = ScheduledSwim(
        id=swim_id,
        profile_id=user.id,
        slot_id=slot.id or body.slot_id,
        on_date=day,
        starts_at=as_utc(body.starts_at),
        ends_at=as_utc(body.ends_at),
    )
    session.add(row)
    session.flush()
    _write_event(session, user, row, "upsert", port, key, now)
    return 201, _out(session, row, now)


def plan_series(
    session: Session,
    user: AuthUser,
    series_id: UUID,
    body: PlanSeries,
    *,
    now: datetime,
    port: object | None = None,
    key: str = "",
) -> tuple[int, list[PlannedSwim]]:
    _require_profile(session, user)
    existing = store.get_series(session, series_id)
    if existing is not None:
        if existing.profile_id != user.id:
            raise APIError(404, "not_found", "That series wasn't found.")
        if _same_series(session, existing, body):
            rows = store.series_swims(session, series_id)
            return 200, [_out(session, row, now) for row in rows]
        raise APIError(409, "id_conflict", "This series already exists with different details.")
    slot, period, facts, fact = _live_slot(session, body.slot_id)
    zone = _zone()
    days = rules.series_days(
        fact,
        facts,
        first=body.first_date,
        valid_until=period.valid_until,
        now=now,
        zone=zone,
    )
    if not days or days[0] != body.first_date:
        start, end = _on_day(fact, body.first_date, body.start_time, body.end_time, zone)
        _refuse(fact, facts, period.valid_from, period.valid_until, start, end, now, zone)
        raise APIError(422, "slot_not_on_date", "That session doesn't run on that date.")
    _times_fit(fact, body.first_date, body.start_time, body.end_time, zone)
    slot_id = slot.id or body.slot_id
    for day in days:
        taken = store.swim_on(session, user.id, slot_id, day)
        if taken is not None:
            raise APIError(
                409,
                "already_planned",
                "You already planned that session.",
                data={"scheduled_swim_id": str(taken.id)},
            )
    series = ScheduledSwimSeries(
        id=series_id,
        profile_id=user.id,
        slot_id=slot_id,
        first_date=body.first_date,
        last_date=period.valid_until,
    )
    session.add(series)
    session.flush()
    rows = []
    for day in days:
        starts_at, ends_at = _on_day(fact, day, body.start_time, body.end_time, zone)
        row = ScheduledSwim(
            id=rules.swim_id_for(series_id, day),
            profile_id=user.id,
            slot_id=slot_id,
            series_id=series_id,
            on_date=day,
            starts_at=as_utc(starts_at),
            ends_at=as_utc(ends_at),
        )
        session.add(row)
        rows.append(row)
    session.flush()
    for row in rows:
        _write_event(session, user, row, "upsert", port, key, now)
    return 201, [_out(session, row, now) for row in rows]


def patch_swim(
    session: Session,
    user: AuthUser,
    swim_id: UUID,
    body: SwimPatch,
    *,
    now: datetime,
    port: object | None = None,
    key: str = "",
) -> PlannedSwim:
    row = _owned(session, user, swim_id)
    starts_at = body.starts_at if body.starts_at is not None else row.starts_at
    ends_at = body.ends_at if body.ends_at is not None else row.ends_at
    _slot, _period, _facts, fact = _live_slot(session, row.slot_id)
    zone = _zone()
    if rules.on_date(starts_at, zone) != row.on_date:
        _outside()
    window_start, window_end = _window(fact, row.on_date, zone)
    if as_utc(ends_at) <= as_utc(starts_at):
        _outside()
    if as_utc(starts_at) < as_utc(window_start) or as_utc(ends_at) > as_utc(window_end):
        _outside()
    if as_utc(starts_at) != as_utc(row.starts_at) or as_utc(ends_at) != as_utc(row.ends_at):
        # Changing your own time means you're no longer swimming together.
        leave_group(session, row, now=now)
    row.starts_at = as_utc(starts_at)
    row.ends_at = as_utc(ends_at)
    session.flush()
    _write_event(session, user, row, "upsert", port, key, now)
    return _out(session, row, now)


def delete_swim(
    session: Session,
    user: AuthUser,
    swim_id: UUID,
    *,
    scope: str,
    now: datetime,
    port: object | None = None,
    key: str = "",
) -> None:
    if scope == "join":
        raise APIError(
            422,
            "validation_error",
            "Joined swims are not available yet.",
            fields=[FieldError(path="scope", message="scope join is not available.")],
        )
    if scope not in ("this", "future"):
        raise APIError(
            422,
            "validation_error",
            "scope must be this or future.",
            fields=[FieldError(path="scope", message="scope must be this or future.")],
        )
    row = store.get_swim(session, swim_id)
    if row is None:
        return
    if row.profile_id != user.id:
        raise APIError(404, "not_found", "That swim wasn't found.")
    if scope == "future" and row.series_id is not None:
        series_id = row.series_id
        for item in store.series_swims(session, series_id):
            if item.on_date >= row.on_date:
                _write_event(session, user, item, "delete", port, key, now)
                leave_group(session, item, now=now)
                _remove(session, item)
        earlier = [
            item for item in store.series_swims(session, series_id) if item.on_date < row.on_date
        ]
        series = store.get_series(session, series_id)
        if series is not None and earlier:
            series.last_date = row.on_date - timedelta(days=1)
        elif series is not None:
            session.delete(series)
        session.flush()
        return
    _write_event(session, user, row, "delete", port, key, now)
    leave_group(session, row, now=now)
    _remove(session, row)
    session.flush()


LEFT_SWIM = "swim_buddy_left"


def leave_group(session: Session, row: ScheduledSwim, *, now: datetime) -> None:
    """Take one person's swim out of its group (decided 2026-11-26).

    Nobody owns a group, the organizer included. Everyone still in it gets a notice and
    decides whether to go; their swims stay as they are. A group needs two people, so
    the last one left becomes a solo swim and the empty group is deleted.
    """
    if row.group_id is None:
        return
    group_id = row.group_id
    others = [other for other in store.group_swims(session, group_id) if other.id != row.id]
    row.group_id = None
    leaver = store.profile(session, row.profile_id)
    username = leaver.username if leaver is not None else None
    display_name = leaver.display_name if leaver is not None else None
    name = display_name or username or "Someone"
    for other in others:
        session.add(
            Notification(
                id=uuid4(),
                profile_id=other.profile_id,
                kind=LEFT_SWIM,
                swim_id=other.id,
                on_date=other.on_date,
                message=f"{name} can't make it anymore.",
                data={"username": username, "display_name": display_name},
                created_at=now,
                # Information only: nothing to answer, so it never blocks a later notice.
                resolved_at=now,
            )
        )
    if len(others) <= 1:
        for other in others:
            other.group_id = None
        session.flush()
        group = session.get(SwimGroup, group_id)
        if group is not None:
            session.delete(group)
    session.flush()


def _write_event(
    session, user, swim, action: str, port: object | None, key: str, now: datetime
) -> None:
    if port is None:
        return
    from app.calendar.service import mirror

    mirror(session, user, swim, action, port=port, key=key, now=now)


def _remove(session: Session, row: ScheduledSwim) -> None:
    for log in store.logs_of(session, row.id):
        log.scheduled_swim_id = None
    session.flush()
    session.delete(row)


def _owned(session: Session, user: AuthUser, swim_id: UUID) -> ScheduledSwim:
    row = store.get_swim(session, swim_id)
    if row is None or row.profile_id != user.id:
        raise APIError(404, "not_found", "That swim wasn't found.")
    return row


def _live_slot(session: Session, slot_id: int):
    slot = store.get_slot(session, slot_id)
    if slot is None or slot.id is None:
        raise APIError(422, "slot_not_found", "That session wasn't found.")
    period = store.get_period(session, slot.period_id)
    if period is None or period.id is None:
        raise APIError(422, "slot_not_found", "That session wasn't found.")
    if slot.removed_at is not None or period.removed_at is not None:
        raise APIError(422, "slot_ended", "That session has ended.")
    pool = store.get_pool(session, period.pool_id)
    if pool is None or pool.id is None:
        raise APIError(422, "slot_not_found", "That session wasn't found.")
    catalog = load_catalog(session, pool.id)
    facts = schedule_of(pool, catalog)
    return slot, period, facts, _fact(slot)


def _refuse(fact, facts, valid_from, valid_until, starts_at, ends_at, now, zone) -> None:
    code = rules.refusal(
        fact,
        facts,
        valid_from=valid_from,
        valid_until=valid_until,
        starts_at=starts_at,
        ends_at=ends_at,
        now=now,
        zone=zone,
    )
    if code is None:
        return
    if code == "outside_window":
        _outside()
    raise APIError(422, code, _DETAIL[code])


def _times_fit(fact: SlotFact, day, start_time, end_time, zone: ZoneInfo) -> None:
    starts_at, ends_at = _on_day(fact, day, start_time, end_time, zone)
    window_start, window_end = _window(fact, day, zone)
    if as_utc(ends_at) <= as_utc(starts_at) or as_utc(starts_at) < as_utc(window_start):
        _outside()
    if as_utc(ends_at) > as_utc(window_end):
        _outside()


def _on_day(fact: SlotFact, day, start_time, end_time, zone: ZoneInfo):
    starts_at = datetime.combine(day, start_time, tzinfo=zone)
    ends_at = datetime.combine(day, end_time, tzinfo=zone)
    if end_time <= start_time:
        ends_at += timedelta(days=1)
    return starts_at, ends_at


def _window(fact: SlotFact, day, zone: ZoneInfo):
    return _on_day(fact, day, fact.start_time, fact.end_time, zone)


def _outside() -> None:
    raise APIError(
        422,
        "validation_error",
        "The times have to stay inside the session.",
        fields=[FieldError(path="starts_at", message="The times have to stay inside the session.")],
    )


def show_swim(session: Session, row: ScheduledSwim, now: datetime) -> PlannedSwim:
    return _out(session, row, now)


def _out(session: Session, row: ScheduledSwim, now: datetime) -> PlannedSwim:
    slot = store.get_slot(session, row.slot_id)
    period = store.get_period(session, slot.period_id) if slot is not None else None
    pool = store.get_pool(session, period.pool_id) if period is not None else None
    zone = _zone()
    state = ScheduleState.REMOVED
    message = None
    checked = now
    if slot is not None and period is not None and pool is not None and pool.id is not None:
        catalog = load_catalog(session, pool.id)
        facts = schedule_of(pool, catalog)
        checked = facts.last_verified_at
        found = occurrence_or_removed(slot, facts, row.on_date, now, zone)
        state = ScheduleState(found)
        if found == "pool_closed":
            message = facts.closure_notice
        else:
            message = slot.notice
    return PlannedSwim(
        id=row.id,
        slot_id=row.slot_id,
        pool_id=pool.id if pool is not None and pool.id is not None else 0,
        pool_name=pool.name if pool is not None else "",
        starts_at=as_utc(row.starts_at),
        ends_at=as_utc(row.ends_at),
        series_id=row.series_id,
        swimming_with=_companions(session, row),
        schedule_status=ScheduleStatus(state=state, message=message, checked_at=as_utc(checked)),
        calendar_state=row.calendar_state,
    )


def occurrence_or_removed(slot: SwimSlot, facts, day, now, zone) -> str:
    if slot.removed_at is not None:
        return "removed"
    return occurrence_state(_fact(slot), day, facts, now=now, zone=zone)


def _companions(session: Session, row: ScheduledSwim) -> list[Companion]:
    if row.group_id is None:
        return []
    people = []
    for other in store.group_swims(session, row.group_id):
        if other.id == row.id:
            continue
        person = store.profile(session, other.profile_id)
        if person is None:
            continue
        buddy = store.accepted_buddy(session, row.profile_id, other.profile_id)
        people.append(
            Companion(
                swim_buddy_id=buddy.id if buddy is not None else None,
                username=person.username,
                display_name=person.display_name,
            )
        )
    people.sort(key=lambda person: person.username)
    return people


def _same_swim(row: ScheduledSwim, body: PlanSwim) -> bool:
    return (
        row.slot_id == body.slot_id
        and as_utc(row.starts_at) == as_utc(body.starts_at)
        and as_utc(row.ends_at) == as_utc(body.ends_at)
    )


def _same_series(session: Session, row: ScheduledSwimSeries, body: PlanSeries) -> bool:
    swims = store.series_swims(session, row.id)
    if not swims:
        return False
    zone = _zone()
    return (
        row.slot_id == body.slot_id
        and row.first_date == body.first_date
        and rules.wall_time(swims[0].starts_at, zone) == body.start_time
        and rules.wall_time(swims[0].ends_at, zone) == body.end_time
    )


def _fact(slot: SwimSlot) -> SlotFact:
    assert slot.id is not None
    return SlotFact(
        id=slot.id,
        weekday=slot.weekday.value,
        start_time=slot.start_time,
        end_time=slot.end_time,
        audience=slot.audience.value,
        audience_label=slot.audience_label,
        min_age=slot.min_age,
        max_age=slot.max_age,
        lane_count=slot.lane_count,
        source=slot.source.value,
        notice=slot.notice,
        is_cancelled=slot.is_cancelled,
        removed_at=slot.removed_at,
    )


def _require_profile(session: Session, user: AuthUser) -> None:
    if profiles.get_profile(session, user.id) is None:
        raise APIError(404, "profile_missing", "Finish setting up your profile.")


def _zone() -> ZoneInfo:
    return ZoneInfo(get_settings().catalog_timezone)


_DETAIL = {
    "slot_not_found": "That session wasn't found.",
    "slot_ended": "That session has ended.",
    "slot_not_on_date": "That session doesn't run on that date.",
    "session_cancelled": "The City cancelled that session.",
    "starts_in_past": "That session has already started.",
}
