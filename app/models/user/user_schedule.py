from uuid import UUID

import sqlalchemy as sa
from sqlmodel import Field, SQLModel


class UserScheduleBase(SQLModel):
    profile_id: UUID = Field(
        foreign_key="profile.id",
        sa_type=sa.Uuid(as_uuid=True),
        unique=True,
        index=True,
        ondelete="CASCADE",
    )


class UserSchedule(UserScheduleBase, table=True):
    """The one schedule a profile owns.

    Created together with the profile, and deleted with it. It has no fields for
    the user to edit.
    """

    __tablename__ = "user_schedule"

    id: int | None = Field(default=None, primary_key=True, sa_type=sa.BigInteger)


class UserSchedulePublic(UserScheduleBase):
    id: int
