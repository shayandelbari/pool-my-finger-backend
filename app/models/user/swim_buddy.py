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
    # Who sent the latest request, and who it was sent to. A new request after a decline
    # (or from the person who blocked) reuses the row and may swap the two.
    requester_id: UUID = Field(
        foreign_key="profile.id", sa_type=sa.Uuid(as_uuid=True), ondelete="CASCADE", index=True
    )
    addressee_id: UUID = Field(
        foreign_key="profile.id", sa_type=sa.Uuid(as_uuid=True), ondelete="CASCADE", index=True
    )
    status: BuddyStatus = Field(default=BuddyStatus.PENDING, sa_type=string_enum(BuddyStatus))


class SwimBuddy(SwimBuddyBase, table=True):
    """A Swim Buddy connection between two profiles (the iOS app's `SwimBuddy`).

    One row per pair of profiles, whichever of them asked: the migration adds a unique
    index on (least(requester_id, addressee_id), greatest(requester_id, addressee_id)).
    It isn't declared here because SQLite, which the tests use, has no least/greatest.
    A declined request is kept, and `declined_count` lets the API limit how often someone
    can ask again. The daily request limit counts rows by `requester_id` and
    `requested_at`, so it needs no column.
    """

    __tablename__ = "swim_buddy"
    __table_args__ = (
        sa.CheckConstraint("requester_id <> addressee_id", name="ck_swim_buddy_not_self"),
    )

    id: int | None = Field(default=None, primary_key=True, sa_type=sa.BigInteger)
    # How many times the addressee has declined this pair's requests.
    declined_count: int = Field(default=0, sa_type=sa.SmallInteger)
    created_at: datetime = Field(default_factory=utc_now)
    # When the latest request was sent (the first one, or a new one after a decline).
    requested_at: datetime = Field(default_factory=utc_now)
    # When the addressee accepted, declined or blocked the latest request.
    responded_at: datetime | None = Field(default=None, sa_type=sa.DateTime(timezone=True))


class SwimBuddyPublic(SwimBuddyBase):
    id: int
    declined_count: int
    created_at: datetime
    requested_at: datetime
    responded_at: datetime | None
