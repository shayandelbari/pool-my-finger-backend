"""Logged-swim shapes. The app sends SwimIn; the route answers SwimOut."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.user.workout import Workout, empty_workout


class SwimIn(BaseModel):
    """A logged swim the app saves. Read-only fields are ignored if the app sends them back."""

    model_config = ConfigDict(extra="ignore")

    started_at: datetime
    pool_id: int | None = None
    other_pool_name: str | None = None
    pool_length_meters: int = Field(default=25, gt=0)
    notes: str | None = None
    scheduled_swim_id: UUID | None = None
    workout: Workout = Field(default_factory=empty_workout)


class SwimOut(BaseModel):
    id: UUID
    started_at: datetime
    pool_id: int | None
    pool_name: str | None
    other_pool_name: str | None
    pool_length_meters: int
    notes: str | None
    is_health_kit: bool
    scheduled_swim_id: UUID | None
    workout: Workout
    total_meters: int
    total_seconds: int
    updated_at: datetime


class WorkoutTotals(BaseModel):
    total_meters: int
    total_seconds: int
