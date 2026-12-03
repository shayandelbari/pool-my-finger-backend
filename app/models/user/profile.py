from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from sqlmodel import Field, SQLModel

from app.models._columns import utc_now


class ProfileBase(SQLModel):
    # Unique ignoring case: see the index in Profile.__table_args__.
    username: str = Field(sa_type=sa.Text)
    # Optional: the app shows the username when there is none.
    display_name: str | None = Field(default=None, sa_type=sa.Text)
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

    id is the Supabase Auth user id. Deleting the auth user deletes the profile.
    The migration references auth.users; it does not create that schema.
    """

    __tablename__ = "profile"
    __table_args__ = (
        # "Ada" and "ada" are the same username: Swim Buddies add each other by exact
        # username, typed in any case.
        sa.Index("uq_profile_username_lower", sa.text("lower(username)"), unique=True),
        sa.ForeignKeyConstraint(
            ["id"], ["auth.users.id"], ondelete="CASCADE", name="fk_profile_auth_user"
        ),
    )

    id: UUID = Field(primary_key=True, sa_type=sa.Uuid(as_uuid=True))
    created_at: datetime = Field(default_factory=utc_now)
    # Leaderboards (Phase 2): two separate opt-ins, both off until the user turns them on.
    on_leaderboards: bool = Field(
        default=False, sa_column_kwargs={"server_default": sa.text("false")}
    )
    on_public_leaderboard: bool = Field(
        default=False, sa_column_kwargs={"server_default": sa.text("false")}
    )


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
    home_region_id: int | None = None
    timezone: str | None = None
