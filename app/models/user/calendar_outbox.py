from datetime import datetime
from enum import StrEnum
from uuid import UUID

import sqlalchemy as sa
from sqlmodel import Field, SQLModel

from app.models._columns import string_enum, utc_now


class CalendarAction(StrEnum):
    UPSERT = "upsert"
    DELETE = "delete"


class CalendarOutbox(SQLModel, table=True):
    """A Google Calendar write that failed and is waiting to be tried again.

    swim_id is not a foreign key: a delete is still owed after the swim is gone.
    The id is a UUID the backend creates.
    """

    __tablename__ = "calendar_outbox"

    id: UUID = Field(primary_key=True, sa_type=sa.Uuid(as_uuid=True))
    profile_id: UUID = Field(
        foreign_key="profile.id", sa_type=sa.Uuid(as_uuid=True), ondelete="CASCADE", index=True
    )
    swim_id: UUID = Field(sa_type=sa.Uuid(as_uuid=True))
    event_id: str = Field(sa_type=sa.Text)
    action: CalendarAction = Field(sa_type=string_enum(CalendarAction))
    attempts: int = Field(default=0, sa_column_kwargs={"server_default": sa.text("0")})
    next_attempt_at: datetime
    last_error: str | None = Field(default=None, sa_type=sa.Text)
    created_at: datetime = Field(default_factory=utc_now)
