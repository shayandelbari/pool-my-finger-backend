from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from sqlmodel import Field, SQLModel

from app.models._columns import utc_now


class ProfileBase(SQLModel):
    username: str = Field(sa_type=sa.Text, unique=True, index=True)
    display_name: str = Field(sa_type=sa.Text)
    avatar_url: str = Field(sa_type=sa.Text)
    home_region_id: int | None = Field(
        default=None,
        foreign_key="region.id",
        sa_type=sa.BigInteger,
        ondelete="RESTRICT",
        index=True,
    )
    timezone: str = Field(sa_type=sa.Text)


class Profile(ProfileBase, table=True):
    """The person using Pool My Finger.

    id is the Supabase Auth user id. There is no foreign key into auth.users:
    that schema belongs to Supabase, and these migrations do not own it.
    """

    __tablename__ = "profile"

    id: UUID = Field(primary_key=True, sa_type=sa.Uuid(as_uuid=True))
    created_at: datetime = Field(default_factory=utc_now)


class ProfilePublic(ProfileBase):
    id: UUID
    created_at: datetime


class ProfileCreate(ProfileBase):
    """Fields the client sends to create a profile.

    The id is the Supabase Auth user id. The API sets it; the client does not.
    """


class ProfileUpdate(SQLModel):
    """A partial profile edit. Only fields the client sends are applied."""

    username: str | None = None
    display_name: str | None = None
    avatar_url: str | None = None
    home_region_id: int | None = None
    timezone: str | None = None
