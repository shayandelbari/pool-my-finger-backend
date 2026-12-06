"""Invites, and withdrawing one when a Swim Buddy connection ends."""

from datetime import date, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, func, select

from app.core.auth import get_token_verifier
from app.core.db import get_session
from app.invites.service import _group
from app.main import app
from app.models.user.profile import Profile
from app.models.user.scheduled_swim import ScheduledSwim
from app.models.user.scheduled_swim_invite import ScheduledSwimInvite
from app.models.user.scheduled_swim_part import ScheduledSwimPart
from app.models.user.swim_group import SwimGroup
from app.routers.invites import invite_now
from app.routers.notices import notice_now
from app.routers.plans import plan_now
from tests.jwt_helpers import USER_ID, FakeKeySource, make_token, make_verifier, new_private_key
from tests.models.test_user_models import add_auth_user
from tests.test_plans import BEN_ID, NOW, OTHER_ID, SWIM_ID, _at, _body, _slot, _slot_id

client = TestClient(app)
private_key = new_private_key()


@pytest.fixture
def signed_in(session: Session):
    source = FakeKeySource(private_key)
    app.dependency_overrides[get_token_verifier] = lambda: make_verifier(source)
    app.dependency_overrides[get_session] = _same(session)
    app.dependency_overrides[invite_now] = lambda: NOW
    app.dependency_overrides[plan_now] = lambda: NOW
    app.dependency_overrides[notice_now] = lambda: NOW
    add_auth_user(session, USER_ID)
    add_auth_user(session, BEN_ID)
    session.add(Profile(id=USER_ID, username="ada", display_name="Ada", timezone="America/Toronto"))
    session.add(Profile(id=BEN_ID, username="ben", display_name="Ben", timezone="America/Toronto"))
    session.commit()
    _slot(session)
    yield session
    app.dependency_overrides.clear()


def _same(session: Session):
    def override():
        yield session

    return override


def bearer(user_id: UUID = USER_ID) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(private_key, sub=str(user_id))}"}


def _buddies() -> str:
    asked = client.post("/v1/me/buddies", headers=bearer(), json={"username": "ben"})
    buddy_id = asked.json()["id"]
    client.post(f"/v1/me/buddies/{buddy_id}/accept", headers=bearer(BEN_ID))
    return buddy_id


def _plan(session: Session) -> None:
    client.put(
        f"/v1/me/planned-swims/{SWIM_ID}",
        headers=bearer(),
        json=_body(session, date(2026, 11, 30), 12, 13),
    )


def test_an_invite_can_be_accepted_into_the_group(signed_in: Session):
    buddy_id = _buddies()
    _plan(signed_in)
    sent = client.post(
        f"/v1/me/planned-swims/{SWIM_ID}/invites",
        headers=bearer(),
        json={"swim_buddy_ids": [buddy_id]},
    )
    again = client.post(
        f"/v1/me/planned-swims/{SWIM_ID}/invites",
        headers=bearer(),
        json={"swim_buddy_ids": [buddy_id]},
    )
    waiting = client.get("/v1/me/planned-swims/invites", headers=bearer(BEN_ID))
    accepted = client.post(
        f"/v1/me/planned-swims/invites/{sent.json()[0]['id']}/accept", headers=bearer(BEN_ID)
    )
    together = client.get("/v1/me/planned-swims", headers=bearer())

    assert sent.status_code == 201
    assert sent.json()[0]["from"]["username"] == "ada"
    assert sent.json()[0]["swim"]["pool_name"] == "Aviron"
    assert again.json()[0]["id"] == sent.json()[0]["id"]
    assert waiting.json()[0]["status"] == "invited"
    assert accepted.status_code == 201
    assert accepted.json()["swimming_with"][0]["username"] == "ada"
    assert together.json()["items"][0]["swimming_with"][0]["username"] == "ben"
    assert signed_in.exec(select(func.count()).select_from(ScheduledSwimInvite)).one() == 1


def test_accepting_a_swim_already_planned_joins_it(signed_in: Session):
    buddy_id = _buddies()
    _plan(signed_in)
    client.put(
        f"/v1/me/planned-swims/{OTHER_ID}",
        headers=bearer(BEN_ID),
        json=_body(signed_in, date(2026, 11, 30), 12, 13),
    )
    sent = client.post(
        f"/v1/me/planned-swims/{SWIM_ID}/invites",
        headers=bearer(),
        json={"swim_buddy_ids": [buddy_id]},
    )
    accepted = client.post(
        f"/v1/me/planned-swims/invites/{sent.json()[0]['id']}/accept", headers=bearer(BEN_ID)
    )

    assert accepted.status_code == 200
    assert accepted.json()["id"] == str(OTHER_ID)
    assert accepted.json()["swimming_with"][0]["username"] == "ada"


def test_a_decline_and_a_stranger_are_refused(signed_in: Session):
    buddy_id = _buddies()
    _plan(signed_in)
    sent = client.post(
        f"/v1/me/planned-swims/{SWIM_ID}/invites",
        headers=bearer(),
        json={"swim_buddy_ids": [buddy_id]},
    )
    invite_id = sent.json()[0]["id"]
    declined = client.post(
        f"/v1/me/planned-swims/invites/{invite_id}/decline", headers=bearer(BEN_ID)
    )
    waiting = client.get("/v1/me/planned-swims/invites", headers=bearer(BEN_ID))
    stranger = client.post(
        f"/v1/me/planned-swims/{SWIM_ID}/invites",
        headers=bearer(),
        json={"swim_buddy_ids": [str(UUID(int=9))]},
    )

    assert declined.status_code == 204
    assert waiting.json() == []
    assert stranger.status_code == 404
    assert stranger.json()["code"] == "not_buddies"


def test_blocking_withdraws_an_invite_that_is_still_open(signed_in: Session):
    buddy_id = _buddies()
    _plan(signed_in)
    sent = client.post(
        f"/v1/me/planned-swims/{SWIM_ID}/invites",
        headers=bearer(),
        json={"swim_buddy_ids": [buddy_id]},
    )
    invite_id = sent.json()[0]["id"]
    client.post(f"/v1/me/buddies/{buddy_id}/block", headers=bearer())
    waiting = client.get("/v1/me/planned-swims/invites", headers=bearer(BEN_ID))
    gone = client.post(f"/v1/me/planned-swims/invites/{invite_id}/accept", headers=bearer(BEN_ID))

    assert waiting.json() == []
    assert gone.status_code == 404
    assert gone.json()["code"] == "invite_no_longer_available"


def test_a_retried_accept_does_not_create_a_second_swim(signed_in: Session):
    buddy_id = _buddies()
    _plan(signed_in)
    sent = client.post(
        f"/v1/me/planned-swims/{SWIM_ID}/invites",
        headers=bearer(),
        json={"swim_buddy_ids": [buddy_id]},
    )
    headers = bearer(BEN_ID) | {"Idempotency-Key": "accept-ada"}
    path = f"/v1/me/planned-swims/invites/{sent.json()[0]['id']}/accept"
    first = client.post(path, headers=headers)
    second = client.post(path, headers=headers)

    assert first.status_code == 201
    assert second.status_code == 201
    assert second.json()["id"] == first.json()["id"]


def test_two_inviters_at_one_session_get_separate_groups(signed_in: Session):
    # People who don't know each other can swim in the same session: groups follow the
    # inviter's own swim, never the session.
    start = datetime(2026, 11, 30, 17, tzinfo=NOW.tzinfo)
    slot_id = _slot_id(signed_in)
    swims = []
    for owner in (USER_ID, BEN_ID):
        swim = ScheduledSwim(
            id=uuid4(),
            profile_id=owner,
            on_date=date(2026, 11, 30),
            starts_at=start,
            ends_at=start + timedelta(hours=1),
        )
        signed_in.add(swim)
        signed_in.add(
            ScheduledSwimPart(
                scheduled_swim_id=swim.id,
                position=1,
                slot_id=slot_id,
                profile_id=owner,
                on_date=date(2026, 11, 30),
            )
        )
        swims.append(swim)
    signed_in.flush()
    first, second = (_group(signed_in, swim) for swim in swims)

    assert first.id != second.id
    assert _group(signed_in, swims[0]).id == first.id


def _together(session: Session) -> str:
    buddy_id = _buddies()
    _plan(session)
    sent = client.post(
        f"/v1/me/planned-swims/{SWIM_ID}/invites",
        headers=bearer(),
        json={"swim_buddy_ids": [buddy_id]},
    )
    accepted = client.post(
        f"/v1/me/planned-swims/invites/{sent.json()[0]['id']}/accept", headers=bearer(BEN_ID)
    )
    return accepted.json()["id"]


def test_the_organizer_cancelling_leaves_the_group_and_tells_the_others(signed_in: Session):
    bens_swim = _together(signed_in)

    cancelled = client.delete(f"/v1/me/planned-swims/{SWIM_ID}", headers=bearer())
    ben = client.get("/v1/me/planned-swims", headers=bearer(BEN_ID))
    notices = client.get("/v1/me/notifications", headers=bearer(BEN_ID))

    assert cancelled.status_code == 204
    assert ben.json()["items"][0]["id"] == bens_swim
    assert ben.json()["items"][0]["swimming_with"] == []
    left = [item for item in notices.json()["items"] if item["kind"] == "swim_buddy_left"]
    assert left[0]["swim_id"] == bens_swim
    assert left[0]["data"]["username"] == "ada"
    assert signed_in.exec(select(func.count()).select_from(SwimGroup)).one() == 0


def test_changing_your_own_time_leaves_the_group(signed_in: Session):
    _together(signed_in)

    moved = client.patch(
        f"/v1/me/planned-swims/{SWIM_ID}",
        headers=bearer(),
        json={"starts_at": _at(date(2026, 11, 30), 12, 15).isoformat()},
    )
    notices = client.get("/v1/me/notifications", headers=bearer(BEN_ID))

    assert moved.status_code == 200
    assert moved.json()["swimming_with"] == []
    assert "swim_buddy_left" in [item["kind"] for item in notices.json()["items"]]


# Question notices (2026-12-05): an invite asks the invitee until it's answered or gone.


def _invite(session: Session) -> tuple[str, str]:
    buddy_id = _buddies()
    _plan(session)
    sent = client.post(
        f"/v1/me/planned-swims/{SWIM_ID}/invites",
        headers=bearer(),
        json={"swim_buddy_ids": [buddy_id]},
    )
    return buddy_id, sent.json()[0]["id"]


def _invite_notices(user_id: UUID = BEN_ID) -> list[dict]:
    items = client.get("/v1/me/notifications", headers=bearer(user_id)).json()["items"]
    return [item for item in items if item["kind"] == "swim_invite"]


def test_an_invite_asks_the_invitee_once(signed_in: Session):
    buddy_id, invite_id = _invite(signed_in)
    client.post(
        f"/v1/me/planned-swims/{SWIM_ID}/invites",
        headers=bearer(),
        json={"swim_buddy_ids": [buddy_id]},
    )

    notices = _invite_notices()

    assert len(notices) == 1
    assert notices[0]["data"]["invite_id"] == invite_id
    assert notices[0]["data"]["username"] == "ada"
    assert notices[0]["data"]["display_name"] == "Ada"
    assert notices[0]["data"]["pool_name"]
    assert isinstance(notices[0]["data"]["pool_id"], int)
    assert notices[0]["swim_id"] is None
    assert notices[0]["on_date"] == "2026-11-30"
    assert notices[0]["message"].startswith("Ada invited you to swim at ")
    assert notices[0]["resolved_at"] is None
    assert _invite_notices(USER_ID) == []


def test_accepting_or_declining_an_invite_resolves_its_notice(signed_in: Session):
    _buddy_id, invite_id = _invite(signed_in)
    client.post(f"/v1/me/planned-swims/invites/{invite_id}/decline", headers=bearer(BEN_ID))

    assert _invite_notices()[0]["resolved_at"] is not None


def test_an_accepted_invite_resolves_its_notice(signed_in: Session):
    _buddy_id, invite_id = _invite(signed_in)
    client.post(f"/v1/me/planned-swims/invites/{invite_id}/accept", headers=bearer(BEN_ID))

    assert _invite_notices()[0]["resolved_at"] is not None


def test_a_cancelled_swim_resolves_the_invite_notice(signed_in: Session):
    buddy_id, _invite_id = _invite(signed_in)
    client.delete(f"/v1/me/planned-swims/{SWIM_ID}", headers=bearer())
    assert _invite_notices()[0]["resolved_at"] is not None


def test_blocking_resolves_the_invite_notice(signed_in: Session):
    buddy_id, _invite_id = _invite(signed_in)
    client.post(f"/v1/me/buddies/{buddy_id}/block", headers=bearer())
    assert _invite_notices()[0]["resolved_at"] is not None


def test_an_invite_to_a_swim_that_is_over_closes_by_itself(signed_in: Session):
    _buddy_id, _invite_id = _invite(signed_in)
    assert _invite_notices()[0]["resolved_at"] is None

    app.dependency_overrides[notice_now] = lambda: NOW + timedelta(days=1)
    notice = _invite_notices()[0]

    assert notice["resolved_at"] is not None
    assert notice["read_at"] is not None


def test_the_invites_list_leaves_out_swims_that_are_over(signed_in: Session):
    _buddy_id, _invite_id = _invite(signed_in)
    assert len(client.get("/v1/me/planned-swims/invites", headers=bearer(BEN_ID)).json()) == 1

    app.dependency_overrides[invite_now] = lambda: NOW + timedelta(days=1)

    assert client.get("/v1/me/planned-swims/invites", headers=bearer(BEN_ID)).json() == []
