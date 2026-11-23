from datetime import datetime
from enum import StrEnum

import sqlalchemy as sa
from sqlmodel import Field, SQLModel

from app.models._columns import string_enum, utc_now


class InviteStatus(StrEnum):
    INVITED = "invited"
    ACCEPTED = "accepted"
    DECLINED = "declined"


class ScheduledSwimInviteBase(SQLModel):
    # The inviter's own swim: anyone in a group invites from their copy.
    scheduled_swim_id: int = Field(
        foreign_key="scheduled_swim.id", sa_type=sa.BigInteger, ondelete="CASCADE", index=True
    )
    # The connection to the invitee. Only accepted buddies can be invited (checked by the
    # API); removing the connection removes its open invites.
    swim_buddy_id: int = Field(
        foreign_key="swim_buddy.id", sa_type=sa.BigInteger, ondelete="CASCADE", index=True
    )
    status: InviteStatus = Field(default=InviteStatus.INVITED, sa_type=string_enum(InviteStatus))


class ScheduledSwimInvite(ScheduledSwimInviteBase, table=True):
    """An invite to one planned swim, sent to one Swim Buddy.

    The invitee is the other profile on the connection. Accepting gives them their own
    `scheduled_swim`. Any number of buddies can be invited; the app may set a limit.
    """

    __tablename__ = "scheduled_swim_invite"
    __table_args__ = (
        sa.UniqueConstraint(
            "scheduled_swim_id", "swim_buddy_id", name="uq_scheduled_swim_invite_swim_buddy"
        ),
    )

    id: int | None = Field(default=None, primary_key=True, sa_type=sa.BigInteger)
    created_at: datetime = Field(default_factory=utc_now)
    responded_at: datetime | None = Field(default=None, sa_type=sa.DateTime(timezone=True))


class ScheduledSwimInvitePublic(ScheduledSwimInviteBase):
    id: int
    created_at: datetime
    responded_at: datetime | None
