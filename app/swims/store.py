"""Logged-swim rows."""

from uuid import UUID

from sqlmodel import Session, col, select

from app.models.pool.pool import Pool
from app.models.user.scheduled_swim import ScheduledSwim
from app.models.user.swim_session import SwimSession


def get_swim(session: Session, swim_id: UUID) -> SwimSession | None:
    return session.get(SwimSession, swim_id)


def list_swims(session: Session, profile_id: UUID) -> list[SwimSession]:
    return list(
        session.exec(
            select(SwimSession)
            .where(SwimSession.profile_id == profile_id)
            .order_by(col(SwimSession.started_at).desc())
        )
    )


def pool_name(session: Session, pool_id: int) -> str | None:
    pool = session.get(Pool, pool_id)
    return None if pool is None else pool.name


def planned_swim(session: Session, swim_id: UUID) -> ScheduledSwim | None:
    return session.get(ScheduledSwim, swim_id)


def log_for_planned(session: Session, planned_id: UUID) -> SwimSession | None:
    return session.exec(
        select(SwimSession).where(SwimSession.scheduled_swim_id == planned_id)
    ).first()
