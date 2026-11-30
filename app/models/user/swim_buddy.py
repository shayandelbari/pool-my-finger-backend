from datetime import datetime
from enum import StrEnum
from uuid import UUID

import sqlalchemy as sa
from sqlmodel import Field, SQLModel

from app.models._columns import string_enum, utc_now


class BuddyStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    BLOCKED = "blocked"


class SwimBuddyBase(SQLModel):
    # The two people, stored in a fixed order so a new request cannot swap who is who.
    user_low_id: UUID = Field(sa_type=sa.Uuid(as_uuid=True))
    user_high_id: UUID = Field(sa_type=sa.Uuid(as_uuid=True))
    # Which of the two sent the request that this row currently shows.
    requested_by: UUID = Field(sa_type=sa.Uuid(as_uuid=True))
    # Which of the two blocked the other. None unless status is blocked.
    blocked_by: UUID | None = Field(default=None, sa_type=sa.Uuid(as_uuid=True))
    status: BuddyStatus = Field(default=BuddyStatus.PENDING, sa_type=string_enum(BuddyStatus))


class SwimBuddy(SwimBuddyBase, table=True):
    """A Swim Buddy connection between two profiles (the iOS app's `SwimBuddy`).

    One row per pair, in a fixed order (`user_low_id` < `user_high_id`). A declined
    request is kept, and `declined_count` lets the API limit how often someone can ask
    again. The daily request limit counts rows by `requested_by` and `requested_at`.
    """

    __tablename__ = "swim_buddy"
    __table_args__ = (
        sa.CheckConstraint("user_low_id < user_high_id", name="ck_swim_buddy_ordered_pair"),
        sa.UniqueConstraint("user_low_id", "user_high_id", name="uq_swim_buddy_pair"),
        sa.CheckConstraint(
            "requested_by = user_low_id OR requested_by = user_high_id",
            name="ck_swim_buddy_requested_by_pair",
        ),
        sa.CheckConstraint(
            "blocked_by IS NULL OR blocked_by = user_low_id OR blocked_by = user_high_id",
            name="ck_swim_buddy_blocked_by_pair",
        ),
        sa.ForeignKeyConstraint(["user_low_id"], ["profile.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_high_id"], ["profile.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requested_by"], ["profile.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["blocked_by"], ["profile.id"], ondelete="CASCADE"),
    )

    id: UUID = Field(primary_key=True, sa_type=sa.Uuid(as_uuid=True))
    # How many times a request between this pair has been declined.
    declined_count: int = Field(default=0, sa_type=sa.SmallInteger)
    created_at: datetime = Field(default_factory=utc_now)
    # When the latest request was sent (the first one, or a new one after a decline).
    requested_at: datetime = Field(default_factory=utc_now)
    # When the latest request was accepted, declined or blocked.
    responded_at: datetime | None = Field(default=None, sa_type=sa.DateTime(timezone=True))


class SwimBuddyPublic(SwimBuddyBase):
    id: UUID
    declined_count: int
    created_at: datetime
    requested_at: datetime
    responded_at: datetime | None
