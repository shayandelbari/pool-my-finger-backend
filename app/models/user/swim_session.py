from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from sqlmodel import Field, SQLModel

from app.models._columns import utc_now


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
    # Pre-filled from Apple Health (Phase 2). Only the strokes, pool and notes of such a
    # swim may change (enforced by the API).
    is_health_kit: bool = False
    # The planned swim this log completes; a planned swim is logged at most once.
    scheduled_swim_id: int | None = Field(
        default=None,
        foreign_key="scheduled_swim.id",
        sa_type=sa.BigInteger,
        ondelete="SET NULL",
        unique=True,
    )


class SwimSession(SwimSessionBase, table=True):
    """One logged swim (the iOS app's `SwimSession`).

    The id is a UUID the app creates, so a swim logged offline keeps its id and a retried
    save doesn't make a copy. The workout is `swim_exercise` and `swim_set` rows in one
    order (`position`); totals are computed from it, never stored.
    """

    __tablename__ = "swim_session"
    __table_args__ = (
        sa.CheckConstraint(
            "pool_id IS NULL OR other_pool_name IS NULL", name="ck_swim_session_one_pool"
        ),
        sa.CheckConstraint("pool_length_meters > 0", name="ck_swim_session_pool_length"),
    )

    id: UUID = Field(primary_key=True, sa_type=sa.Uuid(as_uuid=True))
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class SwimSessionPublic(SwimSessionBase):
    id: UUID
    created_at: datetime
    updated_at: datetime
