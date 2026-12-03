"""Profile routes, against the in-memory database."""

from collections.abc import Iterator
from uuid import UUID

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.auth import get_token_verifier
from app.core.db import get_session
from app.main import app
from app.profiles.limit import WindowLimiter
from app.routers.profile import get_username_limiter
from tests.jwt_helpers import USER_ID, FakeKeySource, make_token, make_verifier, new_private_key
from tests.models.test_user_models import add_auth_user

client = TestClient(app)
private_key = new_private_key()
OTHER_ID = UUID("2b7c1f0e-6a4d-4c1e-9a53-5f0d7c2e8b42")


@pytest.fixture
def signed_in(session: Session) -> Iterator[FakeKeySource]:
    source = FakeKeySource(private_key)
    app.dependency_overrides[get_token_verifier] = lambda: make_verifier(source)
    app.dependency_overrides[get_session] = _same_session(session)
    add_auth_user(session, USER_ID)
    add_auth_user(session, OTHER_ID)
    session.commit()
    yield source
    app.dependency_overrides.clear()


def _same_session(session: Session):
    def override() -> Iterator[Session]:
        yield session

    return override


def bearer(user_id: UUID = USER_ID) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(private_key, sub=str(user_id))}"}


def profile_body(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "username": "ada",
        "display_name": "Ada",
        "timezone": "America/Toronto",
    }
    body.update(overrides)
    return body


def test_a_missing_profile_is_profile_missing(signed_in: FakeKeySource):
    response = client.get("/v1/me/profile", headers=bearer())

    assert response.status_code == 404
    assert response.json()["code"] == "profile_missing"


def test_put_creates_the_profile_and_the_same_body_is_200(signed_in: FakeKeySource):
    created = client.put("/v1/me/profile", headers=bearer(), json=profile_body())
    again = client.put("/v1/me/profile", headers=bearer(), json=profile_body())

    assert created.status_code == 201
    assert created.json()["id"] == str(USER_ID)
    assert created.json()["email"] == "swimmer@example.com"
    assert created.json()["display_name"] == "Ada"
    assert again.status_code == 200
    assert again.json()["username"] == "ada"


def test_a_different_body_on_the_same_profile_conflicts(signed_in: FakeKeySource):
    client.put("/v1/me/profile", headers=bearer(), json=profile_body())

    response = client.put(
        "/v1/me/profile", headers=bearer(), json=profile_body(display_name="Augusta")
    )

    assert response.status_code == 409
    assert response.json()["code"] == "id_conflict"


def test_a_taken_username_is_409(signed_in: FakeKeySource, session: Session):
    client.put("/v1/me/profile", headers=bearer(), json=profile_body())

    response = client.put(
        "/v1/me/profile", headers=bearer(OTHER_ID), json=profile_body(username="ADA")
    )

    assert response.status_code == 409
    assert response.json()["code"] == "username_taken"
    assert session.exec(sa.text("SELECT count(*) FROM profile")).scalar_one() == 1


def test_patch_changes_only_the_sent_fields(signed_in: FakeKeySource):
    client.put("/v1/me/profile", headers=bearer(), json=profile_body())

    response = client.patch(
        "/v1/me/profile",
        headers=bearer(),
        json={"display_name": None, "timezone": "America/Halifax"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["username"] == "ada"
    assert body["display_name"] is None
    assert body["timezone"] == "America/Halifax"


def test_delete_removes_the_profile_and_is_204_when_already_gone(signed_in: FakeKeySource):
    client.put("/v1/me/profile", headers=bearer(), json=profile_body())

    first = client.delete("/v1/me", headers=bearer())
    second = client.delete("/v1/me", headers=bearer())
    missing = client.get("/v1/me/profile", headers=bearer())

    assert first.status_code == 204
    assert first.content == b""
    assert second.status_code == 204
    assert missing.status_code == 404


def test_a_username_is_available_until_someone_takes_it_ignoring_case(signed_in: FakeKeySource):
    free = client.get("/v1/usernames/Ada")
    client.put("/v1/me/profile", headers=bearer(), json=profile_body(username="ada"))
    taken = client.get("/v1/usernames/ADA")

    assert free.json() == {"available": True}
    assert taken.json() == {"available": False}


def test_a_blank_username_is_422(signed_in: FakeKeySource):
    response = client.get("/v1/usernames/%20")

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_too_many_username_checks_are_429(signed_in: FakeKeySource):
    limiter = WindowLimiter(1, 60)
    app.dependency_overrides[get_username_limiter] = lambda: limiter

    first = client.get("/v1/usernames/ada")
    second = client.get("/v1/usernames/ben")

    assert first.status_code == 200
    assert second.status_code == 429
    assert second.json()["code"] == "rate_limited"
    assert int(second.headers["Retry-After"]) >= 1


def test_profile_routes_require_a_token(signed_in: FakeKeySource):
    response = client.get("/v1/me/profile")

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


def test_the_leaderboard_switches_start_off_and_patch_turns_them_on(signed_in: FakeKeySource):
    created = client.put("/v1/me/profile", headers=bearer(), json=profile_body())

    patched = client.patch("/v1/me/profile", headers=bearer(), json={"on_public_leaderboard": True})

    assert created.json()["on_leaderboards"] is False
    assert created.json()["on_public_leaderboard"] is False
    assert patched.status_code == 200
    assert patched.json()["on_leaderboards"] is False
    assert patched.json()["on_public_leaderboard"] is True
    assert patched.json()["display_name"] == "Ada"
