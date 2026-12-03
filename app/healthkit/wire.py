"""Apple Health import shapes. Only four values come from Apple Health."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.limits import HEALTH_WORKOUT_DISTANCE_MAX


class HealthWorkoutIn(BaseModel):
    """One swimming workout read from Apple Health on the phone.

    `swim_id` is the id the app makes for the swim log the import creates, so the app can
    complete that swim afterwards with `PUT /me/swims/{swim_id}`.
    """

    swim_id: UUID
    started_at: datetime
    ended_at: datetime
    distance_meters: int = Field(ge=0, le=HEALTH_WORKOUT_DISTANCE_MAX)


class HealthWorkoutOut(BaseModel):
    """The Apple Health swim the workout became."""

    healthkit_uuid: UUID
    swim_id: UUID
    started_at: datetime
    ended_at: datetime
    distance_meters: int
