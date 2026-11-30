"""Logged swims."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.core.auth import CurrentUserDep
from app.core.db import SessionDep
from app.core.page import Page
from app.models.user.workout import Workout
from app.swims.service import delete_swim, list_swims, preview_totals, save_swim
from app.swims.wire import SwimIn, SwimOut, WorkoutTotals

router = APIRouter(prefix="/me/swims", tags=["swims"])


def swim_now() -> datetime:
    """The clock a save is checked against. Tests override this."""
    return datetime.now(UTC)


@router.get("", response_model=Page[SwimOut])
def get_swims(
    user: CurrentUserDep,
    session: SessionDep,
    limit: Annotated[int | None, Query(ge=1)] = None,
    cursor: Annotated[str | None, Query()] = None,
) -> Page[SwimOut]:
    """The user's logged swims, newest first. One page for now: `limit` and `cursor` are
    accepted so paging can be switched on without changing the app."""
    _ = limit, cursor
    return Page(items=list_swims(session, user), next_cursor=None)


@router.put("/{swim_id}", response_model=SwimOut)
def put_swim(
    swim_id: UUID,
    body: SwimIn,
    user: CurrentUserDep,
    session: SessionDep,
    response: Response,
    now: Annotated[datetime, Depends(swim_now)],
) -> SwimOut:
    """Create or replace one logged swim. Totals are computed here."""
    status, swim = save_swim(session, user, swim_id, body, now=now)
    session.commit()
    response.status_code = status
    return swim


@router.delete("/{swim_id}", status_code=204)
def remove_swim(swim_id: UUID, user: CurrentUserDep, session: SessionDep) -> None:
    """Delete one logged swim. 204 when it is already gone."""
    delete_swim(session, user, swim_id)
    session.commit()


@router.post("/totals", response_model=WorkoutTotals)
def post_totals(body: Workout, user: CurrentUserDep) -> WorkoutTotals:
    """Totals for a workout that has not been saved."""
    return preview_totals(body)
