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
    # The Montréal calendar date. The sessions it covers live on scheduled_swim_part.
    on_date: date
    starts_at: datetime
    ends_at: datetime
    google_event_id: str | None = Field(default=None, sa_type=sa.Text)
    calendar_state: CalendarState = Field(
        default=CalendarState.NONE, sa_type=string_enum(CalendarState)
    )


class ScheduledSwim(ScheduledSwimBase, table=True):
    """One planned swim on one date, owned by one profile.

    Cancelling deletes the row. The sessions it covers are scheduled_swim_part rows.
    invited_from_id is the swim the invite came from. Groups live on the parts.
    """

    __tablename__ = "scheduled_swim"
    __table_args__ = (
        sa.CheckConstraint("ends_at > starts_at", name="ck_scheduled_swim_ends_after_start"),
        # Lets a log's (profile_id, scheduled_swim_id) reference this user's swim.
        sa.UniqueConstraint("profile_id", "id", name="uq_scheduled_swim_profile"),
        # Lets a part's (swim, profile, date) reference this row and no other.
        sa.UniqueConstraint("id", "profile_id", "on_date", name="uq_scheduled_swim_identity"),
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
    created_at: datetime = Field(default_factory=utc_now)


class ScheduledSwimPublic(ScheduledSwimBase):
    id: UUID
    series_id: UUID | None
    invited_from_id: UUID | None
    created_at: datetime
