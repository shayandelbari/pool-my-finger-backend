"""One session a planned swim covers. An ordinary swim has one part."""

from datetime import date
from uuid import UUID

import sqlalchemy as sa
from sqlmodel import Field, SQLModel


class ScheduledSwimPart(SQLModel, table=True):
    """A session (swim slot) inside one planned swim.

    The swim stores the overall times. A part stores which slot it is, in order, and
    the group for that session. profile_id and on_date are copies of the swim's, so
    the database can enforce one swim per user per session and keep a part from
    disagreeing with its swim.
    """

    __tablename__ = "scheduled_swim_part"
    __table_args__ = (
        sa.UniqueConstraint(
            "profile_id", "slot_id", "on_date", name="uq_scheduled_swim_part_profile_slot_date"
        ),
        sa.ForeignKeyConstraint(
            ["scheduled_swim_id", "profile_id", "on_date"],
            ["scheduled_swim.id", "scheduled_swim.profile_id", "scheduled_swim.on_date"],
            name="fk_scheduled_swim_part_swim",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("position >= 1", name="ck_scheduled_swim_part_position"),
    )

    scheduled_swim_id: UUID = Field(primary_key=True, sa_type=sa.Uuid(as_uuid=True))
    position: int = Field(primary_key=True, sa_type=sa.SmallInteger)
    slot_id: int = Field(
        foreign_key="swim_slot.id", sa_type=sa.BigInteger, ondelete="RESTRICT", index=True
    )
    profile_id: UUID = Field(sa_type=sa.Uuid(as_uuid=True))
    on_date: date
    group_id: UUID | None = Field(
        default=None,
        foreign_key="swim_group.id",
        sa_type=sa.Uuid(as_uuid=True),
        ondelete="SET NULL",
        index=True,
    )
