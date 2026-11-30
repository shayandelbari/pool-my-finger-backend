from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

import sqlalchemy as sa
from sqlmodel import Field, SQLModel

from app.models._columns import string_enum, utc_now


class CalendarState(StrEnum):
    """Whether this swim's Google event matches the swim. The City's status is computed."""

    NONE = "none"
    PENDING = "pending"
    SYNCED = "synced"
    REMOVED_BY_USER = "removed_by_user"
    MOVED_BY_USER = "moved_by_user"


class ScheduledSwimBase(SQLModel):
    profile_id: UUID = Field(
        foreign_key="profile.id", sa_type=sa.Uuid(as_uuid=True), ondelete="CASCADE", index=True
    )
    # The slot it was planned from. The pool comes from the slot; no slot field is copied.
    slot_id: int = Field(
        foreign_key="swim_slot.id", sa_type=sa.BigInteger, ondelete="RESTRICT", index=True
    )
    # The Montréal calendar date of the session. One swim per user per slot per date.
    on_date: date
    starts_at: datetime
    ends_at: datetime
    google_event_id: str | None = Field(default=None, sa_type=sa.Text)
    calendar_state: CalendarState = Field(
        default=CalendarState.NONE, sa_type=string_enum(CalendarState)
    )


class ScheduledSwim(ScheduledSwimBase, table=True):
    """One planned swim on one date, owned by one profile.

    Cancelling deletes the row. Each person in a group has their own row, pointing at
    the same swim_group. invited_from_id is the swim the invite came from.
    """

    __tablename__ = "scheduled_swim"
    __table_args__ = (
        sa.CheckConstraint("ends_at > starts_at", name="ck_scheduled_swim_ends_after_start"),
        sa.UniqueConstraint(
            "profile_id", "slot_id", "on_date", name="uq_scheduled_swim_profile_slot_date"
        ),
        # Lets a log's (profile_id, scheduled_swim_id) reference this user's swim.
        sa.UniqueConstraint("profile_id", "id", name="uq_scheduled_swim_profile"),
        sa.ForeignKeyConstraint(
            ["profile_id", "series_id"],
            ["scheduled_swim_series.profile_id", "scheduled_swim_series.id"],
            name="fk_scheduled_swim_series_same_user",
            # NO ACTION, not RESTRICT, so deleting a profile can cascade to both tables.
        ),
        sa.Index("ix_scheduled_swim_profile_starts", "profile_id", "starts_at"),
    )

    id: UUID = Field(primary_key=True, sa_type=sa.Uuid(as_uuid=True))
    series_id: UUID | None = Field(default=None, sa_type=sa.Uuid(as_uuid=True), index=True)
    invited_from_id: UUID | None = Field(
        default=None,
        foreign_key="scheduled_swim.id",
        sa_type=sa.Uuid(as_uuid=True),
        ondelete="SET NULL",
        index=True,
    )
    group_id: UUID | None = Field(
        default=None,
        foreign_key="swim_group.id",
        sa_type=sa.Uuid(as_uuid=True),
        ondelete="SET NULL",
        index=True,
    )
    created_at: datetime = Field(default_factory=utc_now)


class ScheduledSwimPublic(ScheduledSwimBase):
    id: UUID
    series_id: UUID | None
    invited_from_id: UUID | None
    group_id: UUID | None
    created_at: datetime
