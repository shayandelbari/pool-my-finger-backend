"""Swim Buddy shapes. Status is from the caller's side."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.limits import USERNAME_MAX_LENGTH


class BuddyView(StrEnum):
    PENDING_INCOMING = "pending_incoming"
    PENDING_OUTGOING = "pending_outgoing"
    ACCEPTED = "accepted"
    BLOCKED = "blocked"


class BuddyIn(BaseModel):
    username: str = Field(min_length=1, max_length=USERNAME_MAX_LENGTH)


class BuddyOut(BaseModel):
    id: UUID
    username: str
    display_name: str | None
    status: BuddyView
    since: datetime
