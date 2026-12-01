"""Notice reads. Marking read does not answer a question."""

from datetime import datetime
from uuid import UUID

from sqlmodel import Session, col, select

from app.core.page import Page
from app.core.tokens import AuthUser
from app.models.user.notification import Notification
from app.notices.wire import NoticeOut


def list_notices(session: Session, user: AuthUser) -> Page[NoticeOut]:
    rows = session.exec(
        select(Notification)
        .where(Notification.profile_id == user.id)
        .order_by(col(Notification.created_at).desc())
    ).all()
    return Page(items=[_out(row) for row in rows])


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
