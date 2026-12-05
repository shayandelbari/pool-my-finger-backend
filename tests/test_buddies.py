"""Swim Buddy routes, including a block the other person cannot see."""

from datetime import UTC, datetime
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, func, select

from app.buddies import service
from app.core.auth import get_token_verifier
from app.core.db import get_session
from app.main import app
from app.models.user.profile import Profile
from app.models.user.swim_buddy import SwimBuddy
from app.routers.buddies import buddy_now
from tests.jwt_helpers import USER_ID, FakeKeySource, make_token, make_verifier, new_private_key
from tests.models.test_user_models import add_auth_user

client = TestClient(app)
private_key = new_private_key()
NOW = datetime(2026, 11, 30, 15, 0, tzinfo=UTC)
BEN_ID = UUID("30000000-0000-0000-0000-000000000002")
CARA_ID = UUID("30000000-0000-0000-0000-000000000003")
DAN_ID = UUID("30000000-0000-0000-0000-000000000004")


@pytest.fixture
def signed_in(session: Session):
    source = FakeKeySource(private_key)
    app.dependency_overrides[get_token_verifier] = lambda: make_verifier(source)
    app.dependency_overrides[get_session] = _same(session)
    app.dependency_overrides[buddy_now] = lambda: NOW
    for user_id, username in (
        (USER_ID, "ada"),
        (BEN_ID, "ben"),
        (CARA_ID, "cara"),
        (DAN_ID, "dan"),
    ):
        add_auth_user(session, user_id)
        session.add(
            Profile(
                id=user_id,
                username=username,
                display_name=username.title(),
                timezone="America/Toronto",
            )
        )
    session.commit()
    yield session
    app.dependency_overrides.clear()


def _same(session: Session):
    def override():
        yield session

    return override


def bearer(user_id: UUID = USER_ID) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(private_key, sub=str(user_id))}"}


def test_a_request_is_incoming_for_them_and_accepts_the_other_way(signed_in: Session):
    created = client.post("/v1/me/buddies", headers=bearer(), json={"username": "Ben"})
    waiting = client.get("/v1/me/buddies", headers=bearer(BEN_ID))
    accepted = client.post("/v1/me/buddies", headers=bearer(BEN_ID), json={"username": "ada"})

    assert created.status_code == 201
    assert created.json()["status"] == "pending_outgoing"
    assert created.json()["username"] == "ben"
    assert waiting.json()[0]["status"] == "pending_incoming"
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"
    assert accepted.json()["id"] == created.json()["id"]


def test_a_declined_request_stays_pending_for_the_sender(signed_in: Session):
    created = client.post("/v1/me/buddies", headers=bearer(), json={"username": "ben"})
    buddy_id = created.json()["id"]

    declined = client.post(f"/v1/me/buddies/{buddy_id}/decline", headers=bearer(BEN_ID))
    sender = client.get("/v1/me/buddies", headers=bearer())
    decliner = client.get("/v1/me/buddies", headers=bearer(BEN_ID))

    assert declined.status_code == 204
    assert sender.json()[0]["status"] == "pending_outgoing"
    assert decliner.json() == []


def test_a_block_is_invisible_and_matches_a_request_already_sent(signed_in: Session):
    ada_ben = client.post("/v1/me/buddies", headers=bearer(), json={"username": "ben"})
    buddy_id = ada_ben.json()["id"]
    client.post(f"/v1/me/buddies/{buddy_id}/block", headers=bearer(BEN_ID))
    cara_dan = client.post("/v1/me/buddies", headers=bearer(CARA_ID), json={"username": "dan"})
    assert cara_dan.status_code == 201

    blocked_again = client.post("/v1/me/buddies", headers=bearer(), json={"username": "ben"})
    sent_again = client.post("/v1/me/buddies", headers=bearer(CARA_ID), json={"username": "dan"})
    blocker = client.get("/v1/me/buddies", headers=bearer(BEN_ID))
    blocked = client.get("/v1/me/buddies", headers=bearer())

    assert blocked_again.status_code == sent_again.status_code == 409
    assert blocked_again.json()["code"] == sent_again.json()["code"] == "request_already_sent"
    assert blocker.json()[0]["status"] == "blocked"
    assert blocked.json()[0]["status"] == "pending_outgoing"
    assert blocked.json()[0]["username"] == "ben"


def test_asking_again_after_a_decline_looks_like_a_request_still_waiting(signed_in: Session):
    created = client.post("/v1/me/buddies", headers=bearer(), json={"username": "ben"})
    client.post(f"/v1/me/buddies/{created.json()['id']}/decline", headers=bearer(BEN_ID))
    client.post("/v1/me/buddies", headers=bearer(CARA_ID), json={"username": "dan"})

    declined_again = client.post("/v1/me/buddies", headers=bearer(), json={"username": "ben"})
    waiting_again = client.post("/v1/me/buddies", headers=bearer(CARA_ID), json={"username": "dan"})

    assert declined_again.status_code == waiting_again.status_code == 409
    assert declined_again.json()["code"] == waiting_again.json()["code"] == "request_already_sent"


def test_a_blocked_buddy_sees_the_same_as_after_a_removal(signed_in: Session):
    created = client.post("/v1/me/buddies", headers=bearer(), json={"username": "ben"})
    buddy_id = created.json()["id"]
    client.post(f"/v1/me/buddies/{buddy_id}/accept", headers=bearer(BEN_ID))
    client.post(f"/v1/me/buddies/{buddy_id}/block", headers=bearer(BEN_ID))

    hidden = client.get("/v1/me/buddies", headers=bearer())
    asked = client.post("/v1/me/buddies", headers=bearer(), json={"username": "ben"})
    asked_twice = client.post("/v1/me/buddies", headers=bearer(), json={"username": "ben"})
    blocker = client.get("/v1/me/buddies", headers=bearer(BEN_ID))

    assert hidden.json() == []
    assert asked.status_code == 201
    assert asked.json()["status"] == "pending_outgoing"
    assert asked_twice.json()["code"] == "request_already_sent"
    assert blocker.json()[0]["status"] == "blocked"


def test_the_daily_request_limit_counts_who_asked_today(
    signed_in: Session, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(service, "BUDDY_REQUESTS_PER_DAY", 1)
    first = client.post("/v1/me/buddies", headers=bearer(), json={"username": "ben"})
    second = client.post("/v1/me/buddies", headers=bearer(), json={"username": "cara"})

    assert first.status_code == 201
    assert second.status_code == 429
    assert second.json()["code"] == "daily_limit_reached"


def test_a_retried_post_returns_the_first_answer(signed_in: Session):
    headers = bearer() | {"Idempotency-Key": "ask-ben"}
    first = client.post("/v1/me/buddies", headers=headers, json={"username": "ben"})
    second = client.post("/v1/me/buddies", headers=headers, json={"username": "ben"})
    count = signed_in.exec(select(func.count()).select_from(SwimBuddy)).one()

    assert first.status_code == 201
    assert second.status_code == 201
    assert second.json()["id"] == first.json()["id"]
    assert count == 1


def test_missing_unknown_and_yourself(signed_in: Session):
    missing = client.post("/v1/me/buddies", headers=bearer(), json={"username": "nobody"})
    yourself = client.post("/v1/me/buddies", headers=bearer(), json={"username": "ada"})
    created = client.post("/v1/me/buddies", headers=bearer(), json={"username": "ben"})
    stranger = client.post(f"/v1/me/buddies/{created.json()['id']}/accept", headers=bearer(CARA_ID))

    assert missing.status_code == 404
    assert missing.json()["code"] == "user_not_found"
    assert yourself.status_code == 422
    assert yourself.json()["code"] == "cannot_add_yourself"
    assert stranger.status_code == 404
    assert stranger.json()["code"] == "request_no_longer_available"


def test_unblocking_lets_either_person_ask_again(signed_in: Session):
    created = client.post("/v1/me/buddies", headers=bearer(), json={"username": "ben"})
    buddy_id = created.json()["id"]
    client.post(f"/v1/me/buddies/{buddy_id}/block", headers=bearer())
    removed = client.delete(f"/v1/me/buddies/{buddy_id}/block", headers=bearer())
    again = client.post("/v1/me/buddies", headers=bearer(BEN_ID), json={"username": "ada"})

    assert removed.status_code == 204
    assert again.status_code == 201


def test_removing_a_connection_is_204_when_it_is_already_gone(signed_in: Session):
    created = client.post("/v1/me/buddies", headers=bearer(), json={"username": "ben"})
    buddy_id = created.json()["id"]
    client.post(f"/v1/me/buddies/{buddy_id}/accept", headers=bearer(BEN_ID))

    once = client.delete(f"/v1/me/buddies/{buddy_id}", headers=bearer())
    twice = client.delete(f"/v1/me/buddies/{buddy_id}", headers=bearer())
    taken = client.post("/v1/me/buddies", headers=bearer(), json={"username": "ben"})
    client.post(f"/v1/me/buddies/{taken.json()['id']}/accept", headers=bearer(BEN_ID))
    duplicate = client.post("/v1/me/buddies", headers=bearer(), json={"username": "ben"})

    assert once.status_code == 204
    assert twice.status_code == 204
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "already_buddies"


# Question notices (2026-12-05): a request asks the other person until it's answered or gone.


def _request_notices(user_id: UUID = BEN_ID) -> list[dict]:
    items = client.get("/v1/me/notifications", headers=bearer(user_id)).json()["items"]
    return [item for item in items if item["kind"] == "buddy_request"]


def test_a_request_asks_the_other_person(signed_in: Session):
    created = client.post("/v1/me/buddies", headers=bearer(), json={"username": "ben"})

    notices = _request_notices()

    assert len(notices) == 1
    assert notices[0]["data"] == {
        "buddy_id": created.json()["id"],
        "username": "ada",
        "display_name": "Ada",
    }
    assert notices[0]["message"] == "Ada wants to be your Swim Buddy."
    assert notices[0]["swim_id"] is None
    assert notices[0]["resolved_at"] is None
    assert _request_notices(USER_ID) == []


@pytest.mark.parametrize("answer", ["accept", "decline", "block"])
def test_answering_a_request_resolves_its_notice(signed_in: Session, answer: str):
    created = client.post("/v1/me/buddies", headers=bearer(), json={"username": "ben"})
    client.post(f"/v1/me/buddies/{created.json()['id']}/{answer}", headers=bearer(BEN_ID))

    assert _request_notices()[0]["resolved_at"] is not None


def test_asking_back_or_withdrawing_resolves_the_notice(signed_in: Session):
    client.post("/v1/me/buddies", headers=bearer(), json={"username": "ben"})
    client.post("/v1/me/buddies", headers=bearer(BEN_ID), json={"username": "ada"})
    assert _request_notices()[0]["resolved_at"] is not None

    created = client.post("/v1/me/buddies", headers=bearer(CARA_ID), json={"username": "dan"})
    client.delete(f"/v1/me/buddies/{created.json()['id']}", headers=bearer(CARA_ID))
    assert _request_notices(DAN_ID)[0]["resolved_at"] is not None


def test_a_request_to_someone_who_blocked_you_asks_nothing(signed_in: Session):
    created = client.post("/v1/me/buddies", headers=bearer(), json={"username": "ben"})
    buddy_id = created.json()["id"]
    client.post(f"/v1/me/buddies/{buddy_id}/block", headers=bearer(BEN_ID))
    client.delete(f"/v1/me/buddies/{buddy_id}", headers=bearer())
    client.post("/v1/me/buddies", headers=bearer(), json={"username": "ben"})

    assert all(notice["resolved_at"] is not None for notice in _request_notices())
