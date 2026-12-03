"""Profile reads and writes. Takes a session and does not commit; the route does."""

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlmodel import Session

from app.core.errors import APIError
from app.core.tokens import AuthUser
from app.models.user.profile import Profile
from app.profiles import store
from app.profiles.wire import ProfileIn, ProfileOut, ProfilePatch


def read_profile(session: Session, user: AuthUser) -> ProfileOut:
    profile = store.get_profile(session, user.id)
    if profile is None:
        raise APIError(404, "profile_missing", "Finish setting up your profile.")
    return _out(profile, user.email)


def create_profile(session: Session, user: AuthUser, body: ProfileIn) -> tuple[int, ProfileOut]:
    _require_timezone(body.timezone)
    existing = store.get_profile(session, user.id)
    if existing is not None:
        if _same(existing, body):
            return 200, _out(existing, user.email)
        if store.username_taken(session, body.username, except_id=user.id):
            raise APIError(409, "username_taken", "That username is taken.")
        raise APIError(409, "id_conflict", "This profile already exists with different details.")
    if store.username_taken(session, body.username):
        raise APIError(409, "username_taken", "That username is taken.")
    profile = Profile(
        id=user.id,
        username=body.username,
        display_name=body.display_name,
        timezone=body.timezone,
    )
    session.add(profile)
    session.flush()
    return 201, _out(profile, user.email)


def update_profile(session: Session, user: AuthUser, body: ProfilePatch) -> ProfileOut:
    profile = store.get_profile(session, user.id)
    if profile is None:
        raise APIError(404, "profile_missing", "Finish setting up your profile.")
    sent = body.model_fields_set
    if "timezone" in sent and body.timezone is not None:
        _require_timezone(body.timezone)
        profile.timezone = body.timezone
    if "username" in sent and body.username is not None:
        if store.username_taken(session, body.username, except_id=user.id):
            raise APIError(409, "username_taken", "That username is taken.")
        profile.username = body.username
    if "display_name" in sent:
        profile.display_name = body.display_name
    if "on_leaderboards" in sent and body.on_leaderboards is not None:
        profile.on_leaderboards = body.on_leaderboards
    if "on_public_leaderboard" in sent and body.on_public_leaderboard is not None:
        profile.on_public_leaderboard = body.on_public_leaderboard
    session.add(profile)
    session.flush()
    return _out(profile, user.email)


def delete_profile(
    session: Session, user: AuthUser, *, port: object | None = None, key: str = ""
) -> None:
    if port is not None:
        from app.calendar.service import disconnect

        disconnect(session, user, remove_calendar=False, port=port, key=key)
    profile = store.get_profile(session, user.id)
    if profile is not None:
        session.delete(profile)
        session.flush()


def username_available(session: Session, username: str) -> bool:
    _require_username(username)
    return not store.username_taken(session, username)


def _require_timezone(name: str) -> None:
    try:
        ZoneInfo(name)
    except ZoneInfoNotFoundError as error:
        raise APIError(422, "validation_error", "Choose a timezone from the IANA list.") from error


def _require_username(username: str) -> None:
    from app.core.limits import USERNAME_MAX_LENGTH

    if not username or username != username.strip() or len(username) > USERNAME_MAX_LENGTH:
        raise APIError(422, "validation_error", "That username can't be used.")


def _same(profile: Profile, body: ProfileIn) -> bool:
    return (
        profile.username == body.username
        and profile.display_name == body.display_name
        and profile.timezone == body.timezone
    )


def _out(profile: Profile, email: str | None) -> ProfileOut:
    return ProfileOut(
        id=profile.id,
        username=profile.username,
        email=email,
        display_name=profile.display_name,
        timezone=profile.timezone,
        created_at=profile.created_at,
        on_leaderboards=profile.on_leaderboards,
        on_public_leaderboard=profile.on_public_leaderboard,
    )
