"""Notice shapes. The list is newest first."""

from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel


class NoticeOut(BaseModel):
    id: UUID
    kind: str
    swim_id: UUID | None
    on_date: date | None
    message: str
    city_text: str | None
    checked_at: datetime | None
    data: dict[str, Any] | None
    created_at: datetime
    read_at: datetime | None
    resolved_at: datetime | None


class ReadIn(BaseModel):
    ids: list[UUID]
