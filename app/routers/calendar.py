"""Google Calendar connection, busy times, and sync."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.calendar.google import GoogleCalendar
from app.calendar.port import CalendarPort
from app.calendar.service import busy, connect, disconnect, dismiss, read_connection, restore, sync
from app.calendar.wire import BusyOut, ConnectIn, ConnectionOut
from app.core.auth import CurrentUserDep
from app.core.config import get_settings
from app.core.db import SessionDep
from app.plans.wire import PlannedSwim

router = APIRouter(prefix="/me/calendar", tags=["calendar"])


def get_calendar_port() -> CalendarPort:
    """The Google client. Tests override this with a fake that never calls Google."""
    return GoogleCalendar(get_settings())


def calendar_key() -> str:
    """The Fernet key the refresh token is encrypted with. Tests override this."""
    return get_settings().calendar_token_key.get_secret_value()


def calendar_now() -> datetime:
    return datetime.now(UTC)


PortDep = Annotated[CalendarPort, Depends(get_calendar_port)]
KeyDep = Annotated[str, Depends(calendar_key)]


@router.post("/connection", response_model=ConnectionOut, status_code=201)
def post_connection(
    body: ConnectIn,
    user: CurrentUserDep,
    session: SessionDep,
    port: PortDep,
    key: KeyDep,
    now: Annotated[datetime, Depends(calendar_now)],
) -> ConnectionOut:
    """Exchange Google's one-time code and add the user's future swims."""
    connection = connect(session, user, body.code, port=port, key=key, now=now)
    session.commit()
    return connection


@router.get("/connection", response_model=ConnectionOut)
def get_connection(user: CurrentUserDep, session: SessionDep) -> ConnectionOut:
    """The connection, or 404 when there isn't one."""
    return read_connection(session, user)


@router.delete("/connection", status_code=204)
def delete_connection(
    user: CurrentUserDep,
    session: SessionDep,
    port: PortDep,
    key: KeyDep,
    now: Annotated[datetime, Depends(calendar_now)],
    remove_calendar: Annotated[bool, Query()] = False,
) -> None:
    """Revoke the token. Delete the Pool My Finger calendar only when asked."""
    disconnect(session, user, remove_calendar=remove_calendar, port=port, key=key, now=now)
    session.commit()


@router.get("/busy", response_model=list[BusyOut])
def get_busy(
    user: CurrentUserDep,
    session: SessionDep,
    port: PortDep,
    key: KeyDep,
    starts_from: Annotated[datetime, Query(alias="from")],
    starts_to: Annotated[datetime, Query(alias="to")],
) -> list[BusyOut]:
    """Busy times on the user's primary calendar."""
    return busy(session, user, start=starts_from, end=starts_to, port=port, key=key)


@router.post("/sync", status_code=204)
def post_sync(
    user: CurrentUserDep,
    session: SessionDep,
    port: PortDep,
    key: KeyDep,
    now: Annotated[datetime, Depends(calendar_now)],
) -> None:
    """Read Google's changes. A call inside the limit does not ask Google."""
    sync(session, user, port=port, key=key, now=now)
    session.commit()


swims = APIRouter(tags=["calendar"])


@swims.post("/me/planned-swims/{swim_id}/calendar/restore", response_model=PlannedSwim)
def post_restore(
    swim_id: UUID,
    user: CurrentUserDep,
    session: SessionDep,
    port: PortDep,
    key: KeyDep,
    now: Annotated[datetime, Depends(calendar_now)],
) -> PlannedSwim:
    """Write the event again at the swim's time and resolve the notice."""
    swim = restore(session, user, swim_id, port=port, key=key, now=now)
    session.commit()
    return swim


@swims.post("/me/planned-swims/{swim_id}/calendar/dismiss", response_model=PlannedSwim)
def post_dismiss(
    swim_id: UUID,
    user: CurrentUserDep,
    session: SessionDep,
    now: Annotated[datetime, Depends(calendar_now)],
) -> PlannedSwim:
    """Keep a swim whose event the user deleted, and resolve that notice."""
    swim = dismiss(session, user, swim_id, now=now)
    session.commit()
    return swim
