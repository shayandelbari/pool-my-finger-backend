"""Plan a swim or a weekly series. Takes a session and does not commit."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlmodel import Session

from app.core.config import get_settings
from app.core.errors import APIError, FieldError
from app.core.limits import SHORTEN_NOTICE_HOURS
from app.core.page import Page
from app.core.tokens import AuthUser
from app.models.pool.swim_slot import SwimSlot
from app.models.user.notification import Notification
from app.models.user.scheduled_swim import ScheduledSwim
from app.models.user.scheduled_swim_part import ScheduledSwimPart
from app.models.user.scheduled_swim_series import ScheduledSwimSeries
from app.models.user.scheduled_swim_series_part import ScheduledSwimSeriesPart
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
    SwimPart,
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
        if _same_swim(session, existing, body):
            return 200, _out(session, existing, now)
        raise APIError(409, "id_conflict", "This swim already exists with different details.")
    loaded = [_live_slot(session, slot_id) for slot_id in body.slot_ids]
    zone = _zone()
    day = rules.on_date(body.starts_at, zone)
    _check_parts(loaded, day, body.starts_at, body.ends_at, now, zone)
    for slot, _period, _facts, _fact in loaded:
        taken = store.swim_on(session, user.id, slot.id or 0, day)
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
        on_date=day,
        starts_at=as_utc(body.starts_at),
        ends_at=as_utc(body.ends_at),
    )
    session.add(row)
    session.flush()
    _add_parts(session, row, [slot.id or 0 for slot, *_rest in loaded])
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
    loaded = [_live_slot(session, slot_id) for slot_id in body.slot_ids]
    zone = _zone()
    _check_span(loaded, body.first_date, body.start_time, body.end_time, zone)
    by_slot = _days_by_slot(loaded, body.first_date, now, zone)
    days = sorted(set().union(*by_slot.values()))
    if not days or days[0] != body.first_date:
        slot, period, facts, fact = loaded[0]
        start, end = _on_day(fact, body.first_date, body.start_time, body.end_time, zone)
        _refuse(fact, facts, period.valid_from, period.valid_until, start, end, now, zone)
        raise APIError(422, "slot_not_on_date", "That session doesn't run on that date.")
    slot_ids = [slot.id or 0 for slot, *_rest in loaded]
    for day in days:
        for slot_id in slot_ids:
            if day not in by_slot[slot_id]:
                continue
            taken = store.swim_on(session, user.id, slot_id, day)
            if taken is not None:
                raise APIError(
                    409,
                    "already_planned",
                    "You already planned that session.",
                    data={"scheduled_swim_id": str(taken.id)},
                )
    ends = [period.valid_until for _slot, period, _facts, _fact in loaded]
    last_date = None if any(day is None for day in ends) else min(day for day in ends if day)
    series = ScheduledSwimSeries(
        id=series_id,
        profile_id=user.id,
        first_date=body.first_date,
        last_date=last_date,
    )
    session.add(series)
    session.flush()
    for position, slot_id in enumerate(slot_ids, start=1):
        session.add(
            ScheduledSwimSeriesPart(
                series_id=series_id,
                position=position,
                slot_id=slot_id,
                profile_id=user.id,
            )
        )
    session.flush()
    facts_by_id = {fact.id: fact for _slot, _period, _facts, fact in loaded}
    rows = []
    for day in days:
        running = [slot_id for slot_id in slot_ids if day in by_slot[slot_id]]
        starts_at, ends_at = rules.fit_span(
            [facts_by_id[slot_id] for slot_id in running],
            day,
            body.start_time,
            body.end_time,
            zone,
        )
        row = ScheduledSwim(
            id=rules.swim_id_for(series_id, day),
            profile_id=user.id,
            series_id=series_id,
            on_date=day,
            starts_at=as_utc(starts_at),
            ends_at=as_utc(ends_at),
        )
        session.add(row)
        rows.append((row, running))
    session.flush()
    for row, running in rows:
        _add_parts(session, row, running)
        dropped = [slot_id for slot_id in slot_ids if slot_id not in running]
        if dropped:
            _note_shortened(
                session,
                row,
                [facts_by_id[slot_id] for slot_id in running],
                [facts_by_id[slot_id] for slot_id in dropped],
                now,
                zone,
            )
    for row, _running in rows:
        _write_event(session, user, row, "upsert", port, key, now)
    return 201, [_out(session, row, now) for row, _running in rows]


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
    parts = store.parts_of(session, row.id)
    if not parts:
        raise APIError(404, "not_found", "That swim wasn't found.")
    _first, _period, _facts, first = _live_slot(session, parts[0].slot_id)
    _last, _last_period, _last_facts, last = _live_slot(session, parts[-1].slot_id)
    zone = _zone()
    if rules.on_date(starts_at, zone) != row.on_date:
        _outside()
    if rules.span_outside(first, last, row.on_date, starts_at, ends_at, zone):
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
    """Take one person's swim out of every group its sessions are in.

    A swim across sessions sits in one group per session. Everyone still in any of
    those groups gets one notice for this swim, not one per session. A group needs
    two people, so the last one left in a session becomes a solo swim.
    """
    parts = [part for part in store.parts_of(session, row.id) if part.group_id is not None]
    if not parts:
        return
    leaver = store.profile(session, row.profile_id)
    username = leaver.username if leaver is not None else None
    display_name = leaver.display_name if leaver is not None else None
    name = display_name or username or "Someone"
    told: set[UUID] = set()
    for part in parts:
        group_id = part.group_id
        if group_id is None:
            continue
        others = [other for other in store.group_swims(session, group_id) if other.id != row.id]
        part.group_id = None
        for other in others:
            if other.id in told:
                continue
            told.add(other.id)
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
                for other_part in store.parts_of(session, other.id):
                    if other_part.group_id == group_id:
                        other_part.group_id = None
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
    from app.notices.service import resolve_swim_invites

    # Its invites are deleted with it, so their notices stop asking.
    resolve_swim_invites(session, row.id)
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


@dataclass
class _PartView:
    part: ScheduledSwimPart
    slot: SwimSlot
    state: str
    message: str | None


@dataclass
class _SwimView:
    overall: str
    parts: list[_PartView]
    checked: datetime

    @property
    def running(self) -> list[_PartView]:
        return [item for item in self.parts if item.state in {"on", "partial_closure", "changed"}]

    @property
    def dropped(self) -> list[_PartView]:
        return [
            item for item in self.parts if item.state not in {"on", "partial_closure", "changed"}
        ]


def show_swim(session: Session, row: ScheduledSwim, now: datetime) -> PlannedSwim:
    return _out(session, row, now)


def event_bounds(session: Session, row: ScheduledSwim, now: datetime) -> tuple[datetime, datetime]:
    """Calendar times. A shortened swim ends with the last session that still runs."""
    start, end = as_utc(row.starts_at), as_utc(row.ends_at)
    view = _describe(session, row, now)
    if view is None or view.overall != "shortened" or not view.running:
        return start, end
    zone = _zone()
    first_start, _first_end = _window(_fact(view.running[0].slot), row.on_date, zone)
    _last_start, last_end = _window(_fact(view.running[-1].slot), row.on_date, zone)
    if start < as_utc(first_start):
        start = as_utc(first_start)
    if end > as_utc(last_end):
        end = as_utc(last_end)
    return start, end


def copy_times(swim: ScheduledSwim, running: list[SwimSlot]) -> tuple[datetime, datetime]:
    """The invited swim's times, pulled onto the sessions that still run."""
    if not running:
        return as_utc(swim.starts_at), as_utc(swim.ends_at)
    zone = _zone()
    starts_at, ends_at = rules.fit_span(
        [_fact(slot) for slot in running],
        swim.on_date,
        rules.wall_time(swim.starts_at, zone),
        rules.wall_time(swim.ends_at, zone),
        zone,
    )
    return as_utc(starts_at), as_utc(ends_at)


def notify_shortened(
    session: Session,
    swim: ScheduledSwim,
    running: list[SwimSlot],
    dropped: list[SwimSlot],
    now: datetime,
) -> None:
    _note_shortened(
        session,
        swim,
        [_fact(slot) for slot in running],
        [_fact(slot) for slot in dropped],
        now,
        _zone(),
    )


def discard_swim(
    session: Session,
    user: AuthUser,
    swim: ScheduledSwim,
    *,
    port: object | None,
    key: str,
    now: datetime,
) -> None:
    """Delete one swim, its calendar event and its place in each group. A log stays."""
    _write_event(session, user, swim, "delete", port, key, now)
    leave_group(session, swim, now=now)
    _remove(session, swim)


def note_shortened_after_import(session: Session, now: datetime) -> None:
    """Write swim_shortened for a City change in the next 48 hours."""
    horizon = now + timedelta(hours=SHORTEN_NOTICE_HOURS)
    zone = _zone()
    for row in store.upcoming(session, now, horizon):
        view = _describe(session, row, now)
        if view is None or view.overall != "shortened":
            continue
        _note_shortened(
            session,
            row,
            [_fact(part.slot) for part in view.running],
            [_fact(part.slot) for part in view.dropped],
            now,
            zone,
        )


def _out(session: Session, row: ScheduledSwim, now: datetime) -> PlannedSwim:
    view = _describe(session, row, now)
    pool = (
        _pool_of(session, view.parts[0].part.slot_id) if view is not None and view.parts else None
    )
    shown = []
    state = ScheduleState.REMOVED
    message = None
    checked = now
    if view is not None:
        state = ScheduleState(view.overall)
        checked = view.checked
        if view.overall == "pool_closed" and pool is not None and pool.id is not None:
            message = schedule_of(pool, load_catalog(session, pool.id)).closure_notice
        elif view.overall != "shortened" and view.parts:
            message = view.parts[0].message
        shown = [
            SwimPart(
                slot_id=item.part.slot_id,
                position=item.part.position,
                audience=item.slot.audience.value,
                schedule_status=ScheduleStatus(
                    state=ScheduleState(item.state),
                    message=item.message,
                    checked_at=as_utc(checked),
                ),
            )
            for item in view.parts
        ]
    return PlannedSwim(
        id=row.id,
        parts=shown,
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
    seen: set[UUID] = set()
    people = []
    for part in store.parts_of(session, row.id):
        if part.group_id is None:
            continue
        for other in store.group_swims(session, part.group_id):
            if other.id == row.id or other.profile_id in seen:
                continue
            seen.add(other.profile_id)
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


def _same_swim(session: Session, row: ScheduledSwim, body: PlanSwim) -> bool:
    slot_ids = [part.slot_id for part in store.parts_of(session, row.id)]
    return (
        slot_ids == body.slot_ids
        and as_utc(row.starts_at) == as_utc(body.starts_at)
        and as_utc(row.ends_at) == as_utc(body.ends_at)
    )


def _same_series(session: Session, row: ScheduledSwimSeries, body: PlanSeries) -> bool:
    swims = store.series_swims(session, row.id)
    if not swims:
        return False
    zone = _zone()
    slot_ids = [part.slot_id for part in store.series_parts(session, row.id)]
    return (
        slot_ids == body.slot_ids
        and row.first_date == body.first_date
        and rules.wall_time(swims[0].starts_at, zone) == body.start_time
        and rules.wall_time(swims[0].ends_at, zone) == body.end_time
    )


def replace_parts(
    session: Session, swim: ScheduledSwim, slot_ids: list[int], groups: dict[int, UUID | None]
) -> None:
    """Replace the sessions a swim covers. The swim keeps its id."""
    for part in store.parts_of(session, swim.id):
        session.delete(part)
    session.flush()
    _add_parts(session, swim, slot_ids, groups)


def split_running(
    session: Session, swim: ScheduledSwim, now: datetime
) -> tuple[list[tuple[ScheduledSwimPart, SwimSlot]], list[tuple[ScheduledSwimPart, SwimSlot]]]:
    view = _describe(session, swim, now)
    if view is None:
        return [], []
    return (
        [(item.part, item.slot) for item in view.running],
        [(item.part, item.slot) for item in view.dropped],
    )


def _describe(session: Session, row: ScheduledSwim, now: datetime) -> _SwimView | None:
    parts = store.parts_of(session, row.id)
    if not parts:
        return None
    zone = _zone()
    views: list[_PartView] = []
    checked = now
    for part in parts:
        slot = store.get_slot(session, part.slot_id)
        if slot is None:
            continue
        period = store.get_period(session, slot.period_id)
        pool = store.get_pool(session, period.pool_id) if period is not None else None
        state = "removed"
        message = slot.notice
        if pool is not None and pool.id is not None and period is not None:
            facts = schedule_of(pool, load_catalog(session, pool.id))
            checked = facts.last_verified_at
            state = occurrence_or_removed(slot, facts, row.on_date, now, zone)
            if state == "pool_closed":
                message = facts.closure_notice
        views.append(_PartView(part, slot, state, message))
    if not views:
        return None
    overall = rules.overall_state([item.state for item in views])
    if (
        overall != "shortened"
        and row.series_id is not None
        and any(item.state in {"on", "partial_closure", "changed"} for item in views)
    ):
        covered = {item.part.slot_id for item in views}
        series_slots = {part.slot_id for part in store.series_parts(session, row.series_id)}
        if series_slots - covered:
            overall = "shortened"
    return _SwimView(overall, views, checked)


def _check_parts(loaded, day, starts_at, ends_at, now, zone) -> None:
    facts = [fact for _slot, _period, _facts, fact in loaded]
    pools = [period.pool_id for _slot, period, _facts, _fact in loaded]
    if rules.parts_not_joined(facts, pools):
        raise APIError(422, "parts_not_joined", "Those sessions can't be one swim.")
    if len(loaded) == 1:
        _slot, period, pool_facts, fact = loaded[0]
        _refuse(
            fact, pool_facts, period.valid_from, period.valid_until, starts_at, ends_at, now, zone
        )
        return
    for _slot, period, pool_facts, fact in loaded:
        code = rules.session_refusal(
            fact,
            pool_facts,
            valid_from=period.valid_from,
            valid_until=period.valid_until,
            day=day,
            now=now,
            zone=zone,
        )
        if code is not None:
            raise APIError(422, code, _DETAIL[code])
    if as_utc(starts_at) <= as_utc(now):
        raise APIError(422, "starts_in_past", _DETAIL["starts_in_past"])
    if rules.on_date(starts_at, zone) != rules.on_date(ends_at, zone):
        _outside()
    if rules.span_outside(facts[0], facts[-1], day, starts_at, ends_at, zone):
        _outside()


def _check_span(loaded, day, start_time, end_time, zone) -> None:
    facts = [fact for _slot, _period, _facts, fact in loaded]
    pools = [period.pool_id for _slot, period, _facts, _fact in loaded]
    if rules.parts_not_joined(facts, pools):
        raise APIError(422, "parts_not_joined", "Those sessions can't be one swim.")
    starts_at, ends_at = _on_day(facts[0], day, start_time, end_time, zone)
    if rules.span_outside(facts[0], facts[-1], day, starts_at, ends_at, zone):
        _outside()


def _days_by_slot(loaded, first: date, now: datetime, zone: ZoneInfo) -> dict[int, set[date]]:
    found: dict[int, set] = {}
    for slot, period, facts, fact in loaded:
        days = rules.series_days(
            fact,
            facts,
            first=first,
            valid_until=period.valid_until,
            now=now,
            zone=zone,
        )
        found[slot.id or 0] = set(days)
    return found


def _add_parts(
    session: Session,
    swim: ScheduledSwim,
    slot_ids: list[int],
    groups: dict[int, UUID | None] | None = None,
) -> None:
    for position, slot_id in enumerate(slot_ids, start=1):
        session.add(
            ScheduledSwimPart(
                scheduled_swim_id=swim.id,
                position=position,
                slot_id=slot_id,
                profile_id=swim.profile_id,
                on_date=swim.on_date,
                group_id=None if groups is None else groups.get(slot_id),
            )
        )
    session.flush()


def _note_shortened(session, swim: ScheduledSwim, running, dropped, now, zone) -> None:
    if not dropped or store.shortened_notice(session, swim.id) is not None:
        return

    def edge(slot: SlotFact) -> dict[str, object]:
        start, end = _window(slot, swim.on_date, zone)
        return {
            "slot_id": slot.id,
            "starts_at": as_utc(start).isoformat(),
            "ends_at": as_utc(end).isoformat(),
        }

    clock = dropped[0].start_time.strftime("%I:%M %p").lstrip("0")
    clock = clock.replace("AM", "am").replace("PM", "pm")
    label = f"{swim.on_date.strftime('%b')} {swim.on_date.day}"
    session.add(
        Notification(
            id=uuid4(),
            profile_id=swim.profile_id,
            kind="swim_shortened",
            swim_id=swim.id,
            on_date=swim.on_date,
            message=f"Your swim on {label} is shorter: the {clock} session doesn't run.",
            data={
                "running": [edge(slot) for slot in running],
                "dropped": [edge(slot) for slot in dropped],
            },
            created_at=now,
            resolved_at=now,
        )
    )


def _pool_of(session: Session, slot_id: int):
    slot = store.get_slot(session, slot_id)
    if slot is None:
        return None
    period = store.get_period(session, slot.period_id)
    if period is None:
        return None
    return store.get_pool(session, period.pool_id)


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
        lanes=slot.lanes.value,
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
