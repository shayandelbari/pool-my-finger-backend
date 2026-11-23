from datetime import date, datetime
from uuid import UUID

import sqlalchemy as sa
from sqlmodel import Field, SQLModel

from app.models._columns import utc_now


class ScheduledSwimSeriesBase(SQLModel):
    profile_id: UUID = Field(
        foreign_key="profile.id", sa_type=sa.Uuid(as_uuid=True), ondelete="CASCADE", index=True
    )
    # The weekly slot the swims repeat on. A slot a swim points at is never deleted.
    slot_id: int = Field(
        foreign_key="swim_slot.id", sa_type=sa.BigInteger, ondelete="RESTRICT", index=True
    )
    first_date: date
    # The last date it repeats on: the slot's period end when the swim was planned.
    # None when the period has no end date yet.
    last_date: date | None = None


class ScheduledSwimSeries(ScheduledSwimSeriesBase, table=True):
    """A weekly repeat ("Repeat weekly" in Plan a swim).

    Every date is its own `scheduled_swim` row pointing here, so one date can be paired,
    logged, moved or cancelled without touching the others. "Delete this and all future
    swims" deletes the series' rows from that date on.
    """

    __tablename__ = "scheduled_swim_series"

    id: int | None = Field(default=None, primary_key=True, sa_type=sa.BigInteger)
    created_at: datetime = Field(default_factory=utc_now)


class ScheduledSwimSeriesPublic(ScheduledSwimSeriesBase):
    id: int
    created_at: datetime
