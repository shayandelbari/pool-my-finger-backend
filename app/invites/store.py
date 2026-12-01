"""Invite rows."""

from uuid import UUID

from sqlmodel import Session, select

from app.models.user.scheduled_swim import ScheduledSwim
from app.models.user.scheduled_swim_invite import InviteStatus, ScheduledSwimInvite
from app.models.user.scheduled_swim_part import ScheduledSwimPart
from app.models.user.swim_buddy import SwimBuddy


def get_invite(session: Session, invite_id: UUID) -> ScheduledSwimInvite | None:
    return session.get(ScheduledSwimInvite, invite_id)


def get_buddy(session: Session, buddy_id: UUID) -> SwimBuddy | None:
    return session.get(SwimBuddy, buddy_id)


def find_invite(session: Session, swim_id: UUID, buddy_id: UUID) -> ScheduledSwimInvite | None:
    return session.exec(
        select(ScheduledSwimInvite).where(
            ScheduledSwimInvite.scheduled_swim_id == swim_id,
            ScheduledSwimInvite.swim_buddy_id == buddy_id,
        )
    ).first()


def open_for_buddy(session: Session, buddy_id: UUID) -> list[ScheduledSwimInvite]:
    return list(
        session.exec(
            select(ScheduledSwimInvite).where(
                ScheduledSwimInvite.swim_buddy_id == buddy_id,
                ScheduledSwimInvite.status == InviteStatus.INVITED,
            )
        ).all()
    )


def invited(session: Session) -> list[ScheduledSwimInvite]:
    return list(
        session.exec(
            select(ScheduledSwimInvite)
            .where(ScheduledSwimInvite.status == InviteStatus.INVITED)
            .order_by(ScheduledSwimInvite.created_at)
        ).all()
    )


def swim_on(session: Session, profile_id: UUID, slot_id: int, on_date) -> ScheduledSwim | None:
    part = session.exec(
        select(ScheduledSwimPart).where(
            ScheduledSwimPart.profile_id == profile_id,
            ScheduledSwimPart.slot_id == slot_id,
            ScheduledSwimPart.on_date == on_date,
        )
    ).first()
    if part is None:
        return None
    return session.get(ScheduledSwim, part.scheduled_swim_id)
