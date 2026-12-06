"""Reads for the weekly boards."""

from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from sqlmodel import Session, col, func, select

from app.models.user.profile import Profile
from app.models.user.swim_buddy import BuddyStatus, SwimBuddy
from app.models.user.swim_session import SwimSession


def accepted_buddy_ids(session: Session, profile_id: UUID) -> list[UUID]:
    rows = session.exec(
        select(SwimBuddy).where(
            SwimBuddy.status == BuddyStatus.ACCEPTED,
            (SwimBuddy.user_low_id == profile_id) | (SwimBuddy.user_high_id == profile_id),
        )
    )
    return [row.user_high_id if row.user_low_id == profile_id else row.user_low_id for row in rows]


def week_totals(
    session: Session,
    start: datetime,
    end: datetime,
    *,
    public: bool,
    profile_ids: list[UUID] | None = None,
) -> list[tuple[Profile, int, int]]:
    """Meters per opted-in profile for swims started in [start, end): (profile, total,
    Apple Health part).

    The public board counts Apple Health swims only, so both numbers are the same. The
    Swim Buddies board counts every logged swim (decided 2026-12-05), and the Apple Health
    part says whether the whole week is verified. Only totals above 0 come back. `public`
    picks the public opt-in; otherwise the Swim Buddies opt-in, limited to `profile_ids`.
    """
    total = func.sum(SwimSession.total_meters)
    health = func.sum(sa.case((col(SwimSession.is_health_kit), SwimSession.total_meters), else_=0))
    statement = (
        select(Profile, total, health)
        .join(SwimSession, col(SwimSession.profile_id) == col(Profile.id))
        .where(
            col(SwimSession.started_at) >= start,
            col(SwimSession.started_at) < end,
        )
        .group_by(col(Profile.id))
        .having(total > 0)
    )
    if public:
        statement = statement.where(
            col(SwimSession.is_health_kit), col(Profile.on_public_leaderboard)
        )
    else:
        statement = statement.where(
            col(Profile.on_leaderboards), col(Profile.id).in_(profile_ids or [])
        )
    return [
        (profile, int(meters), int(health_meters or 0))
        for profile, meters, health_meters in session.exec(statement)
    ]
