from datetime import datetime
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.models._columns import utc_now

_EMPTY_WORKOUT = """'{"version": 1, "items": []}'"""


class SwimSessionBase(SQLModel):
    profile_id: UUID = Field(
        foreign_key="profile.id", sa_type=sa.Uuid(as_uuid=True), ondelete="CASCADE", index=True
    )
    # Date and start time. Not in the future (checked by the API).
    started_at: datetime
    # A catalog pool, or the free-text name of a pool not in the list, or neither.
    pool_id: int | None = Field(
        default=None,
        foreign_key="pool.id",
        sa_type=sa.BigInteger,
        ondelete="RESTRICT",
        index=True,
    )
    other_pool_name: str | None = Field(default=None, sa_type=sa.Text)
    pool_length_meters: int = Field(default=25, sa_type=sa.SmallInteger)
    notes: str | None = Field(default=None, sa_type=sa.Text)
    # Pre-filled from Apple Health (Phase 2). Only the import route sets this true.
    is_health_kit: bool = False
    # HealthKit's id for the workout an Apple Health swim came from. Unique per profile, so
    # one workout is never imported twice. Only the import route sets it.
    healthkit_uuid: UUID | None = Field(default=None, sa_type=sa.Uuid(as_uuid=True))
    # The whole workout. Empty is version 1 with no items, never null.
    workout: dict[str, Any] = Field(
        default_factory=lambda: {"version": 1, "items": []},
        sa_type=JSONB,
        sa_column_kwargs={"server_default": sa.text(_EMPTY_WORKOUT)},
    )
    # Computed from the workout on every save. The client cannot send them.
    total_meters: int = Field(default=0, sa_column_kwargs={"server_default": sa.text("0")})
    total_seconds: int = Field(default=0, sa_column_kwargs={"server_default": sa.text("0")})


class SwimSession(SwimSessionBase, table=True):
    """One logged swim. The id is a UUID the app creates.

    The workout is one JSON document. Totals are columns the backend writes from it.
    """

    __tablename__ = "swim_session"
    __table_args__ = (
        sa.CheckConstraint(
            "pool_id IS NULL OR other_pool_name IS NULL", name="ck_swim_session_one_pool"
        ),
        sa.CheckConstraint("pool_length_meters > 0", name="ck_swim_session_pool_length"),
        sa.CheckConstraint("total_meters >= 0", name="ck_swim_session_meters"),
        sa.CheckConstraint("total_seconds >= 0", name="ck_swim_session_seconds"),
        sa.UniqueConstraint("profile_id", "id", name="uq_swim_session_profile"),
        # A log can complete only the owner's planned swim. Null scheduled_swim_id is
        # allowed (the foreign key is not checked when a column is null). NO ACTION, not
        # RESTRICT: deleting a profile cascades to both tables in one statement, and
        # RESTRICT would refuse it if the planned swim went first. A direct delete of a
        # logged planned swim is still refused; the API clears the link first.
        sa.UniqueConstraint("scheduled_swim_id", name="uq_swim_session_scheduled_swim"),
        sa.UniqueConstraint(
            "profile_id", "healthkit_uuid", name="uq_swim_session_profile_healthkit"
        ),
        sa.ForeignKeyConstraint(
            ["profile_id", "scheduled_swim_id"],
            ["scheduled_swim.profile_id", "scheduled_swim.id"],
            name="fk_swim_session_scheduled_swim_same_user",
        ),
        sa.Index("ix_swim_session_profile_started", "profile_id", sa.desc("started_at")),
        # The leaderboards add up Apple Health swims by week, across every profile.
        sa.Index(
            "ix_swim_session_health_started",
            "started_at",
            postgresql_where=sa.text("is_health_kit"),
            sqlite_where=sa.text("is_health_kit"),
        ),
    )

    id: UUID = Field(primary_key=True, sa_type=sa.Uuid(as_uuid=True))
    scheduled_swim_id: UUID | None = Field(default=None, sa_type=sa.Uuid(as_uuid=True))
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now, sa_column_kwargs={"onupdate": utc_now})


class SwimSessionPublic(SwimSessionBase):
    id: UUID
    scheduled_swim_id: UUID | None
    created_at: datetime
    updated_at: datetime
