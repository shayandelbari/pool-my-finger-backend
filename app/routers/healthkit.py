"""Apple Health import."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response

from app.core.auth import CurrentUserDep
from app.core.db import SessionDep
from app.healthkit.service import import_workout
from app.healthkit.wire import HealthWorkoutIn, HealthWorkoutOut

router = APIRouter(prefix="/me/health-workouts", tags=["apple health"])


def health_now() -> datetime:
    """The clock a workout's start is checked against. Tests override this."""
    return datetime.now(UTC)


@router.put("/{healthkit_uuid}", response_model=HealthWorkoutOut)
def put_health_workout(
    healthkit_uuid: UUID,
    body: HealthWorkoutIn,
    user: CurrentUserDep,
    session: SessionDep,
    response: Response,
    now: Annotated[datetime, Depends(health_now)],
) -> HealthWorkoutOut:
    """Import one Apple Health swimming workout as a pre-filled swim log.

    201 when imported. A workout imported before answers 200 with its swim and changes
    nothing. The app sends only workouts recorded by a device, never ones typed into the
    Health app by hand.
    """
    status, workout = import_workout(session, user, healthkit_uuid, body, now=now)
    session.commit()
    response.status_code = status
    return workout
