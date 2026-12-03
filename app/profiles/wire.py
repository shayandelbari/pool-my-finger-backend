"""Profile shapes on the wire. The table model stays in app.models.user.profile."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.limits import USERNAME_MAX_LENGTH


class ProfileIn(BaseModel):
    """What the app sends to create a profile. The id and email come from the token."""

    username: str = Field(min_length=1, max_length=USERNAME_MAX_LENGTH)
    display_name: str | None = None
    timezone: str = Field(min_length=1)


class ProfilePatch(BaseModel):
    """A partial edit. Only fields the app sends are applied."""

    username: str | None = Field(default=None, min_length=1, max_length=USERNAME_MAX_LENGTH)
    display_name: str | None = None
    timezone: str | None = Field(default=None, min_length=1)
    on_leaderboards: bool | None = None
    on_public_leaderboard: bool | None = None


class ProfileOut(BaseModel):
    id: UUID
    username: str
    email: str | None
    display_name: str | None
    timezone: str
    created_at: datetime
    # Leaderboards (Phase 2): the two opt-ins.
    on_leaderboards: bool
    on_public_leaderboard: bool


class UsernameAvailability(BaseModel):
    available: bool
