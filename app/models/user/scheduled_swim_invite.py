from datetime import datetime
from enum import StrEnum
from uuid import UUID

import sqlalchemy as sa
from sqlmodel import Field, SQLModel

from app.models._columns import string_enum, utc_now


class InviteStatus(StrEnum):
    INVITED = "invited"
    ACCEPTED = "accepted"
    DECLINED = "declined"


class ScheduledSwimInviteBase(SQLModel):
    # The inviter's own swim: anyone in a group invites from their copy.
    scheduled_swim_id: UUID = Field(
        foreign_key="scheduled_swim.id",
        sa_type=sa.Uuid(as_uuid=True),
        ondelete="CASCADE",
        index=True,
    )
    # The connection to the invitee. Removing the connection removes its open invites.
    swim_buddy_id: UUID = Field(
        foreign_key="swim_buddy.id", sa_type=sa.Uuid(as_uuid=True), ondelete="CASCADE", index=True
    )
    status: InviteStatus = Field(default=InviteStatus.INVITED, sa_type=string_enum(InviteStatus))


class ScheduledSwimInvite(ScheduledSwimInviteBase, table=True):
    """An invite to one planned swim, sent over one Swim Buddy connection.

    The id is a UUID the backend creates. The invitee is the other profile on the
    connection. Accepting gives them their own scheduled_swim, or joins the one they
    had already planned.
    """

    __tablename__ = "scheduled_swim_invite"
    __table_args__ = (
        sa.UniqueConstraint(
            "scheduled_swim_id", "swim_buddy_id", name="uq_scheduled_swim_invite_swim_buddy"
        ),
    )

    id: UUID = Field(primary_key=True, sa_type=sa.Uuid(as_uuid=True))
    created_at: datetime = Field(default_factory=utc_now)
    responded_at: datetime | None = Field(default=None, sa_type=sa.DateTime(timezone=True))


class ScheduledSwimInvitePublic(ScheduledSwimInviteBase):
    id: UUID
    created_at: datetime
    responded_at: datetime | None
