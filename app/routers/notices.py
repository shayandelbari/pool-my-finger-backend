"""Notification list and mark-read."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.auth import CurrentUserDep
from app.core.db import SessionDep
from app.core.page import Page
from app.notices.service import list_notices, mark_read
from app.notices.wire import NoticeOut, ReadIn

router = APIRouter(prefix="/me/notifications", tags=["notifications"])


def notice_now() -> datetime:
    """The clock for read_at. Tests override this."""
    return datetime.now(UTC)


@router.get("", response_model=Page[NoticeOut])
def get_notices(
    user: CurrentUserDep,
    session: SessionDep,
    now: Annotated[datetime, Depends(notice_now)],
    cursor: Annotated[str | None, Query()] = None,
) -> Page[NoticeOut]:
    """The caller's notices, newest first, one page.

    An invite to a swim that is already over is closed here (resolved and read).
    """
    _ = cursor
    page = list_notices(session, user, now=now)
    session.commit()
    return page


@router.post("/read", status_code=204)
def post_read(
    body: ReadIn,
    user: CurrentUserDep,
    session: SessionDep,
    now: Annotated[datetime, Depends(notice_now)],
) -> None:
    """Set read_at on the caller's notices. It does not resolve a question."""
    mark_read(session, user, body.ids, now=now)
    session.commit()
