"""Weekly leaderboards, against the in-memory database."""

from collections.abc import Iterator
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.auth import get_token_verifier
from app.core.db import get_session
from app.core.limits import PUBLIC_BOARD_SIZE
from app.main import app
from app.models.user.profile import Profile
from app.models.user.swim_buddy import BuddyStatus, SwimBuddy
from app.models.user.swim_session import SwimSession
from app.routers.leaderboards import leaderboard_now
from tests.jwt_helpers import USER_ID, FakeKeySource, make_token, make_verifier, new_private_key
from tests.models.test_user_models import add_auth_user

client = TestClient(app)
private_key = new_private_key()
# A Thursday. This week's board started Monday 30 Nov at 00:00 in Montréal (05:00 UTC).
NOW = datetime(2026, 12, 3, 15, 0, tzinfo=UTC)
THIS_WEEK = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
# Sunday 29 Nov at 23:00 in Montréal: last week, although it's already Monday in UTC.
LAST_WEEK = datetime(2026, 11, 30, 4, 0, tzinfo=UTC)
BEN_ID = UUID("70000000-0000-0000-0000-000000000002")
CARA_ID = UUID("70000000-0000-0000-0000-000000000003")
DAN_ID = UUID("70000000-0000-0000-0000-000000000004")
EVE_ID = UUID("70000000-0000-0000-0000-000000000005")


@pytest.fixture
def signed_in(session: Session) -> Iterator[Session]:
    source = FakeKeySource(private_key)
    app.dependency_overrides[get_token_verifier] = lambda: make_verifier(source)
    app.dependency_overrides[get_session] = _same_session(session)
    app.dependency_overrides[leaderboard_now] = lambda: NOW
    for user_id, username in (
        (USER_ID, "ada"),
        (BEN_ID, "ben"),
        (CARA_ID, "cara"),
        (DAN_ID, "dan"),
        (EVE_ID, "eve"),
    ):
        _person(session, user_id, username, display_name=username.title())
    session.commit()
    yield session
    app.dependency_overrides.clear()


def _same_session(session: Session):
    def override() -> Iterator[Session]:
        yield session

    return override


def bearer(user_id: UUID = USER_ID) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(private_key, sub=str(user_id))}"}


def _person(
    session: Session, user_id: UUID, username: str, *, display_name: str | None = None
) -> None:
    add_auth_user(session, user_id)
    session.add(
        Profile(
            id=user_id, username=username, display_name=display_name, timezone="America/Toronto"
        )
    )


def _opt_in(session: Session, *user_ids: UUID, buddies: bool = False, public: bool = False) -> None:
    for user_id in user_ids:
        profile = session.get(Profile, user_id)
        assert profile is not None
        profile.on_leaderboards = buddies
        profile.on_public_leaderboard = public
        session.add(profile)
    session.commit()


def _buddies(
    session: Session, one: UUID, other: UUID, status: BuddyStatus = BuddyStatus.ACCEPTED
) -> None:
    low, high = sorted((one, other))
    session.add(
        SwimBuddy(id=uuid4(), user_low_id=low, user_high_id=high, requested_by=one, status=status)
    )
    session.commit()


def _swim(
    session: Session,
    user_id: UUID,
    meters: int,
    *,
    when: datetime = THIS_WEEK,
    health: bool = True,
) -> None:
    session.add(
        SwimSession(
            id=uuid4(),
            profile_id=user_id,
            started_at=when,
            is_health_kit=health,
            total_meters=meters,
        )
    )
    session.commit()


def _rows(response) -> list[tuple[int, str, int]]:
    return [
        (row["rank"], row["name"], row["distance_meters"]) for row in response.json()["entries"]
    ]


def test_a_board_you_have_not_joined_is_not_on_board(signed_in: Session):
    buddies = client.get("/v1/me/leaderboards/buddies", headers=bearer())
    public = client.get("/v1/me/leaderboards/public", headers=bearer())

    assert buddies.status_code == 409
    assert buddies.json()["code"] == "not_on_board"
    assert public.status_code == 409
    assert public.json()["code"] == "not_on_board"


def test_an_unknown_board_is_a_validation_error(signed_in: Session):
    response = client.get("/v1/me/leaderboards/friends", headers=bearer())

    assert response.status_code == 422


def test_the_buddies_board_counts_every_swim_of_opted_in_buddies(signed_in: Session):
    _opt_in(signed_in, USER_ID, BEN_ID, DAN_ID, EVE_ID, buddies=True)
    _buddies(signed_in, USER_ID, BEN_ID)
    _buddies(signed_in, USER_ID, CARA_ID)  # accepted, but Cara hasn't opted in
    _buddies(signed_in, USER_ID, DAN_ID, BuddyStatus.PENDING)
    _buddies(signed_in, USER_ID, EVE_ID)  # opted in, no swims this week
    _swim(signed_in, USER_ID, 1500)
    _swim(signed_in, USER_ID, 5000, health=False)  # logged by hand: counts here (2026-12-05)
    _swim(signed_in, BEN_ID, 2000)
    _swim(signed_in, BEN_ID, 3000, when=LAST_WEEK)
    _swim(signed_in, CARA_ID, 3000)
    _swim(signed_in, DAN_ID, 4000)

    response = client.get("/v1/me/leaderboards/buddies", headers=bearer())

    body = response.json()
    assert response.status_code == 200
    assert body["board"] == "buddies"
    assert body["week_start"] == "2026-11-30"
    assert _rows(response) == [(1, "Ada", 6500), (2, "Ben", 2000)]
    assert [row["is_me"] for row in body["entries"]] == [True, False]
    # Ada's week mixes hand-logged and Apple Health swims; Ben's is all Apple Health.
    assert [row["health_kit_meters"] for row in body["entries"]] == [1500, 2000]
    assert body["me"] is None


def test_the_public_board_counts_only_apple_health_swims(signed_in: Session):
    _opt_in(signed_in, USER_ID, BEN_ID, public=True)
    _swim(signed_in, USER_ID, 1500)
    _swim(signed_in, USER_ID, 5000, health=False)
    _swim(signed_in, BEN_ID, 3000, health=False)  # only hand-logged: not on the board

    response = client.get("/v1/me/leaderboards/public", headers=bearer())

    assert _rows(response) == [(1, "ada", 1500)]
    assert response.json()["entries"][0]["health_kit_meters"] == 1500


def test_equal_distances_share_a_rank_and_are_listed_by_name(signed_in: Session):
    _opt_in(signed_in, USER_ID, BEN_ID, CARA_ID, DAN_ID, buddies=True)
    for buddy in (BEN_ID, CARA_ID, DAN_ID):
        _buddies(signed_in, USER_ID, buddy)
    _swim(signed_in, USER_ID, 1000)
    _swim(signed_in, BEN_ID, 1000)
    _swim(signed_in, CARA_ID, 2000)
    _swim(signed_in, DAN_ID, 500)

    response = client.get("/v1/me/leaderboards/buddies", headers=bearer())

    assert _rows(response) == [
        (1, "Cara", 2000),
        (2, "Ada", 1000),
        (2, "Ben", 1000),
        (4, "Dan", 500),
    ]


def test_nobody_at_zero_is_shown_not_even_you(signed_in: Session):
    _opt_in(signed_in, USER_ID, BEN_ID, buddies=True)
    _buddies(signed_in, USER_ID, BEN_ID)
    _swim(signed_in, BEN_ID, 1000)

    response = client.get("/v1/me/leaderboards/buddies", headers=bearer())

    assert _rows(response) == [(1, "Ben", 1000)]
    assert response.json()["me"] is None


def test_the_public_board_shows_usernames_of_everyone_who_opted_in(signed_in: Session):
    _opt_in(signed_in, USER_ID, BEN_ID, CARA_ID, public=True)
    _swim(signed_in, USER_ID, 3000)
    _swim(signed_in, BEN_ID, 2000)
    _swim(signed_in, CARA_ID, 1000)
    _swim(signed_in, DAN_ID, 9000)  # not on the public board

    response = client.get("/v1/me/leaderboards/public", headers=bearer())

    body = response.json()
    assert response.status_code == 200
    assert body["board"] == "public"
    assert _rows(response) == [(1, "ada", 3000), (2, "ben", 2000), (3, "cara", 1000)]
    assert [row["is_me"] for row in body["entries"]] == [True, False, False]
    assert body["me"] is None


def test_the_public_board_lists_the_top_rows_and_your_own_row_below_them(signed_in: Session):
    _opt_in(signed_in, USER_ID, public=True)
    _swim(signed_in, USER_ID, 100)
    for index in range(PUBLIC_BOARD_SIZE + 1):
        swimmer = uuid4()
        _person(signed_in, swimmer, f"swimmer_{index:02d}")
        signed_in.commit()
        _opt_in(signed_in, swimmer, public=True)
        _swim(signed_in, swimmer, 10_000 - index * 100)

    response = client.get("/v1/me/leaderboards/public", headers=bearer())

    body = response.json()
    assert len(body["entries"]) == PUBLIC_BOARD_SIZE
    assert body["entries"][0]["name"] == "swimmer_00"
    assert not any(row["is_me"] for row in body["entries"])
    assert body["me"] == {
        "rank": PUBLIC_BOARD_SIZE + 2,
        "name": "ada",
        "distance_meters": 100,
        "health_kit_meters": 100,  # the public board counts Apple Health swims only
        "is_me": True,
    }
