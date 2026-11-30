"""Invite shapes. `from` is the person who sent it."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.user.scheduled_swim_invite import InviteStatus


class InviteIn(BaseModel):
    swim_buddy_ids: list[UUID]


class InviteSwim(BaseModel):
    pool_name: str
    starts_at: datetime
    ends_at: datetime


class InviteFrom(BaseModel):
    username: str
    display_name: str | None


class InviteOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: UUID
    swim: InviteSwim
    sender: InviteFrom = Field(alias="from")
    status: InviteStatus
    created_at: datetime
