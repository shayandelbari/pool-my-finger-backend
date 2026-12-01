"""Invites under planned swims. The fixed /invites paths are registered before /{uuid}."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header

from app.buddies.replay import run
from app.core.auth import CurrentUserDep
from app.core.db import SessionDep
from app.invites.service import accept_invite, decline_invite, list_invites, send_invites
from app.invites.wire import InviteIn, InviteOut
from app.plans.wire import PlannedSwim
from app.routers.buddies import _key
from app.routers.calendar import KeyDep, PortDep

router = APIRouter(tags=["invites"])


def invite_now() -> datetime:
    """The clock for when an invite is answered. Tests override this."""
    return datetime.now(UTC)


@router.get("/me/planned-swims/invites", response_model=list[InviteOut])
def get_invites(
    user: CurrentUserDep,
    session: SessionDep,
    now: Annotated[datetime, Depends(invite_now)],
) -> list[InviteOut]:
    """Invites still waiting for the caller."""
    return list_invites(session, user, now=now)


@router.post("/me/planned-swims/invites/{invite_id}/accept", response_model=PlannedSwim)
def post_accept(
    invite_id: UUID,
    user: CurrentUserDep,
    session: SessionDep,
    now: Annotated[datetime, Depends(invite_now)],
    port: PortDep,
    token_key: KeyDep,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
):
    """Accept. A session the invitee already planned joins the group instead of a copy."""
    return run(
        session,
        user.id,
        _key(idempotency_key),
        lambda: accept_invite(session, user, invite_id, now=now, port=port, key=token_key),
    )


@router.post("/me/planned-swims/invites/{invite_id}/decline", status_code=204)
def post_decline(
    invite_id: UUID,
    user: CurrentUserDep,
    session: SessionDep,
    now: Annotated[datetime, Depends(invite_now)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
):
    """Decline. A missing or withdrawn invite is 404."""
    return run(
        session,
        user.id,
        _key(idempotency_key),
        lambda: _empty(decline_invite(session, user, invite_id, now=now)),
    )


@router.post("/me/planned-swims/{swim_id}/invites", response_model=list[InviteOut], status_code=201)
def post_invites(
    swim_id: UUID,
    body: InviteIn,
    user: CurrentUserDep,
    session: SessionDep,
    now: Annotated[datetime, Depends(invite_now)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
):
    """Invite accepted Swim Buddies. Someone already invited gets that invite back."""
    return run(
        session,
        user.id,
        _key(idempotency_key),
        lambda: (201, send_invites(session, user, swim_id, body.swim_buddy_ids, now=now)),
    )


def _empty(_result: None) -> tuple[int, None]:
    return 204, None
