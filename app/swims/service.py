"""Logged swims. Takes a session and does not commit; the route does."""

from datetime import UTC, datetime
from uuid import UUID

from sqlmodel import Session

from app.core.errors import APIError
from app.core.tokens import AuthUser
from app.goals.progress import recompute_weeks
from app.models._columns import utc_now
from app.models.user.swim_session import SwimSession
from app.models.user.workout import Workout
from app.swims import store
from app.swims.totals import workout_totals
from app.swims.wire import SwimIn, SwimOut, WorkoutTotals


def list_swims(session: Session, user: AuthUser) -> list[SwimOut]:
    return [_out(session, row) for row in store.list_swims(session, user.id)]


def save_swim(
    session: Session, user: AuthUser, swim_id: UUID, body: SwimIn, *, now: datetime
) -> tuple[int, SwimOut]:
    _require_started(body, now)
    if body.pool_id is not None and body.other_pool_name is not None:
        raise APIError(422, "validation_error", "A swim has one pool, or none.")
    if body.pool_id is not None and store.pool_name(session, body.pool_id) is None:
        raise APIError(404, "not_found", "That pool isn't in the catalog.")
    _require_planned(session, user, body.scheduled_swim_id, swim_id)

    existing = store.get_swim(session, swim_id)
    if existing is not None and existing.profile_id != user.id:
        raise APIError(404, "not_found", "That swim isn't yours.")
    health = existing is not None and existing.is_health_kit
    if health and _utc(body.started_at) != _utc(existing.started_at):
        # Every value read from Apple Health is locked: its start, and its distance and
        # time (kept in the totals). The pool, notes, workout and planned-swim link can
        # be completed (decided 2026-11-25).
        raise APIError(409, "health_swim_locked", "An Apple Health swim's time can't change.")

    meters, seconds = workout_totals(body.workout)
    if health:
        meters, seconds = existing.total_meters, existing.total_seconds
    workout = body.workout.model_dump(mode="json")
    previous = existing.started_at if existing is not None else None
    if existing is None:
        row = SwimSession(
            id=swim_id,
            profile_id=user.id,
            started_at=body.started_at,
            pool_id=body.pool_id,
            other_pool_name=body.other_pool_name,
            pool_length_meters=body.pool_length_meters,
            notes=body.notes,
            scheduled_swim_id=body.scheduled_swim_id,
            workout=workout,
            total_meters=meters,
            total_seconds=seconds,
        )
        session.add(row)
        status = 201
    else:
        existing.started_at = body.started_at
        existing.pool_id = body.pool_id
        existing.other_pool_name = body.other_pool_name
        existing.pool_length_meters = body.pool_length_meters
        existing.notes = body.notes
        existing.scheduled_swim_id = body.scheduled_swim_id
        existing.workout = workout
        existing.total_meters = meters
        existing.total_seconds = seconds
        existing.updated_at = utc_now()
        session.add(existing)
        row = existing
        status = 200
    session.flush()
    moments = [body.started_at]
    if previous is not None:
        moments.append(previous)
    recompute_weeks(session, user.id, *moments)
    return status, _out(session, row)


def delete_swim(session: Session, user: AuthUser, swim_id: UUID) -> None:
    row = store.get_swim(session, swim_id)
    if row is None:
        return
    if row.profile_id != user.id:
        raise APIError(404, "not_found", "That swim isn't yours.")
    started = row.started_at
    session.delete(row)
    session.flush()
    recompute_weeks(session, user.id, started)


def preview_totals(workout: Workout) -> WorkoutTotals:
    meters, seconds = workout_totals(workout)
    return WorkoutTotals(total_meters=meters, total_seconds=seconds)


def _utc(moment: datetime) -> datetime:
    # SQLite hands back naive datetimes; they are UTC.
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment.astimezone(UTC)


def _require_started(body: SwimIn, now: datetime) -> None:
    if body.started_at.tzinfo is None or body.started_at > now:
        raise APIError(422, "validation_error", "A swim's start can't be in the future.")


def _require_planned(
    session: Session, user: AuthUser, planned_id: UUID | None, swim_id: UUID
) -> None:
    if planned_id is None:
        return
    planned = store.planned_swim(session, planned_id)
    if planned is None or planned.profile_id != user.id:
        raise APIError(404, "not_found", "That planned swim isn't yours.")
    other = store.log_for_planned(session, planned_id)
    if other is not None and other.id != swim_id:
        raise APIError(409, "planned_swim_already_logged", "That planned swim already has a log.")


def _out(session: Session, row: SwimSession) -> SwimOut:
    name = store.pool_name(session, row.pool_id) if row.pool_id is not None else None
    return SwimOut(
        id=row.id,
        started_at=row.started_at,
        pool_id=row.pool_id,
        pool_name=name,
        other_pool_name=row.other_pool_name,
        pool_length_meters=row.pool_length_meters,
        notes=row.notes,
        is_health_kit=row.is_health_kit,
        scheduled_swim_id=row.scheduled_swim_id,
        workout=Workout.model_validate(row.workout),
        total_meters=row.total_meters,
        total_seconds=row.total_seconds,
        updated_at=row.updated_at,
    )
