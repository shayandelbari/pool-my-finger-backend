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

    The id is a UUID the app creates. Every date is its own scheduled_swim pointing
    here, so one date can be paired, logged, moved or deleted without the others.
    """

    __tablename__ = "scheduled_swim_series"
    __table_args__ = (
        # Lets a swim's (profile_id, series_id) reference a series of the same user.
        sa.UniqueConstraint("profile_id", "id", name="uq_scheduled_swim_series_profile"),
    )

    id: UUID = Field(primary_key=True, sa_type=sa.Uuid(as_uuid=True))
    created_at: datetime = Field(default_factory=utc_now)


class ScheduledSwimSeriesPublic(ScheduledSwimSeriesBase):
    id: UUID
    created_at: datetime
