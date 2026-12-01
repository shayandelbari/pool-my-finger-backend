"""Planned swims and weekly series."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.core.auth import CurrentUserDep
from app.core.db import SessionDep
from app.core.page import Page
from app.plans.service import delete_swim, list_planned, patch_swim, plan_series, plan_swim
from app.plans.wire import PlannedSwim, PlanSeries, PlanSwim, SwimPatch
from app.routers.calendar import KeyDep, PortDep

router = APIRouter(tags=["planned"])


def plan_now() -> datetime:
    """The clock a plan is checked against. Tests override this."""
    return datetime.now(UTC)


@router.get("/me/planned-swims", response_model=Page[PlannedSwim])
def get_planned(
    user: CurrentUserDep,
    session: SessionDep,
    now: Annotated[datetime, Depends(plan_now)],
    starts_from: Annotated[datetime | None, Query(alias="from")] = None,
    starts_to: Annotated[datetime | None, Query(alias="to")] = None,
    cursor: Annotated[str | None, Query()] = None,
) -> Page[PlannedSwim]:
    """The caller's planned swims, one page. `cursor` is accepted and not used yet."""
    _ = cursor
    return list_planned(session, user, starts_from=starts_from, starts_to=starts_to, now=now)


@router.put("/me/planned-swims/{swim_id}", response_model=PlannedSwim)
def put_planned(
    swim_id: UUID,
    body: PlanSwim,
    user: CurrentUserDep,
    session: SessionDep,
    response: Response,
    now: Annotated[datetime, Depends(plan_now)],
    port: PortDep,
    key: KeyDep,
) -> PlannedSwim:
    """Create one swim. The same body again is 200; a different body is 409."""
    status, swim = plan_swim(session, user, swim_id, body, now=now, port=port, key=key)
    session.commit()
    response.status_code = status
    return swim


@router.put("/me/planned-series/{series_id}", response_model=list[PlannedSwim])
def put_series(
    series_id: UUID,
    body: PlanSeries,
    user: CurrentUserDep,
    session: SessionDep,
    response: Response,
    now: Annotated[datetime, Depends(plan_now)],
    port: PortDep,
    key: KeyDep,
) -> list[PlannedSwim]:
    """Create a weekly repeat through the horizon. The same body again changes nothing."""
    status, swims = plan_series(session, user, series_id, body, now=now, port=port, key=key)
    session.commit()
    response.status_code = status
    return swims


@router.patch("/me/planned-swims/{swim_id}", response_model=PlannedSwim)
def patch_planned(
    swim_id: UUID,
    body: SwimPatch,
    user: CurrentUserDep,
    session: SessionDep,
    now: Annotated[datetime, Depends(plan_now)],
    port: PortDep,
    key: KeyDep,
) -> PlannedSwim:
    """Move the swim's times, still inside its session."""
    swim = patch_swim(session, user, swim_id, body, now=now, port=port, key=key)
    session.commit()
    return swim


@router.delete("/me/planned-swims/{swim_id}", status_code=204)
def delete_planned(
    swim_id: UUID,
    user: CurrentUserDep,
    session: SessionDep,
    port: PortDep,
    key: KeyDep,
    now: Annotated[datetime, Depends(plan_now)],
    scope: Annotated[str, Query()] = "this",
) -> None:
    """Remove one date, or that date and every later one in its series."""
    delete_swim(session, user, swim_id, scope=scope, now=now, port=port, key=key)
    session.commit()
