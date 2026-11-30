"""Profile rows. The service decides what a read means."""

from uuid import UUID

from sqlmodel import Session, col, func, select

from app.models.user.profile import Profile


def get_profile(session: Session, profile_id: UUID) -> Profile | None:
    return session.get(Profile, profile_id)


def username_taken(session: Session, username: str, *, except_id: UUID | None = None) -> bool:
    statement = select(Profile.id).where(func.lower(Profile.username) == username.lower())
    if except_id is not None:
        statement = statement.where(col(Profile.id) != except_id)
    return session.exec(statement).first() is not None
