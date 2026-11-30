"""Swim Buddy routes."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header

from app.buddies.replay import run
from app.buddies.service import (
    accept_buddy,
    block_buddy,
    decline_buddy,
    list_buddies,
    remove_buddy,
    request_buddy,
    unblock_buddy,
)
from app.buddies.wire import BuddyIn, BuddyOut
from app.core.auth import CurrentUserDep
from app.core.db import SessionDep

router = APIRouter(prefix="/me/buddies", tags=["buddies"])


def buddy_now() -> datetime:
    """The clock for a request's day and its timestamps. Tests override this."""
    return datetime.now(UTC)


@router.get("", response_model=list[BuddyOut])
def get_buddies(user: CurrentUserDep, session: SessionDep) -> list[BuddyOut]:
    """Connections from the caller's side. A declined request is hidden from the decliner."""
    return list_buddies(session, user)


@router.post("", response_model=BuddyOut)
def post_buddy(
    body: BuddyIn,
    user: CurrentUserDep,
    session: SessionDep,
    now: Annotated[datetime, Depends(buddy_now)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
):
    """Ask by username. If they already asked, this accepts their request."""
    return run(
        session,
        user.id,
        _key(idempotency_key),
        lambda: request_buddy(session, user, body.username, now=now),
    )


@router.post("/{buddy_id}/accept", response_model=BuddyOut)
def post_accept(
    buddy_id: UUID,
    user: CurrentUserDep,
    session: SessionDep,
    now: Annotated[datetime, Depends(buddy_now)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
):
    """Accept a request that is waiting for the caller."""
    return run(
        session,
        user.id,
        _key(idempotency_key),
        lambda: accept_buddy(session, user, buddy_id, now=now),
    )


@router.post("/{buddy_id}/decline", status_code=204)
def post_decline(
    buddy_id: UUID,
    user: CurrentUserDep,
    session: SessionDep,
    now: Annotated[datetime, Depends(buddy_now)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
):
    """Decline a request. The sender still sees it as pending."""
    return run(
        session,
        user.id,
        _key(idempotency_key),
        lambda: _empty(decline_buddy(session, user, buddy_id, now=now)),
    )


@router.post("/{buddy_id}/block", status_code=204)
def post_block(
    buddy_id: UUID,
    user: CurrentUserDep,
    session: SessionDep,
    now: Annotated[datetime, Depends(buddy_now)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
):
    """Block from any state. Only the blocker sees the block."""
    return run(
        session,
        user.id,
        _key(idempotency_key),
        lambda: _empty(block_buddy(session, user, buddy_id, now=now)),
    )


@router.delete("/{buddy_id}/block", status_code=204)
def delete_block(buddy_id: UUID, user: CurrentUserDep, session: SessionDep) -> None:
    """Remove a block the caller made. Either person can ask again."""
    unblock_buddy(session, user, buddy_id)
    session.commit()


@router.delete("/{buddy_id}", status_code=204)
def delete_buddy(buddy_id: UUID, user: CurrentUserDep, session: SessionDep) -> None:
    """Remove the connection. 204 when it is already gone."""
    remove_buddy(session, user, buddy_id)
    session.commit()


def _key(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _empty(_result: None) -> tuple[int, None]:
    return 204, None
