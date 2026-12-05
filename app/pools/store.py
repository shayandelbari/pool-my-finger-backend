"""Read the catalog tables. Nothing here writes, and nothing here decides a day."""

from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlmodel import Session, col, select

from app.models.pool.opening_hours import OpeningHours
from app.models.pool.pool import Pool
from app.models.pool.pool_note import PoolNote
from app.models.pool.pool_type import PoolType
from app.models.pool.region import Region
from app.models.pool.swim_period import SwimPeriod
from app.models.pool.swim_slot import SwimSlot
from app.pools.schedule import HoursFact, NoteFact, PeriodFact, PoolSchedule, SlotFact


@dataclass
class Catalog:
    pools: list[Pool] = field(default_factory=list)
    regions: dict[int, Region] = field(default_factory=dict)
    types: dict[int, PoolType] = field(default_factory=dict)
    periods: dict[int, list[SwimPeriod]] = field(default_factory=dict)
    slots: dict[int, list[SwimSlot]] = field(default_factory=dict)
    hours: dict[int, list[OpeningHours]] = field(default_factory=dict)
    notes: dict[int, list[PoolNote]] = field(default_factory=dict)


def load(session: Session, pool_id: int | None = None) -> Catalog:
    """Current rows for every pool, or for one pool. Removed periods and slots are left out."""
    query = select(Pool).order_by(Pool.name, Pool.id)
    if pool_id is not None:
        query = query.where(Pool.id == pool_id)
    pools = list(session.exec(query).all())
    catalog = Catalog(pools=pools)
    pool_ids = [pool.id for pool in pools if pool.id is not None]
    if not pool_ids:
        return catalog

    catalog.regions = {
        region.id: region
        for region in session.exec(
            select(Region).where(col(Region.id).in_({pool.region_id for pool in pools}))
        ).all()
        if region.id is not None
    }
    catalog.types = {
        pool_type.id: pool_type
        for pool_type in session.exec(
            select(PoolType).where(col(PoolType.id).in_({pool.pool_type_id for pool in pools}))
        ).all()
        if pool_type.id is not None
    }

    periods = list(
        session.exec(
            select(SwimPeriod).where(
                col(SwimPeriod.pool_id).in_(pool_ids), col(SwimPeriod.removed_at).is_(None)
            )
        ).all()
    )
    for period in periods:
        catalog.periods.setdefault(period.pool_id, []).append(period)
    period_ids = [period.id for period in periods if period.id is not None]
    if period_ids:
        for slot in session.exec(
            select(SwimSlot).where(
                col(SwimSlot.period_id).in_(period_ids), col(SwimSlot.removed_at).is_(None)
            )
        ).all():
            catalog.slots.setdefault(slot.period_id, []).append(slot)

    for hours in session.exec(
        select(OpeningHours).where(col(OpeningHours.pool_id).in_(pool_ids))
    ).all():
        catalog.hours.setdefault(hours.pool_id, []).append(hours)
    for note in session.exec(
        select(PoolNote).where(col(PoolNote.pool_id).in_(pool_ids)).order_by(PoolNote.id)
    ).all():
        catalog.notes.setdefault(note.pool_id, []).append(note)
    return catalog


def schedule_of(pool: Pool, catalog: Catalog) -> PoolSchedule:
    periods: list[PeriodFact] = []
    for period in catalog.periods.get(pool.id or -1, []):
        if period.id is None:
            continue
        slots = tuple(
            _slot(slot) for slot in catalog.slots.get(period.id, []) if slot.id is not None
        )
        periods.append(
            PeriodFact(
                id=period.id,
                activity=period.activity,
                label=period.label,
                valid_from=period.valid_from,
                valid_until=period.valid_until,
                slots=slots,
                removed_at=period.removed_at,
            )
        )
    hours = tuple(
        HoursFact(
            weekday=item.weekday.value if item.weekday is not None else None,
            opens=item.opens,
            closes=item.closes,
            valid_from=item.valid_from,
            valid_until=item.valid_until,
            is_closed=item.is_closed,
        )
        for item in catalog.hours.get(pool.id or -1, [])
    )
    notes = tuple(
        NoteFact(
            id=note.id,
            kind=note.kind.value,
            text=note.text,
            language=note.language,
            possibly_stale=note.possibly_stale,
            needs_review=note.needs_review,
        )
        for note in catalog.notes.get(pool.id or -1, [])
        if note.id is not None
    )
    return PoolSchedule(
        closure_notice=pool.closure_notice,
        closure_source=pool.closure_source.value if pool.closure_source is not None else None,
        last_verified_at=_aware(pool.last_verified_at),
        periods=tuple(periods),
        opening_hours=hours,
        notes=notes,
    )


def slot_period(catalog: Catalog, pool_id: int, slot_id: int) -> tuple[SwimSlot, SwimPeriod] | None:
    for period in catalog.periods.get(pool_id, []):
        for slot in catalog.slots.get(period.id or -1, []):
            if slot.id == slot_id:
                return slot, period
    return None


def _slot(slot: SwimSlot) -> SlotFact:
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


def _aware(moment: datetime) -> datetime:
    # SQLite gives back a naive datetime. The column is timestamptz, so the value is UTC.
    if moment.tzinfo is None:
        return moment.replace(tzinfo=UTC)
    return moment
