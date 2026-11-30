"""Catalog reads. Takes a session, does not commit; the request does."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlmodel import Session

from app.core.config import get_settings
from app.core.errors import APIError, FieldError
from app.core.limits import POOL_DETAIL_DAYS
from app.models.pool.pool import Pool
from app.models.pool.wire import (
    ClosureOut,
    PoolDetailOut,
    PoolNoteOut,
    PoolOut,
    PoolTypeOut,
    RegionOut,
)
from app.pools import store
from app.pools.schedule import build_days, detail_hours, detail_periods, plannable_dates
from app.pools.store import Catalog


def catalog_now() -> datetime:
    """The clock the routes use. Tests override this instead of patching datetime."""
    return datetime.now(ZoneInfo(get_settings().catalog_timezone))


def list_pools(session: Session, *, days: int, now: datetime) -> list[PoolOut]:
    zone = _zone()
    today = now.astimezone(zone).date()
    catalog = store.load(session)
    return [
        _pool_out(pool, catalog, today=today, days=days, now=now, zone=zone)
        for pool in catalog.pools
    ]


def get_pool(session: Session, pool_id: int, *, now: datetime) -> PoolDetailOut:
    zone = _zone()
    today = now.astimezone(zone).date()
    catalog = store.load(session, pool_id)
    if not catalog.pools or catalog.pools[0].id is None:
        raise APIError(404, "not_found", "Pool not found.")
    pool = catalog.pools[0]
    facts = store.schedule_of(pool, catalog)
    base = _pool_out(pool, catalog, today=today, days=POOL_DETAIL_DAYS, now=now, zone=zone)
    assert pool.id is not None
    return PoolDetailOut(
        **base.model_dump(),
        opening_hours=detail_hours(facts, start=today, days=POOL_DETAIL_DAYS),
        periods=detail_periods(facts, start=today, days=POOL_DETAIL_DAYS),
        notes=[
            PoolNoteOut(
                id=note.id,
                kind=note.kind,
                text=note.text,
                language=note.language,
                possibly_stale=note.possibly_stale,
                needs_review=note.needs_review,
            )
            for note in catalog.notes.get(pool.id, [])
            if note.id is not None
        ],
        upcoming=[],
    )


def slot_dates(
    session: Session, pool_id: int, slot_id: int, *, start: date, end: date, now: datetime
) -> list[date]:
    catalog = store.load(session, pool_id)
    if not catalog.pools or catalog.pools[0].id is None:
        raise APIError(404, "not_found", "Pool not found.")
    pool = catalog.pools[0]
    assert pool.id is not None
    found = store.slot_period(catalog, pool.id, slot_id)
    if found is None:
        raise APIError(404, "not_found", "Slot not found.")
    slot, period = found
    if start > end:
        raise APIError(
            422,
            "validation_error",
            "from is after to.",
            fields=[FieldError(path="from", message="from is after to.")],
        )
    outside: list[FieldError] = []
    if start < period.valid_from:
        outside.append(FieldError(path="from", message="from is before this period starts."))
    if period.valid_until is not None and end > period.valid_until:
        outside.append(FieldError(path="to", message="to is after this period ends."))
    if outside:
        raise APIError(
            422,
            "validation_error",
            "The dates are outside this slot's period.",
            fields=outside,
        )
    zone = _zone()
    facts = store.schedule_of(pool, catalog)
    assert slot.id is not None
    slot_fact = next(
        item for period_fact in facts.periods for item in period_fact.slots if item.id == slot.id
    )
    return plannable_dates(slot_fact, facts, start=start, end=end, now=now, zone=zone)


def _pool_out(
    pool: Pool, catalog: Catalog, *, today: date, days: int, now: datetime, zone: ZoneInfo
) -> PoolOut:
    assert pool.id is not None
    region = catalog.regions[pool.region_id]
    pool_type = catalog.types[pool.pool_type_id]
    assert region.id is not None
    facts = store.schedule_of(pool, catalog)
    closure = None
    if pool.closure_notice is not None and pool.closure_source is not None:
        closure = ClosureOut(notice=pool.closure_notice, source=pool.closure_source)
    return PoolOut(
        id=pool.id,
        source_id=pool.source_id,
        name=pool.name,
        source_url=pool.source_url,
        region=RegionOut(id=region.id, code=region.code, name=region.name),
        pool_type=PoolTypeOut(code=pool_type.code, name=pool_type.name),
        street_address=pool.street_address,
        postal_code=pool.postal_code,
        latitude=pool.latitude,
        longitude=pool.longitude,
        phone=pool.phone,
        access=pool.access,
        fees_note=pool.fees_note,
        external_schedule_url=pool.external_schedule_url,
        closure=closure,
        last_verified_at=facts.last_verified_at,
        days=build_days(facts, start=today, count=days, now=now, zone=zone) if days else [],
    )


def _zone() -> ZoneInfo:
    return ZoneInfo(get_settings().catalog_timezone)
