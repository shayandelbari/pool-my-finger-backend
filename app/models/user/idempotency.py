"""One stored answer for an Idempotency-Key, so a retried POST does not run twice."""

from datetime import datetime
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.models._columns import utc_now


class IdempotencyKey(SQLModel, table=True):
    __tablename__ = "idempotency_key"
    __table_args__ = (sa.UniqueConstraint("profile_id", "key", name="uq_idempotency_profile_key"),)

    id: UUID = Field(primary_key=True, sa_type=sa.Uuid(as_uuid=True))
    profile_id: UUID = Field(
        foreign_key="profile.id", sa_type=sa.Uuid(as_uuid=True), ondelete="CASCADE", index=True
    )
    key: str = Field(sa_type=sa.Text)
    status_code: int
    body: dict[str, Any] | None = Field(default=None, sa_type=JSONB)
    # Response headers that belong to the first answer, such as Retry-After.
    headers: dict[str, str] | None = Field(default=None, sa_type=JSONB)
    created_at: datetime = Field(default_factory=utc_now)
