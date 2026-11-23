from datetime import datetime
from enum import StrEnum
from uuid import UUID

import sqlalchemy as sa
from sqlmodel import Field, SQLModel

from app.models._columns import string_enum, utc_now


class ScheduledSwimStatus(StrEnum):
    """What the user did. The schedule status (cancelled by the City, slot removed, pool
    closed) is computed from the catalog and never stored."""

    PLANNED = "planned"
    CANCELLED = "cancelled"


class ScheduledSwimBase(SQLModel):
    profile_id: UUID = Field(
        foreign_key="profile.id", sa_type=sa.Uuid(as_uuid=True), ondelete="CASCADE", index=True
    )
    # The slot it was planned from. The pool comes from the slot; no slot field is copied.
    slot_id: int = Field(
        foreign_key="swim_slot.id", sa_type=sa.BigInteger, ondelete="RESTRICT", index=True
    )
    starts_at: datetime
    ends_at: datetime
    status: ScheduledSwimStatus = Field(
        default=ScheduledSwimStatus.PLANNED, sa_type=string_enum(ScheduledSwimStatus)
    )
    # Minutes before the start for the reminder: 15, 60 or 120. None means no reminder.
    reminder_minutes_before: int | None = Field(default=None, sa_type=sa.SmallInteger)
    google_event_id: str | None = Field(default=None, sa_type=sa.Text)
    # Set when this date is part of a weekly repeat.
    series_id: int | None = Field(
        default=None,
        foreign_key="scheduled_swim_series.id",
        sa_type=sa.BigInteger,
        ondelete="SET NULL",
        index=True,
    )


class ScheduledSwim(ScheduledSwimBase, table=True):
    """One planned swim on one date, owned by one profile (the in-app calendar).

    Buddies: each person has their own row. Accepting an invite creates the invitee's
    copy, with `invited_from_id` pointing at the swim the invite came from and
    `group_root_id` at the first organizer's swim, so everyone in the group can invite
    their own buddies and "swimming with" is every swim that shares the root.
    The organizer's own swim has `group_root_id` NULL.
    """

    __tablename__ = "scheduled_swim"
    __table_args__ = (
        sa.CheckConstraint("ends_at > starts_at", name="ck_scheduled_swim_ends_after_start"),
        sa.CheckConstraint(
            "reminder_minutes_before IS NULL OR reminder_minutes_before > 0",
            name="ck_scheduled_swim_reminder_positive",
        ),
    )

    id: int | None = Field(default=None, primary_key=True, sa_type=sa.BigInteger)
    invited_from_id: int | None = Field(
        default=None,
        foreign_key="scheduled_swim.id",
        sa_type=sa.BigInteger,
        ondelete="SET NULL",
        index=True,
    )
    group_root_id: int | None = Field(
        default=None,
        foreign_key="scheduled_swim.id",
        sa_type=sa.BigInteger,
        ondelete="SET NULL",
        index=True,
    )
    created_at: datetime = Field(default_factory=utc_now)


class ScheduledSwimPublic(ScheduledSwimBase):
    id: int
    invited_from_id: int | None
    group_root_id: int | None
    created_at: datetime
