"""Calendar rows."""

from datetime import datetime
from uuid import UUID

from sqlmodel import Session, col, select

from app.models.user.calendar_connection import CalendarConnection
from app.models.user.calendar_outbox import CalendarOutbox
from app.models.user.notification import Notification
from app.models.user.scheduled_swim import ScheduledSwim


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
