"""Writing one pool's page into the catalog tables the API serves.

The page is the truth, so a pool's hours and timetables are replaced, never merged row
by row: a period the city deleted can't linger. Callers wrap this in a savepoint, so the
app never sees a half-written pool.
"""

from datetime import datetime

from sqlalchemy import delete, update
from sqlmodel import Session, col, func, select

from app.models.pool import (
    Access,
    ClosureSource,
    OpeningHours,
    OpeningHoursImport,
    Pool,
    PoolImport,
    PoolType,
    Region,
    SlotSource,
    SwimPeriod,
    SwimPeriodImport,
    SwimSlot,
    SwimSlotImport,
)
from app.scraper.parsing import ParsedPool

# Used when a page's breadcrumb doesn't name its type.
TYPE_NAMES = {"PISI": "Indoor swimming pool", "PIEX": "Outdoor swimming pool"}


def pool_by_source_id(session: Session, source_id: str) -> Pool | None:
    return session.exec(select(Pool).where(Pool.source_id == source_id)).first()


def page_slot_count(session: Session, pool_id: int) -> int:
    """How many timetable slots the pool has that came from the page itself."""
    return session.exec(
        select(func.count())
        .select_from(SwimSlot)
        .join(SwimPeriod, col(SwimPeriod.id) == col(SwimSlot.period_id))
        .where(SwimPeriod.pool_id == pool_id, SwimSlot.source == SlotSource.PAGE)
    ).one()


def mark_verified(session: Session, source_id: str, snapshot_id: int, now: datetime) -> None:
    """The pool's page was just checked and still matches what the catalog holds."""
    session.exec(  # type: ignore[call-overload]
        update(Pool)
        .where(col(Pool.source_id) == source_id, col(Pool.source_snapshot_id) == snapshot_id)
        # Keep updated_at: verifying isn't changing.
        .values(last_verified_at=now, updated_at=col(Pool.updated_at))
    )


def write_pool(session: Session, parsed: ParsedPool, snapshot_id: int, now: datetime) -> Pool:
    """Create or update the pool from a validated page, replacing its hours and timetables."""
    assert parsed.region_code and parsed.pool_type_code  # guaranteed by validation
    region = _lookup(session, Region, parsed.region_code, parsed.region_name)
    pool_type = _lookup(
        session, PoolType, parsed.pool_type_code,
        parsed.pool_type_name or TYPE_NAMES.get(parsed.pool_type_code),
    )  # fmt: skip
    existing = pool_by_source_id(session, parsed.source_id)

    closures = [alert.sentence for alert in parsed.alerts if alert.is_closure]
    if closures:
        closure_notice, closure_source = " ".join(closures), ClosureSource.PAGE_ALERT
    elif existing is not None and existing.closure_source is ClosureSource.DESCRIPTION:
        # Found in the free text by the model: not this step's to remove.
        closure_notice, closure_source = existing.closure_notice, existing.closure_source
    else:
        closure_notice = closure_source = None

    data = PoolImport(
        source_id=parsed.source_id,
        source_snapshot_id=snapshot_id,
        source_url=parsed.source_url,
        name=parsed.name,
        region_id=region.id,
        pool_type_id=pool_type.id,
        street_address=parsed.street_address,
        postal_code=parsed.postal_code,
        latitude=parsed.latitude,
        longitude=parsed.longitude,
        phone=parsed.phone,
        image_url=parsed.image_url,
        # What only the free text says is kept as it is; the notes import owns it.
        access=existing.access if existing else Access.UNKNOWN,
        fees_note=existing.fees_note if existing else None,
        external_schedule_url=existing.external_schedule_url if existing else None,
        closure_notice=closure_notice,
        closure_source=closure_source,
        last_verified_at=now,
    )
    if existing is None:
        pool = Pool.model_validate(data)
    else:
        pool = existing.sqlmodel_update(data.model_dump())
    session.add(pool)
    session.flush()
    assert pool.id is not None

    _clear_schedule(session, pool.id)
    for hours in parsed.opening_hours:
        row = OpeningHoursImport(
            pool_id=pool.id, source_snapshot_id=snapshot_id, **hours.model_dump()
        )
        session.add(OpeningHours.model_validate(row))
    for parsed_period in parsed.periods:
        period = SwimPeriod.model_validate(
            SwimPeriodImport(
                pool_id=pool.id,
                source_snapshot_id=snapshot_id,
                **parsed_period.model_dump(exclude={"slots"}),
            )
        )
        session.add(period)
        session.flush()  # the slots need the period's id
        for slot in parsed_period.slots:
            row = SwimSlotImport(period_id=period.id, source=SlotSource.PAGE, **slot.model_dump())
            session.add(SwimSlot.model_validate(row))
    session.flush()
    return pool


def _clear_schedule(session: Session, pool_id: int) -> None:
    periods = select(SwimPeriod.id).where(SwimPeriod.pool_id == pool_id)
    session.exec(delete(SwimSlot).where(col(SwimSlot.period_id).in_(periods)))  # type: ignore[call-overload]
    session.exec(delete(SwimPeriod).where(col(SwimPeriod.pool_id) == pool_id))  # type: ignore[call-overload]
    session.exec(delete(OpeningHours).where(col(OpeningHours.pool_id) == pool_id))  # type: ignore[call-overload]


def _lookup[T: (Region, PoolType)](
    session: Session, model: type[T], code: str, name: str | None
) -> T:
    """The region or pool type with this code, created on first sight."""
    row = session.exec(select(model).where(model.code == code)).first()
    if row is None:
        row = model(code=code, name=name or code)
    elif name and row.name != name:
        row.name = name  # the city renamed it
    session.add(row)
    session.flush()
    return row
