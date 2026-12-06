"""Send, accept and decline swim invites. Takes a session and does not commit."""

from datetime import datetime
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlmodel import Session

from app.core.config import get_settings
from app.core.errors import APIError
from app.core.tokens import AuthUser
from app.invites import store
from app.invites.wire import InviteFrom, InviteOut, InviteSwim
from app.models.pool.swim_slot import SwimSlot
from app.models.user.profile import Profile
from app.models.user.scheduled_swim import ScheduledSwim
from app.models.user.scheduled_swim_invite import InviteStatus, ScheduledSwimInvite
from app.models.user.scheduled_swim_part import ScheduledSwimPart
from app.models.user.swim_buddy import BuddyStatus, SwimBuddy
from app.models.user.swim_group import SwimGroup
from app.notices.service import INVITE_REF, SWIM_INVITE, ask, resolve
from app.plans import store as plans
from app.plans.rules import as_utc
from app.plans.service import (
    copy_times,
    discard_swim,
    notify_shortened,
    replace_parts,
    show_swim,
    split_running,
)
from app.plans.wire import PlannedSwim
from app.profiles import store as profiles


def list_invites(session: Session, user: AuthUser, *, now: datetime) -> list[InviteOut]:
    shown = []
    for invite in store.invited(session):
        swim = session.get(ScheduledSwim, invite.scheduled_swim_id)
        buddy = store.get_buddy(session, invite.swim_buddy_id)
        if swim is None or buddy is None or _invitee(buddy, swim) != user.id:
            continue
        if as_utc(swim.ends_at) <= as_utc(now):
            continue  # the swim is over: nobody can still accept it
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
            _ask_invitee(session, existing, swim, buddy, now)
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
    running, dropped = split_running(session, swim, now)
    if not running:
        raise APIError(404, "invite_no_longer_available", "That invite is no longer available.")
    owned = _owned_swims(session, user.id, running)
    if invite.status == InviteStatus.ACCEPTED and owned:
        resolve(session, SWIM_INVITE, INVITE_REF, invite.id, now=now)
        return 200, show_swim(session, owned[0], now)
    groups = _groups(session, running)
    invited_start, invited_end = copy_times(swim, [slot for _part, slot in running])
    if not owned:
        existing = ScheduledSwim(
            id=uuid4(),
            profile_id=user.id,
            on_date=swim.on_date,
            starts_at=invited_start,
            ends_at=invited_end,
            invited_from_id=swim.id,
        )
        session.add(existing)
        session.flush()
        replace_parts(
            session,
            existing,
            [part.slot_id for part, _slot in running],
            {part.slot_id: groups[part.slot_id] for part, _slot in running},
        )
        status = 201
    else:
        existing = owned[0]
        starts = [as_utc(item.starts_at) for item in owned] + [invited_start]
        ends = [as_utc(item.ends_at) for item in owned] + [invited_end]
        union = _union(session, owned, running, groups)
        for other in owned[1:]:
            discard_swim(session, user, other, port=port, key=key, now=now)
        session.flush()
        existing.starts_at = min(starts)
        existing.ends_at = max(ends)
        existing.invited_from_id = swim.id
        replace_parts(session, existing, [slot_id for slot_id, _group in union], dict(union))
        status = 200
    invite.status = InviteStatus.ACCEPTED
    invite.responded_at = now
    session.flush()
    resolve(session, SWIM_INVITE, INVITE_REF, invite.id, now=now)
    if dropped:
        notify_shortened(
            session,
            existing,
            [slot for _part, slot in running],
            [slot for _part, slot in dropped],
            now,
        )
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
    resolve(session, SWIM_INVITE, INVITE_REF, invite.id, now=now)


def withdraw_open(session: Session, buddy_id: UUID, *, now: datetime | None = None) -> None:
    """Drop invites that are still waiting on this connection. Accepted swims stay."""
    for invite in store.open_for_buddy(session, buddy_id):
        resolve(session, SWIM_INVITE, INVITE_REF, invite.id, now=now)
        session.delete(invite)
    session.flush()


def _ask_invitee(
    session: Session,
    invite: ScheduledSwimInvite,
    swim: ScheduledSwim,
    buddy: SwimBuddy,
    now: datetime,
) -> None:
    """The invitee's swim_invite notice: Accept or Decline."""
    invitee = _invitee(buddy, swim)
    if invitee is None:
        return
    shown = show_swim(session, swim, now)
    sender = session.get(Profile, swim.profile_id)
    username = sender.username if sender is not None else ""
    display_name = sender.display_name if sender is not None else None
    local = shown.starts_at.astimezone(ZoneInfo(get_settings().catalog_timezone))
    clock = local.strftime("%I:%M %p").lstrip("0").replace("AM", "am").replace("PM", "pm")
    day = f"{local.strftime('%b')} {local.day}"
    ask(
        session,
        profile_id=invitee,
        kind=SWIM_INVITE,
        ref=INVITE_REF,
        ref_id=invite.id,
        message=(
            f"{display_name or username or 'A Swim Buddy'} invited you to swim at "
            f"{shown.pool_name} on {day} at {clock}."
        ),
        data={
            "username": username,
            "display_name": display_name,
            "pool_id": shown.pool_id,
            "pool_name": shown.pool_name,
            "starts_at": shown.starts_at.isoformat(),
            "ends_at": shown.ends_at.isoformat(),
        },
        now=now,
        on_date=swim.on_date,
    )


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
    """The inviter's group for the swim's first session.

    People who don't know each other can swim in the same session in separate groups,
    so this never looks up "the" group of that session.
    """
    parts = plans.parts_of(session, swim.id)
    part = parts[0] if parts else None
    if part is not None and part.group_id is not None:
        found = session.get(SwimGroup, part.group_id)
        if found is not None:
            return found
    if part is None:
        raise APIError(404, "not_found", "That swim wasn't found.")
    group = SwimGroup(id=uuid4(), slot_id=part.slot_id, on_date=part.on_date)
    session.add(group)
    session.flush()
    part.group_id = group.id
    session.flush()
    return group


def _groups(session: Session, running: list[tuple[ScheduledSwimPart, SwimSlot]]) -> dict[int, UUID]:
    groups: dict[int, UUID] = {}
    for part, _slot in running:
        if part.group_id is not None:
            groups[part.slot_id] = part.group_id
            continue
        group = SwimGroup(id=uuid4(), slot_id=part.slot_id, on_date=part.on_date)
        session.add(group)
        session.flush()
        part.group_id = group.id
        groups[part.slot_id] = group.id
    session.flush()
    return groups


def _owned_swims(
    session: Session, profile_id: UUID, running: list[tuple[ScheduledSwimPart, SwimSlot]]
) -> list[ScheduledSwim]:
    found: list[ScheduledSwim] = []
    seen: set[UUID] = set()
    for part, _slot in running:
        swim = store.swim_on(session, profile_id, part.slot_id, part.on_date)
        if swim is None or swim.id in seen:
            continue
        seen.add(swim.id)
        found.append(swim)
    found.sort(key=lambda swim: (as_utc(swim.starts_at), str(swim.id)))
    return found


def _union(
    session: Session,
    owned: list[ScheduledSwim],
    running: list[tuple[ScheduledSwimPart, SwimSlot]],
    groups: dict[int, UUID],
) -> list[tuple[int, UUID | None]]:
    """Sessions of the invitee's swims plus the invited ones, ordered by start.

    An invited session uses the inviter's group. A session only the invitee had
    keeps the group it already had.
    """
    slots: dict[int, UUID | None] = {}
    for swim in owned:
        for part in plans.parts_of(session, swim.id):
            slots.setdefault(part.slot_id, part.group_id)
    for part, _slot in running:
        slots[part.slot_id] = groups[part.slot_id]
    order: list[tuple[object, int]] = []
    for slot_id in slots:
        slot = session.get(SwimSlot, slot_id)
        order.append((slot.start_time if slot is not None else None, slot_id))
    order.sort(key=lambda item: (item[0] is None, item[0], item[1]))
    return [(slot_id, slots[slot_id]) for _start, slot_id in order]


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
