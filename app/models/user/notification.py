from datetime import date, datetime
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.models._columns import utc_now


class Notification(SQLModel, table=True):
    """One in-app notice. The id is a UUID the backend creates.

    kind is a string so a new kind does not need a migration. The app ignores kinds
    it does not know. data is whatever that kind needs. A notice that asks a question
    keeps resolved_at empty until the user answers.
    """

    __tablename__ = "notification"
    __table_args__ = (
        # One open notice per swim and kind. A resolved notice does not block the next one.
        sa.Index(
            "uq_notification_open_swim_kind",
            "swim_id",
            "kind",
            unique=True,
            sqlite_where=sa.text("resolved_at IS NULL AND swim_id IS NOT NULL"),
            postgresql_where=sa.text("resolved_at IS NULL AND swim_id IS NOT NULL"),
        ),
    )

    id: UUID = Field(primary_key=True, sa_type=sa.Uuid(as_uuid=True))
    profile_id: UUID = Field(
        foreign_key="profile.id", sa_type=sa.Uuid(as_uuid=True), ondelete="CASCADE", index=True
    )
    kind: str = Field(sa_type=sa.String(length=50))
    swim_id: UUID | None = Field(
        default=None,
        foreign_key="scheduled_swim.id",
        sa_type=sa.Uuid(as_uuid=True),
        ondelete="SET NULL",
        index=True,
    )
    on_date: date | None = None
    message: str = Field(sa_type=sa.Text)
    city_text: str | None = Field(default=None, sa_type=sa.Text)
    checked_at: datetime | None = Field(default=None, sa_type=sa.DateTime(timezone=True))
    data: dict[str, Any] | None = Field(default=None, sa_type=JSONB)
    created_at: datetime = Field(default_factory=utc_now)
    read_at: datetime | None = Field(default=None, sa_type=sa.DateTime(timezone=True))
    resolved_at: datetime | None = Field(default=None, sa_type=sa.DateTime(timezone=True))
