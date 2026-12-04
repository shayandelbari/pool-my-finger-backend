"""Calendar rows."""

from collections.abc import Collection
from datetime import datetime
from uuid import UUID

from sqlmodel import Session, col, select

from app.models.pool.pool import Pool
from app.models.pool.swim_period import SwimPeriod
from app.models.pool.swim_slot import SwimSlot
from app.models.user.calendar_connection import CalendarConnection, CalendarStatus
from app.models.user.calendar_outbox import CalendarOutbox
from app.models.user.notification import Notification
from app.models.user.scheduled_swim import CalendarState, ScheduledSwim
from app.models.user.scheduled_swim_part import ScheduledSwimPart

# The notice kinds the calendar writes; disconnecting resolves every open one.
CALENDAR_NOTICES = ("calendar_event_deleted", "calendar_event_moved", "calendar_needs_reconnect")


def get_connection(session: Session, profile_id: UUID) -> CalendarConnection | None:
    return session.get(CalendarConnection, profile_id)


def future_swims(session: Session, profile_id: UUID, now: datetime) -> list[ScheduledSwim]:
    return list(
        session.exec(
            select(ScheduledSwim).where(
                ScheduledSwim.profile_id == profile_id, col(ScheduledSwim.starts_at) > now
            )
        ).all()
    )


def active_connections(session: Session) -> list[CalendarConnection]:
    return list(
        session.exec(
            select(CalendarConnection)
            .where(CalendarConnection.status == CalendarStatus.ACTIVE)
            .order_by(col(CalendarConnection.profile_id))
        ).all()
    )


def future_swims_at_pools(
    session: Session, pool_ids: Collection[int], now: datetime
) -> list[ScheduledSwim]:
    if not pool_ids:
        return []
    return list(
        session.exec(
            select(ScheduledSwim)
            .join(
                ScheduledSwimPart,
                col(ScheduledSwimPart.scheduled_swim_id) == col(ScheduledSwim.id),
            )
            .join(SwimSlot, col(SwimSlot.id) == col(ScheduledSwimPart.slot_id))
            .join(SwimPeriod, col(SwimPeriod.id) == col(SwimSlot.period_id))
            .where(col(SwimPeriod.pool_id).in_(pool_ids), col(ScheduledSwim.starts_at) > now)
            .distinct()  # a swim across back-to-back sessions has one part per session
            .order_by(col(ScheduledSwim.starts_at))
        ).all()
    )


def pool_of(session: Session, swim: ScheduledSwim) -> Pool | None:
    """The pool of the swim's first session (every session of one swim is at one pool)."""
    first = session.exec(
        select(ScheduledSwimPart)
        .where(ScheduledSwimPart.scheduled_swim_id == swim.id)
        .order_by(col(ScheduledSwimPart.position))
    ).first()
    slot = session.get(SwimSlot, first.slot_id) if first is not None else None
    period = session.get(SwimPeriod, slot.period_id) if slot is not None else None
    return session.get(Pool, period.pool_id) if period is not None else None


def swims_in_calendar(session: Session, profile_id: UUID) -> list[ScheduledSwim]:
    return list(
        session.exec(
            select(ScheduledSwim).where(
                ScheduledSwim.profile_id == profile_id,
                ScheduledSwim.calendar_state != CalendarState.NONE,
            )
        ).all()
    )


def due_outbox(session: Session, now: datetime, limit: int) -> list[CalendarOutbox]:
    return list(
        session.exec(
            select(CalendarOutbox)
            .where(col(CalendarOutbox.next_attempt_at) <= now)
            .order_by(col(CalendarOutbox.next_attempt_at))
            .limit(limit)
        ).all()
    )


def outbox_of(session: Session, profile_id: UUID) -> list[CalendarOutbox]:
    return list(
        session.exec(select(CalendarOutbox).where(CalendarOutbox.profile_id == profile_id)).all()
    )


def open_calendar_notices(session: Session, profile_id: UUID) -> list[Notification]:
    return list(
        session.exec(
            select(Notification).where(
                Notification.profile_id == profile_id,
                col(Notification.kind).in_(CALENDAR_NOTICES),
                col(Notification.resolved_at).is_(None),
            )
        ).all()
    )


def swim_by_event(session: Session, profile_id: UUID, event_id: str) -> ScheduledSwim | None:
    return session.exec(
        select(ScheduledSwim).where(
            ScheduledSwim.profile_id == profile_id, ScheduledSwim.google_event_id == event_id
        )
    ).first()


def outbox_for(session: Session, swim_id: UUID) -> CalendarOutbox | None:
    return session.exec(select(CalendarOutbox).where(CalendarOutbox.swim_id == swim_id)).first()


def open_notice(
    session: Session, profile_id: UUID, kind: str, swim_id: UUID | None
) -> Notification | None:
    statement = select(Notification).where(
        Notification.profile_id == profile_id,
        Notification.kind == kind,
        col(Notification.resolved_at).is_(None),
    )
    if swim_id is None:
        statement = statement.where(col(Notification.swim_id).is_(None))
    else:
        statement = statement.where(Notification.swim_id == swim_id)
    return session.exec(statement).first()


def open_swim_notices(session: Session, swim_id: UUID) -> list[Notification]:
    return list(
        session.exec(
            select(Notification).where(
                Notification.swim_id == swim_id, col(Notification.resolved_at).is_(None)
            )
        ).all()
    )
