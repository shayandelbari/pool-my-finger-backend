"""One session a weekly series repeats. An ordinary series has one part."""

from uuid import UUID

import sqlalchemy as sa
from sqlmodel import Field, SQLModel


class ScheduledSwimSeriesPart(SQLModel, table=True):
    """A session a weekly repeat covers, in order.

    profile_id is a copy of the series, so a part can only point at that user's series.
    """

    __tablename__ = "scheduled_swim_series_part"
    __table_args__ = (
        sa.UniqueConstraint("series_id", "slot_id", name="uq_scheduled_swim_series_part_slot"),
        sa.ForeignKeyConstraint(
            ["profile_id", "series_id"],
            ["scheduled_swim_series.profile_id", "scheduled_swim_series.id"],
            name="fk_scheduled_swim_series_part_series",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("position >= 1", name="ck_scheduled_swim_series_part_position"),
    )

    series_id: UUID = Field(primary_key=True, sa_type=sa.Uuid(as_uuid=True))
    position: int = Field(primary_key=True, sa_type=sa.SmallInteger)
    slot_id: int = Field(
        foreign_key="swim_slot.id", sa_type=sa.BigInteger, ondelete="RESTRICT", index=True
    )
    profile_id: UUID = Field(sa_type=sa.Uuid(as_uuid=True))
