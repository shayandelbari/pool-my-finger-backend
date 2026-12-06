"""Notice reads, and the notices that ask about a swim invite or a buddy request.

Marking read does not answer a question. A question notice is resolved by the service
that answers it (accept, decline, block) or that makes it go away (a withdrawn invite,
a deleted swim, a removed request).
"""

from collections.abc import Sequence
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlmodel import Session, col, select

from app.core.page import Page
from app.core.tokens import AuthUser
from app.models._columns import utc_now
from app.models.user.notification import Notification
from app.models.user.scheduled_swim_invite import ScheduledSwimInvite
from app.notices.wire import NoticeOut

# Question notices (contract 2026-12-05). data names what they ask about.
SWIM_INVITE = "swim_invite"
BUDDY_REQUEST = "buddy_request"
INVITE_REF = "invite_id"
BUDDY_REF = "buddy_id"


def list_notices(
    session: Session, user: AuthUser, *, now: datetime | None = None
) -> Page[NoticeOut]:
    rows = session.exec(
        select(Notification)
        .where(Notification.profile_id == user.id)
        .order_by(col(Notification.created_at).desc())
    ).all()
    _expire_past_invites(session, rows, now or utc_now())
    return Page(items=[_out(row) for row in rows])


def _expire_past_invites(session: Session, rows: Sequence[Notification], now: datetime) -> None:
    """Close the invite notices for swims that are over: nobody can still accept them.

    They are resolved and read, so they leave Home without the invitee doing anything.
    """
    changed = False
    for row in rows:
        if row.kind != SWIM_INVITE or row.resolved_at is not None:
            continue
        ends = _parse_time((row.data or {}).get("ends_at"))
        if ends is not None and ends <= now:
            row.resolved_at = now
            if row.read_at is None:
                row.read_at = now
            changed = True
    if changed:
        session.flush()


def _parse_time(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def mark_read(session: Session, user: AuthUser, ids: list[UUID], *, now: datetime) -> None:
    if not ids:
        return
    rows = session.exec(
        select(Notification).where(
            Notification.profile_id == user.id, col(Notification.id).in_(ids)
        )
    ).all()
    for row in rows:
        if row.read_at is None:
            row.read_at = now
    session.flush()


def ask(
    session: Session,
    *,
    profile_id: UUID,
    kind: str,
    ref: str,
    ref_id: UUID,
    message: str,
    data: dict[str, Any],
    now: datetime,
    on_date: date | None = None,
) -> None:
    """Write a question notice, unless one is already open for the same invite or request."""
    if _open(session, kind, ref, ref_id, profile_id):
        return
    session.add(
        Notification(
            id=uuid4(),
            profile_id=profile_id,
            kind=kind,
            on_date=on_date,
            message=message,
            data={ref: str(ref_id), **data},
            created_at=now,
        )
    )
    session.flush()


def resolve(
    session: Session, kind: str, ref: str, ref_id: UUID, *, now: datetime | None = None
) -> None:
    """Close every open notice about this invite or request: it was answered or is gone."""
    for row in _open(session, kind, ref, ref_id):
        row.resolved_at = now or utc_now()
    session.flush()


def resolve_swim_invites(session: Session, swim_id: UUID, *, now: datetime | None = None) -> None:
    """Close the invite notices for a swim about to be deleted (its invites go with it)."""
    invites = session.exec(
        select(ScheduledSwimInvite).where(ScheduledSwimInvite.scheduled_swim_id == swim_id)
    ).all()
    for invite in invites:
        resolve(session, SWIM_INVITE, INVITE_REF, invite.id, now=now)


def _open(
    session: Session, kind: str, ref: str, ref_id: UUID, profile_id: UUID | None = None
) -> list[Notification]:
    # Matched in Python, not with a JSONB operator, so the SQLite tests run the same
    # code. Open question notices are few.
    query = select(Notification).where(
        Notification.kind == kind, col(Notification.resolved_at).is_(None)
    )
    if profile_id is not None:
        query = query.where(Notification.profile_id == profile_id)
    return [row for row in session.exec(query).all() if (row.data or {}).get(ref) == str(ref_id)]


def _out(row: Notification) -> NoticeOut:
    return NoticeOut(
        id=row.id,
        kind=row.kind,
        swim_id=row.swim_id,
        on_date=row.on_date,
        message=row.message,
        city_text=row.city_text,
        checked_at=row.checked_at,
        data=row.data,
        created_at=row.created_at,
        read_at=row.read_at,
        resolved_at=row.resolved_at,
    )
