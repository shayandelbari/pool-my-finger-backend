from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.models._columns import string_enum, utc_now


class CalendarStatus(StrEnum):
    ACTIVE = "active"
    NEEDS_RECONNECT = "needs_reconnect"


class CalendarConnection(SQLModel, table=True):
    """The one Google Calendar connection for a profile.

    profile_id is the primary key: reconnecting replaces this row. The refresh token
    is stored encrypted. Access tokens are not stored.
    """

    __tablename__ = "calendar_connection"

    profile_id: UUID = Field(
        primary_key=True,
        foreign_key="profile.id",
        sa_type=sa.Uuid(as_uuid=True),
        ondelete="CASCADE",
    )
    google_account_email: str = Field(sa_type=sa.Text)
    google_subject: str = Field(sa_type=sa.Text)
    calendar_id: str = Field(sa_type=sa.Text)
    refresh_token_encrypted: str = Field(sa_type=sa.Text)
    granted_scopes: list[Any] = Field(default_factory=list, sa_type=JSONB)
    sync_token: str | None = Field(default=None, sa_type=sa.Text)
    last_synced_at: datetime | None = Field(default=None, sa_type=sa.DateTime(timezone=True))
    status: CalendarStatus = Field(
        default=CalendarStatus.ACTIVE, sa_type=string_enum(CalendarStatus)
    )
    connected_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now, sa_column_kwargs={"onupdate": utc_now})
