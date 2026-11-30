"""Send, accept and decline swim invites. Takes a session and does not commit."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlmodel import Session

from app.core.errors import APIError
from app.core.tokens import AuthUser
from app.invites import store
from app.invites.wire import InviteFrom, InviteOut, InviteSwim
from app.models.user.profile import Profile
from app.models.user.scheduled_swim import ScheduledSwim
from app.models.user.scheduled_swim_invite import InviteStatus, ScheduledSwimInvite
from app.models.user.swim_buddy import BuddyStatus, SwimBuddy
from app.models.user.swim_group import SwimGroup
from app.plans.service import show_swim
from app.plans.wire import PlannedSwim
from app.profiles import store as profiles


def list_invites(session: Session, user: AuthUser, *, now: datetime) -> list[InviteOut]:
    shown = []
    for invite in store.invited(session):
        swim = session.get(ScheduledSwim, invite.scheduled_swim_id)
        buddy = store.get_buddy(session, invite.swim_buddy_id)
        if swim is None or buddy is None or _invitee(buddy, swim) != user.id:
            continue
        shown.append(_out(session, invite, swim, now))
    return shown


def send_invites(
    session: Session, user: AuthUser, swim_id: UUID, buddy_ids: list[UUID], *, now: datetime
) -> list[InviteOut]:
    swim = session.get(ScheduledSwim, swim_id)
    if swim is None or swim.profile_id != user.id:
        raise APIError(404, "not_found", "That swim wasn't found.")
    buddies = [_accepted(session, buddy_id, user.id) for buddy_id in buddy_ids]
    invites = []
    for buddy in buddies:
        existing = store.find_invite(session, swim.id, buddy.id)
        if existing is None:
            existing = ScheduledSwimInvite(
                id=uuid4(), scheduled_swim_id=swim.id, swim_buddy_id=buddy.id
            )
            session.add(existing)
            session.flush()
        invites.append(_out(session, existing, swim, now))
    return invites


def accept_invite(
    session: Session,
    user: AuthUser,
    invite_id: UUID,
    *,
    now: datetime,
    port: object | None = None,
    key: str = "",
) -> tuple[int, PlannedSwim]:
    invite, swim = _for_invitee(session, invite_id, user.id)
    if invite.status == InviteStatus.DECLINED:
        raise APIError(404, "invite_no_longer_available", "That invite is no longer available.")
    existing = store.swim_on(session, user.id, swim.slot_id, swim.on_date)
    if invite.status == InviteStatus.ACCEPTED and existing is not None:
        return 200, show_swim(session, existing, now)
    group = _group(session, swim)
    if existing is None:
        existing = ScheduledSwim(
            id=uuid4(),
            profile_id=user.id,
            slot_id=swim.slot_id,
            on_date=swim.on_date,
            starts_at=swim.starts_at,
            ends_at=swim.ends_at,
            invited_from_id=swim.id,
            group_id=group.id,
        )
        session.add(existing)
        status = 201
    else:
        existing.group_id = group.id
        status = 200
    swim.group_id = group.id
    invite.status = InviteStatus.ACCEPTED
    invite.responded_at = now
    session.flush()
    from app.plans.service import _write_event

    _write_event(session, user, existing, "upsert", port, key, now)
    return status, show_swim(session, existing, now)


def decline_invite(session: Session, user: AuthUser, invite_id: UUID, *, now: datetime) -> None:
    invite, _swim = _for_invitee(session, invite_id, user.id)
    if invite.status != InviteStatus.INVITED:
        raise APIError(404, "invite_no_longer_available", "That invite is no longer available.")
    invite.status = InviteStatus.DECLINED
    invite.responded_at = now
    session.flush()


def withdraw_open(session: Session, buddy_id: UUID) -> None:
    """Drop invites that are still waiting on this connection. Accepted swims stay."""
    for invite in store.open_for_buddy(session, buddy_id):
        session.delete(invite)
    session.flush()


def _accepted(session: Session, buddy_id: UUID, caller: UUID) -> SwimBuddy:
    buddy = store.get_buddy(session, buddy_id)
    if (
        buddy is None
        or caller not in (buddy.user_low_id, buddy.user_high_id)
        or buddy.status != BuddyStatus.ACCEPTED
    ):
        raise APIError(404, "not_buddies", "You're not Swim Buddies with them.")
    return buddy


def _for_invitee(
    session: Session, invite_id: UUID, caller: UUID
) -> tuple[ScheduledSwimInvite, ScheduledSwim]:
    invite = store.get_invite(session, invite_id)
    swim = session.get(ScheduledSwim, invite.scheduled_swim_id) if invite is not None else None
    buddy = store.get_buddy(session, invite.swim_buddy_id) if invite is not None else None
    if invite is None or swim is None or buddy is None or _invitee(buddy, swim) != caller:
        raise APIError(404, "invite_no_longer_available", "That invite is no longer available.")
    return invite, swim


def _invitee(buddy: SwimBuddy, swim: ScheduledSwim) -> UUID | None:
    if swim.profile_id == buddy.user_low_id:
        return buddy.user_high_id
    if swim.profile_id == buddy.user_high_id:
        return buddy.user_low_id
    return None


def _group(session: Session, swim: ScheduledSwim) -> SwimGroup:
    # The inviter's own group, never "the" group of that session: people who don't
    # know each other can swim in the same session in separate groups.
    if swim.group_id is not None:
        found = session.get(SwimGroup, swim.group_id)
        if found is not None:
            return found
    group = SwimGroup(id=uuid4(), slot_id=swim.slot_id, on_date=swim.on_date)
    session.add(group)
    session.flush()
    return group


def _out(
    session: Session, invite: ScheduledSwimInvite, swim: ScheduledSwim, now: datetime
) -> InviteOut:
    shown = show_swim(session, swim, now)
    sender = session.get(Profile, swim.profile_id)
    if sender is None:
        sender = profiles.get_profile(session, swim.profile_id)
    return InviteOut(
        id=invite.id,
        swim=InviteSwim(
            pool_name=shown.pool_name, starts_at=shown.starts_at, ends_at=shown.ends_at
        ),
        sender=InviteFrom(
            username=sender.username if sender is not None else "",
            display_name=sender.display_name if sender is not None else None,
        ),
        status=invite.status,
        created_at=invite.created_at,
    )
