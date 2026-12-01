from collections.abc import Iterator

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.auth import get_token_verifier
from app.main import app
from tests.jwt_helpers import USER_ID, FakeKeySource, make_token, make_verifier, new_private_key

client = TestClient(app)
private_key = new_private_key()


@pytest.fixture
def keys() -> Iterator[FakeKeySource]:
    """Verify tokens against a test key pair instead of the project's JWKS."""
    source = FakeKeySource(private_key)
    app.dependency_overrides[get_token_verifier] = lambda: make_verifier(source)
    yield source
    app.dependency_overrides.clear()


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_me_returns_the_signed_in_user(keys: FakeKeySource):
    response = client.get("/v1/me", headers=bearer(make_token(private_key)))

    assert response.status_code == 200
    assert response.json() == {
        "id": str(USER_ID),
        "email": "swimmer@example.com",
        "is_anonymous": False,
    }


def test_me_without_a_token_is_401(keys: FakeKeySource):
    response = client.get("/v1/me")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json() == {
        "code": "unauthorized",
        "detail": "Not signed in",
        "data": None,
        "fields": None,
    }


def test_me_with_a_basic_auth_header_is_401(keys: FakeKeySource):
    response = client.get("/v1/me", headers={"Authorization": "Basic dXNlcjpwYXNz"})

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


def test_me_with_an_invalid_token_is_401(keys: FakeKeySource):
    forged = make_token(new_private_key())

    response = client.get("/v1/me", headers=bearer(forged))

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json()["code"] == "unauthorized"


def test_me_is_503_when_the_keys_cant_be_fetched(keys: FakeKeySource):
    keys.error = jwt.PyJWKClientConnectionError("Fail to fetch data from the url")

    response = client.get("/v1/me", headers=bearer(make_token(private_key)))

    assert response.status_code == 503
    assert response.json()["code"] == "unavailable"
    assert response.json()["data"] is None
    assert response.json()["fields"] is None
