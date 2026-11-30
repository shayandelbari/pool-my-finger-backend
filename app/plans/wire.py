"""Planned swim shapes. Read-only fields are not on the request models."""

from datetime import date, datetime, time
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.user.scheduled_swim import CalendarState


class ScheduleState(StrEnum):
    ON = "on"
    CANCELLED = "cancelled"
    REMOVED = "removed"
    POOL_CLOSED = "pool_closed"
    PARTIAL_CLOSURE = "partial_closure"
    CHANGED = "changed"


class ScheduleStatus(BaseModel):
    state: ScheduleState
    message: str | None
    checked_at: datetime


class Companion(BaseModel):
    swim_buddy_id: UUID | None
    username: str
    display_name: str | None


class PlanSwim(BaseModel):
    model_config = ConfigDict(extra="ignore")

    slot_id: int
    starts_at: datetime
    ends_at: datetime


class PlanSeries(BaseModel):
    model_config = ConfigDict(extra="ignore")

    slot_id: int
    first_date: date
    start_time: time
    end_time: time


class SwimPatch(BaseModel):
    model_config = ConfigDict(extra="ignore")

    starts_at: datetime | None = None
    ends_at: datetime | None = None


class PlannedSwim(BaseModel):
    id: UUID
    slot_id: int
    pool_id: int
    pool_name: str
    starts_at: datetime
    ends_at: datetime
    series_id: UUID | None
    swimming_with: list[Companion]
    schedule_status: ScheduleStatus
    calendar_state: CalendarState
