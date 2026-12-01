"""Public catalog. No token: pools and their schedules are city data."""

from datetime import date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Response
from fastapi.responses import JSONResponse

from app.core.db import SessionDep
from app.core.limits import POOL_LIST_MAX_DAYS
from app.models.pool.wire import PoolDetailOut, PoolOut
from app.pools.etag import entity_tag, matches
from app.pools.service import catalog_now, get_pool, list_pools, slot_dates

router = APIRouter(prefix="/pools", tags=["pools"])

_NOT_MODIFIED = {304: {"description": "Nothing changed since the If-None-Match tag."}}


@router.get("", response_model=list[PoolOut], responses=_NOT_MODIFIED)
def read_pools(
    session: SessionDep,
    now: Annotated[datetime, Depends(catalog_now)],
    days: Annotated[int, Query(ge=0, le=POOL_LIST_MAX_DAYS)] = 0,
    if_none_match: Annotated[str | None, Header()] = None,
) -> Response:
    """Pools by name. `days` is how many dated days, from today in Montréal, each one carries."""
    pools = list_pools(session, days=days, now=now)
    return _cached([pool.model_dump(mode="json") for pool in pools], if_none_match)


@router.get("/{pool_id}", response_model=PoolDetailOut, responses=_NOT_MODIFIED)
def read_pool(
    pool_id: int,
    session: SessionDep,
    now: Annotated[datetime, Depends(catalog_now)],
    if_none_match: Annotated[str | None, Header()] = None,
) -> Response:
    """One pool, its next 7 days, and the periods that cover those days."""
    pool = get_pool(session, pool_id, now=now)
    return _cached(pool.model_dump(mode="json"), if_none_match)


@router.get("/{pool_id}/slots/{slot_id}/dates", response_model=list[date])
def read_slot_dates(
    pool_id: int,
    slot_id: int,
    session: SessionDep,
    from_: Annotated[date, Query(alias="from")],
    to: date,
    now: Annotated[datetime, Depends(catalog_now)],
) -> list[date]:
    """Dates this slot can be planned on.

    It runs that weekday, inside its period, and the session is not cancelled,
    not on a closed day, and has not already ended.
    """
    return slot_dates(session, pool_id, slot_id, start=from_, end=to, now=now)


def _cached(payload: Any, if_none_match: str | None) -> Response:
    tag = entity_tag(payload)
    if matches(if_none_match, tag):
        return Response(status_code=304, headers={"ETag": tag})
    return JSONResponse(content=payload, headers={"ETag": tag})
