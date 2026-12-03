"""Apple Health import. Takes a session and does not commit; the route does."""

from datetime import datetime, timedelta
from uuid import UUID

from sqlmodel import Session

from app.core.errors import APIError
from app.core.limits import HEALTH_WORKOUT_DURATION_MAX
from app.core.tokens import AuthUser
from app.goals.progress import recompute_weeks
from app.healthkit import store
from app.healthkit.wire import HealthWorkoutIn, HealthWorkoutOut
from app.models.user.profile import Profile
from app.models.user.swim_session import SwimSession


def import_workout(
    session: Session,
    user: AuthUser,
    healthkit_uuid: UUID,
    body: HealthWorkoutIn,
    *,
    now: datetime,
) -> tuple[int, HealthWorkoutOut]:
    """Create the swim log a workout pre-fills, once per workout.

    A workout already imported answers 200 with its swim and changes nothing. The
    HealthKit id is stored on the swim, so a swim the user deleted can be imported again
    (accepted for now, decided 2026-12-03).
    """
    if session.get(Profile, user.id) is None:
        raise APIError(404, "profile_missing", "Finish setting up your profile.")
    existing = store.find_imported(session, user.id, healthkit_uuid)
    if existing is not None:
        return 200, _out(existing, healthkit_uuid)

    _require_times(body, now)
    if store.get_swim(session, body.swim_id) is not None:
        raise APIError(409, "id_conflict", "That swim id is already used.")

    swim = SwimSession(
        id=body.swim_id,
        profile_id=user.id,
        started_at=body.started_at,
        is_health_kit=True,
        healthkit_uuid=healthkit_uuid,
        # Apple Health's distance and time, locked from now on (PUT /me/swims keeps them).
        total_meters=body.distance_meters,
        total_seconds=int((body.ended_at - body.started_at).total_seconds()),
    )
    session.add(swim)
    session.flush()
    recompute_weeks(session, user.id, body.started_at)
    return 201, _out(swim, healthkit_uuid)


def _require_times(body: HealthWorkoutIn, now: datetime) -> None:
    if body.started_at.tzinfo is None or body.ended_at.tzinfo is None:
        raise APIError(422, "validation_error", "Send the workout's times with an offset.")
    if body.ended_at <= body.started_at:
        raise APIError(422, "validation_error", "A workout has to end after it starts.")
    if body.started_at > now:
        raise APIError(422, "validation_error", "A workout's start can't be in the future.")
    if (body.ended_at - body.started_at).total_seconds() > HEALTH_WORKOUT_DURATION_MAX:
        raise APIError(422, "validation_error", "That workout is too long to be a swim.")


def _out(swim: SwimSession, healthkit_uuid: UUID) -> HealthWorkoutOut:
    return HealthWorkoutOut(
        healthkit_uuid=healthkit_uuid,
        swim_id=swim.id,
        started_at=swim.started_at,
        ended_at=swim.started_at + timedelta(seconds=swim.total_seconds),
        distance_meters=swim.total_meters,
    )
