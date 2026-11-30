"""Swim Buddy rows and stored POST answers."""

from datetime import datetime
from uuid import UUID

from sqlmodel import Session, col, func, select

from app.models.user.idempotency import IdempotencyKey
from app.models.user.profile import Profile
from app.models.user.swim_buddy import SwimBuddy


def find_username(session: Session, username: str) -> Profile | None:
    return session.exec(
        select(Profile).where(func.lower(Profile.username) == username.lower())
    ).first()


def find_pair(session: Session, low: UUID, high: UUID) -> SwimBuddy | None:
    return session.exec(
        select(SwimBuddy).where(SwimBuddy.user_low_id == low, SwimBuddy.user_high_id == high)
    ).first()


def get_buddy(session: Session, buddy_id: UUID) -> SwimBuddy | None:
    return session.get(SwimBuddy, buddy_id)


def list_for(session: Session, profile_id: UUID) -> list[SwimBuddy]:
    return list(
        session.exec(
            select(SwimBuddy).where(
                (SwimBuddy.user_low_id == profile_id) | (SwimBuddy.user_high_id == profile_id)
            )
        )
    )


def requests_since(session: Session, profile_id: UUID, start: datetime) -> int:
    count = session.exec(
        select(func.count())
        .select_from(SwimBuddy)
        .where(SwimBuddy.requested_by == profile_id, col(SwimBuddy.requested_at) >= start)
    ).one()
    return int(count)


def stored_answer(session: Session, profile_id: UUID, key: str) -> IdempotencyKey | None:
    return session.exec(
        select(IdempotencyKey).where(
            IdempotencyKey.profile_id == profile_id, IdempotencyKey.key == key
        )
    ).first()
