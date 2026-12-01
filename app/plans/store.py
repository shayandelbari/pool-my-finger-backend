"""Planned swim reads and writes."""

from datetime import date, datetime
from uuid import UUID

from sqlmodel import Session, select

from app.models.pool.pool import Pool
from app.models.pool.swim_period import SwimPeriod
from app.models.pool.swim_slot import SwimSlot
from app.models.user.notification import Notification
from app.models.user.profile import Profile
from app.models.user.scheduled_swim import ScheduledSwim
from app.models.user.scheduled_swim_part import ScheduledSwimPart
from app.models.user.scheduled_swim_series import ScheduledSwimSeries
from app.models.user.scheduled_swim_series_part import ScheduledSwimSeriesPart
from app.models.user.swim_buddy import BuddyStatus, SwimBuddy
from app.models.user.swim_session import SwimSession


def get_slot(session: Session, slot_id: int) -> SwimSlot | None:
    return session.get(SwimSlot, slot_id)


def get_period(session: Session, period_id: int) -> SwimPeriod | None:
    return session.get(SwimPeriod, period_id)


def get_pool(session: Session, pool_id: int) -> Pool | None:
    return session.get(Pool, pool_id)


def get_swim(session: Session, swim_id: UUID) -> ScheduledSwim | None:
    return session.get(ScheduledSwim, swim_id)


def get_series(session: Session, series_id: UUID) -> ScheduledSwimSeries | None:
    return session.get(ScheduledSwimSeries, series_id)


def swim_on(session: Session, profile_id: UUID, slot_id: int, day: date) -> ScheduledSwim | None:
    part = session.exec(
        select(ScheduledSwimPart).where(
            ScheduledSwimPart.profile_id == profile_id,
            ScheduledSwimPart.slot_id == slot_id,
            ScheduledSwimPart.on_date == day,
        )
    ).first()
    if part is None:
        return None
    return session.get(ScheduledSwim, part.scheduled_swim_id)


def parts_of(session: Session, swim_id: UUID) -> list[ScheduledSwimPart]:
    return list(
        session.exec(
            select(ScheduledSwimPart)
            .where(ScheduledSwimPart.scheduled_swim_id == swim_id)
            .order_by(ScheduledSwimPart.position)
        ).all()
    )


def series_parts(session: Session, series_id: UUID) -> list[ScheduledSwimSeriesPart]:
    return list(
        session.exec(
            select(ScheduledSwimSeriesPart)
            .where(ScheduledSwimSeriesPart.series_id == series_id)
            .order_by(ScheduledSwimSeriesPart.position)
        ).all()
    )


def shortened_notice(session: Session, swim_id: UUID) -> Notification | None:
    return session.exec(
        select(Notification).where(
            Notification.swim_id == swim_id, Notification.kind == "swim_shortened"
        )
    ).first()


def upcoming(
    session: Session, starts_after: datetime, starts_before: datetime
) -> list[ScheduledSwim]:
    return list(
        session.exec(
            select(ScheduledSwim).where(
                ScheduledSwim.starts_at > starts_after,
                ScheduledSwim.starts_at <= starts_before,
            )
        ).all()
    )


def list_swims(
    session: Session,
    profile_id: UUID,
    *,
    starts_from: datetime | None,
    starts_to: datetime | None,
) -> list[ScheduledSwim]:
    statement = select(ScheduledSwim).where(ScheduledSwim.profile_id == profile_id)
    if starts_from is not None:
        statement = statement.where(ScheduledSwim.starts_at >= starts_from)
    if starts_to is not None:
        statement = statement.where(ScheduledSwim.starts_at <= starts_to)
    statement = statement.order_by(ScheduledSwim.starts_at)
    return list(session.exec(statement).all())


def series_swims(session: Session, series_id: UUID) -> list[ScheduledSwim]:
    return list(
        session.exec(
            select(ScheduledSwim)
            .where(ScheduledSwim.series_id == series_id)
            .order_by(ScheduledSwim.on_date)
        ).all()
    )


def group_swims(session: Session, group_id: UUID) -> list[ScheduledSwim]:
    parts = session.exec(
        select(ScheduledSwimPart).where(ScheduledSwimPart.group_id == group_id)
    ).all()
    seen: list[UUID] = []
    for part in parts:
        if part.scheduled_swim_id not in seen:
            seen.append(part.scheduled_swim_id)
    if not seen:
        return []
    return list(session.exec(select(ScheduledSwim).where(ScheduledSwim.id.in_(seen))).all())


def logs_of(session: Session, swim_id: UUID) -> list[SwimSession]:
    return list(
        session.exec(select(SwimSession).where(SwimSession.scheduled_swim_id == swim_id)).all()
    )


def accepted_buddy(session: Session, left: UUID, right: UUID) -> SwimBuddy | None:
    low, high = (left, right) if left < right else (right, left)
    row = session.exec(
        select(SwimBuddy).where(SwimBuddy.user_low_id == low, SwimBuddy.user_high_id == high)
    ).first()
    if row is None or row.status != BuddyStatus.ACCEPTED:
        return None
    return row


def profile(session: Session, profile_id: UUID) -> Profile | None:
    return session.get(Profile, profile_id)
