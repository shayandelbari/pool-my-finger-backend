"""Swim Buddy requests and answers. Takes a session and does not commit."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlmodel import Session

from app.buddies import store
from app.buddies.wire import BuddyOut, BuddyView
from app.core.errors import APIError
from app.core.limits import BUDDY_REQUESTS_PER_DAY
from app.core.tokens import AuthUser
from app.models.user.profile import Profile
from app.models.user.swim_buddy import BuddyStatus, SwimBuddy
from app.notices.service import BUDDY_REF, BUDDY_REQUEST, ask, resolve
from app.profiles import store as profiles


def list_buddies(session: Session, user: AuthUser) -> list[BuddyOut]:
    shown = []
    for row in store.list_for(session, user.id):
        buddy = _out(session, row, user.id)
        if buddy is not None:
            shown.append(buddy)
    shown.sort(key=lambda buddy: buddy.since, reverse=True)
    return shown


def request_buddy(
    session: Session, user: AuthUser, username: str, *, now: datetime
) -> tuple[int, BuddyOut]:
    me = _me(session, user)
    them = store.find_username(session, username)
    if them is None:
        raise APIError(404, "user_not_found", "No one uses that username.")
    if them.id == me.id:
        raise APIError(422, "cannot_add_yourself", "You can't add yourself.")
    low, high = _ordered(me.id, them.id)
    row = store.find_pair(session, low, high)
    if row is None:
        _require_daily(session, me, now)
        row = SwimBuddy(
            id=uuid4(),
            user_low_id=low,
            user_high_id=high,
            requested_by=me.id,
            status=BuddyStatus.PENDING,
            requested_at=now,
        )
        session.add(row)
        session.flush()
        _ask_them(session, row, me, now)
        return 201, _must(session, row, me.id)
    return _existing(session, me, row, now)


def accept_buddy(
    session: Session, user: AuthUser, buddy_id: UUID, *, now: datetime
) -> tuple[int, BuddyOut]:
    row = _pair(session, buddy_id, user.id)
    if row.status != BuddyStatus.PENDING or row.requested_by == user.id:
        raise APIError(404, "request_no_longer_available", "That request is no longer available.")
    _accept(row, now)
    session.flush()
    resolve(session, BUDDY_REQUEST, BUDDY_REF, row.id, now=now)
    return 200, _must(session, row, user.id)


def decline_buddy(session: Session, user: AuthUser, buddy_id: UUID, *, now: datetime) -> None:
    row = _pair(session, buddy_id, user.id)
    if row.status == BuddyStatus.BLOCKED and row.blocked_by != user.id:
        raise APIError(404, "request_no_longer_available", "That request is no longer available.")
    if row.status != BuddyStatus.PENDING or row.requested_by == user.id:
        raise APIError(404, "request_no_longer_available", "That request is no longer available.")
    row.status = BuddyStatus.DECLINED
    row.declined_count += 1
    row.responded_at = now
    session.flush()
    resolve(session, BUDDY_REQUEST, BUDDY_REF, row.id, now=now)


def block_buddy(session: Session, user: AuthUser, buddy_id: UUID, *, now: datetime) -> None:
    row = _pair(session, buddy_id, user.id)
    if row.status == BuddyStatus.BLOCKED and row.blocked_by != user.id:
        return
    from app.invites.service import withdraw_open

    withdraw_open(session, row.id, now=now)
    resolve(session, BUDDY_REQUEST, BUDDY_REF, row.id, now=now)
    if row.status == BuddyStatus.BLOCKED:
        return
    other = row.user_high_id if row.user_low_id == user.id else row.user_low_id
    if not (row.status == BuddyStatus.PENDING and row.requested_by == other):
        # Only someone whose request was still waiting keeps seeing it as sent. For
        # anyone else (an accepted buddy, a declined request) the row disappears, as
        # after a removal: nothing tells them they were blocked.
        row.requested_by = user.id
    row.status = BuddyStatus.BLOCKED
    row.blocked_by = user.id
    row.responded_at = now
    session.flush()


def unblock_buddy(session: Session, user: AuthUser, buddy_id: UUID) -> None:
    row = _pair(session, buddy_id, user.id)
    if row.blocked_by != user.id:
        raise APIError(404, "request_no_longer_available", "That request is no longer available.")
    session.delete(row)
    session.flush()


def remove_buddy(session: Session, user: AuthUser, buddy_id: UUID) -> None:
    row = store.get_buddy(session, buddy_id)
    if row is None:
        return
    if user.id not in (row.user_low_id, row.user_high_id):
        raise APIError(404, "not_found", "That connection wasn't found.")
    if row.status == BuddyStatus.BLOCKED and row.blocked_by != user.id:
        return
    from app.invites.service import withdraw_open

    withdraw_open(session, row.id)
    resolve(session, BUDDY_REQUEST, BUDDY_REF, row.id)
    session.delete(row)
    session.flush()


def _existing(session: Session, me: Profile, row: SwimBuddy, now: datetime) -> tuple[int, BuddyOut]:
    if row.status == BuddyStatus.ACCEPTED:
        raise APIError(409, "already_buddies", "You're already Swim Buddies.")
    if row.status == BuddyStatus.BLOCKED and row.blocked_by != me.id:
        # Blocked: answer exactly as for a request that is sent and waiting.
        if row.requested_by == me.id:
            raise APIError(409, "request_already_sent", "You already asked them.")
        _require_daily(session, me, now)
        row.requested_by = me.id
        row.requested_at = now
        session.flush()
        return 201, _must(session, row, me.id)
    if row.status == BuddyStatus.BLOCKED:
        return 200, _must(session, row, me.id)
    if row.requested_by == me.id and row.status in (BuddyStatus.PENDING, BuddyStatus.DECLINED):
        # A declined request still looks pending to its sender, so asking again gets the
        # same answer as a request that is still waiting (decided 2026-11-30).
        raise APIError(409, "request_already_sent", "You already asked them.")
    if row.status == BuddyStatus.PENDING:
        _accept(row, now)
        session.flush()
        resolve(session, BUDDY_REQUEST, BUDDY_REF, row.id, now=now)
        return 200, _must(session, row, me.id)
    _require_daily(session, me, now)
    row.status = BuddyStatus.PENDING
    row.requested_by = me.id
    row.requested_at = now
    row.responded_at = None
    row.blocked_by = None
    session.flush()
    _ask_them(session, row, me, now)
    return 201, _must(session, row, me.id)


def _ask_them(session: Session, row: SwimBuddy, me: Profile, now: datetime) -> None:
    """The other person's buddy_request notice: Accept, Decline or Block.

    Not written for a request to someone who blocked the sender: to the sender that
    request only looks sent.
    """
    them = row.user_high_id if row.user_low_id == me.id else row.user_low_id
    ask(
        session,
        profile_id=them,
        kind=BUDDY_REQUEST,
        ref=BUDDY_REF,
        ref_id=row.id,
        message=f"{me.display_name or me.username} wants to be your Swim Buddy.",
        data={"username": me.username, "display_name": me.display_name},
        now=now,
    )


def _accept(row: SwimBuddy, now: datetime) -> None:
    row.status = BuddyStatus.ACCEPTED
    row.responded_at = now
    row.blocked_by = None


def _require_daily(session: Session, me: Profile, now: datetime) -> None:
    start = _day_start(now, me.timezone)
    if store.requests_since(session, me.id, start) >= BUDDY_REQUESTS_PER_DAY:
        raise APIError(
            429,
            "daily_limit_reached",
            "You've sent enough requests for today.",
            headers={"Retry-After": str(_retry_after(now, me.timezone))},
        )


def _me(session: Session, user: AuthUser) -> Profile:
    profile = profiles.get_profile(session, user.id)
    if profile is None:
        raise APIError(404, "profile_missing", "Finish setting up your profile.")
    return profile


def _pair(session: Session, buddy_id: UUID, caller: UUID) -> SwimBuddy:
    row = store.get_buddy(session, buddy_id)
    if row is None or caller not in (row.user_low_id, row.user_high_id):
        raise APIError(404, "request_no_longer_available", "That request is no longer available.")
    return row


def _out(session: Session, row: SwimBuddy, caller: UUID) -> BuddyOut | None:
    status = _view(row, caller)
    if status is None:
        return None
    other_id = row.user_high_id if row.user_low_id == caller else row.user_low_id
    other = session.get(Profile, other_id)
    if other is None:
        return None
    since = row.requested_at
    if row.status == BuddyStatus.ACCEPTED and row.responded_at is not None:
        since = row.responded_at
    return BuddyOut(
        id=row.id,
        username=other.username,
        display_name=other.display_name,
        status=status,
        since=since,
    )


def _must(session: Session, row: SwimBuddy, caller: UUID) -> BuddyOut:
    buddy = _out(session, row, caller)
    if buddy is None:
        raise APIError(404, "request_no_longer_available", "That request is no longer available.")
    return buddy


def _view(row: SwimBuddy, caller: UUID) -> BuddyView | None:
    if row.status == BuddyStatus.ACCEPTED:
        return BuddyView.ACCEPTED
    if row.status == BuddyStatus.BLOCKED:
        if row.blocked_by == caller:
            return BuddyView.BLOCKED
        return BuddyView.PENDING_OUTGOING if row.requested_by == caller else None
    if row.status == BuddyStatus.DECLINED:
        if row.requested_by == caller:
            return BuddyView.PENDING_OUTGOING
        return None
    if row.requested_by == caller:
        return BuddyView.PENDING_OUTGOING
    return BuddyView.PENDING_INCOMING


def _ordered(left: UUID, right: UUID) -> tuple[UUID, UUID]:
    return (left, right) if left < right else (right, left)


def _day_start(now: datetime, timezone: str) -> datetime:
    local = now.astimezone(ZoneInfo(timezone))
    start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return start.astimezone(UTC)


def _retry_after(now: datetime, timezone: str) -> int:
    local = now.astimezone(ZoneInfo(timezone))
    tomorrow = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(1, int((tomorrow - local).total_seconds()))
