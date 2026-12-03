"""Profile and username routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.core.auth import CurrentUserDep
from app.core.db import SessionDep
from app.core.errors import APIError
from app.core.limits import USERNAME_CHECK_LIMIT, USERNAME_CHECK_WINDOW_SECONDS
from app.profiles.limit import WindowLimiter
from app.profiles.service import (
    create_profile,
    delete_profile,
    read_profile,
    update_profile,
    username_available,
)
from app.profiles.wire import ProfileIn, ProfileOut, ProfilePatch, UsernameAvailability
from app.routers.calendar import KeyDep, PortDep

router = APIRouter(tags=["profile"])

_limiter = WindowLimiter(USERNAME_CHECK_LIMIT, USERNAME_CHECK_WINDOW_SECONDS)


def get_username_limiter() -> WindowLimiter:
    return _limiter


@router.get("/me/profile", response_model=ProfileOut)
def get_profile(user: CurrentUserDep, session: SessionDep) -> ProfileOut:
    """The signed-in user's profile. 404 profile_missing until onboarding finishes."""
    return read_profile(session, user)


@router.put("/me/profile", response_model=ProfileOut)
def put_profile(
    body: ProfileIn, user: CurrentUserDep, session: SessionDep, response: Response
) -> ProfileOut:
    """Create the profile. The same body again is 200; a different body is 409."""
    status, profile = create_profile(session, user, body)
    session.commit()
    response.status_code = status
    return profile


@router.patch("/me/profile", response_model=ProfileOut)
def patch_profile(body: ProfilePatch, user: CurrentUserDep, session: SessionDep) -> ProfileOut:
    """Change the username, display name, timezone, or the two leaderboard opt-ins."""
    profile = update_profile(session, user, body)
    session.commit()
    return profile


@router.delete("/me", status_code=204)
def delete_me(user: CurrentUserDep, session: SessionDep, port: PortDep, key: KeyDep) -> None:
    """Delete the profile. A Google connection is revoked first."""
    delete_profile(session, user, port=port, key=key)
    session.commit()


@router.get("/usernames/{username}", response_model=UsernameAvailability)
def get_username(
    username: str,
    request: Request,
    session: SessionDep,
    limiter: Annotated[WindowLimiter, Depends(get_username_limiter)],
) -> UsernameAvailability:
    """Whether a username is free. Public, and rate-limited per caller."""
    client = request.client.host if request.client is not None else "unknown"
    wait = limiter.retry_after(client)
    if wait is not None:
        raise APIError(
            429,
            "rate_limited",
            "Too many username checks. Try again shortly.",
            headers={"Retry-After": str(wait)},
        )
    return UsernameAvailability(available=username_available(session, username))
