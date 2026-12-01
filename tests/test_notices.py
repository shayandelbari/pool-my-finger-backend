"""The notification list and mark-read. Mark-read does not resolve a question."""

from datetime import UTC, datetime
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.auth import get_token_verifier
from app.core.db import get_session
from app.main import app
from app.models.user.notification import Notification
from app.models.user.profile import Profile
from app.routers.notices import notice_now
from tests.jwt_helpers import USER_ID, FakeKeySource, make_token, make_verifier, new_private_key
from tests.models.test_user_models import add_auth_user

client = TestClient(app)
private_key = new_private_key()
NOW = datetime(2026, 11, 30, 15, 0, tzinfo=UTC)
OLDER = datetime(2026, 11, 30, 14, 0, tzinfo=UTC)
NEWER = datetime(2026, 11, 30, 16, 0, tzinfo=UTC)
MINE = UUID("80000000-0000-0000-0000-000000000001")
ALSO = UUID("80000000-0000-0000-0000-000000000002")
THEIRS = UUID("80000000-0000-0000-0000-000000000003")
BEN_ID = UUID("80000000-0000-0000-0000-0000000000b1")


@pytest.fixture
def signed_in(session: Session):
    source = FakeKeySource(private_key)
    app.dependency_overrides[get_token_verifier] = lambda: make_verifier(source)
    app.dependency_overrides[get_session] = _same(session)
    app.dependency_overrides[notice_now] = lambda: NOW
    add_auth_user(session, USER_ID)
    add_auth_user(session, BEN_ID)
    session.add(Profile(id=USER_ID, username="ada", timezone="America/Toronto"))
    session.add(Profile(id=BEN_ID, username="ben", timezone="America/Toronto"))
    session.commit()
    session.add(_notice(MINE, USER_ID, OLDER, "Older."))
    session.add(_notice(ALSO, USER_ID, NEWER, "Newer."))
    session.add(_notice(THEIRS, BEN_ID, NEWER, "Not yours."))
    session.commit()
    yield session
    app.dependency_overrides.clear()


def _same(session: Session):
    def override():
        yield session

    return override


def bearer(user_id: UUID = USER_ID) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(private_key, sub=str(user_id))}"}


def _notice(notice_id: UUID, profile_id: UUID, created_at: datetime, message: str) -> Notification:
    return Notification(
        id=notice_id,
        profile_id=profile_id,
        kind="calendar_event_deleted",
        message=message,
        created_at=created_at,
    )


def test_notices_are_newest_first_and_only_the_callers(signed_in: Session):
    listed = client.get("/v1/me/notifications", headers=bearer())

    body = listed.json()
    assert listed.status_code == 200
    assert body["next_cursor"] is None
    assert [item["id"] for item in body["items"]] == [str(ALSO), str(MINE)]
    assert body["items"][0]["kind"] == "calendar_event_deleted"
    assert body["items"][0]["read_at"] is None
    assert body["items"][0]["resolved_at"] is None


def test_mark_read_sets_read_at_and_leaves_the_question_open(signed_in: Session):
    marked = client.post(
        "/v1/me/notifications/read",
        headers=bearer(),
        json={"ids": [str(MINE), str(THEIRS)]},
    )
    mine = signed_in.get(Notification, MINE)
    theirs = signed_in.get(Notification, THEIRS)
    listed = client.get("/v1/me/notifications", headers=bearer())

    assert marked.status_code == 204
    assert mine is not None and mine.read_at is not None
    assert mine.read_at.replace(tzinfo=UTC) == NOW and mine.resolved_at is None
    assert theirs is not None and theirs.read_at is None
    read = next(item for item in listed.json()["items"] if item["id"] == str(MINE))
    assert read["read_at"].startswith("2026-11-30T15:00:00")
    assert read["resolved_at"] is None
