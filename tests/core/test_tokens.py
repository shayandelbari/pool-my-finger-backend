import time

import jwt
import pytest

from app.core.tokens import InvalidTokenError, SigningKeysUnavailableError
from tests.jwt_helpers import (
    USER_ID,
    FakeKeySource,
    make_token,
    make_verifier,
    new_private_key,
)


@pytest.fixture
def private_key():
    return new_private_key()


@pytest.fixture
def keys(private_key) -> FakeKeySource:
    return FakeKeySource(private_key)


def test_valid_token_gives_the_user(private_key, keys):
    user = make_verifier(keys).verify(make_token(private_key))

    assert user.id == USER_ID
    assert user.email == "swimmer@example.com"
    assert user.is_anonymous is False


def test_token_without_email_is_still_valid(private_key, keys):
    user = make_verifier(keys).verify(make_token(private_key, email=None))

    assert user.email is None


def test_anonymous_user_is_flagged(private_key, keys):
    user = make_verifier(keys).verify(make_token(private_key, is_anonymous=True))

    assert user.is_anonymous is True


def test_expired_token_is_rejected(private_key, keys):
    now = int(time.time())
    token = make_token(private_key, iat=now - 7200, exp=now - 3600)

    with pytest.raises(InvalidTokenError):
        make_verifier(keys).verify(token)


@pytest.mark.parametrize("claim", ["exp", "iat", "iss", "aud", "sub"])
def test_token_missing_a_required_claim_is_rejected(private_key, keys, claim):
    token = make_token(private_key, **{claim: None})

    with pytest.raises(InvalidTokenError):
        make_verifier(keys).verify(token)


def test_token_from_another_project_is_rejected(private_key, keys):
    token = make_token(private_key, iss="https://other-project.supabase.co/auth/v1")

    with pytest.raises(InvalidTokenError):
        make_verifier(keys).verify(token)


def test_anon_role_token_is_rejected(private_key, keys):
    # Signed by the project but not a signed-in user's token (aud would be "anon").
    token = make_token(private_key, aud="anon", role="anon")

    with pytest.raises(InvalidTokenError):
        make_verifier(keys).verify(token)


def test_token_signed_with_another_key_is_rejected(keys):
    forged = make_token(new_private_key())

    with pytest.raises(InvalidTokenError):
        make_verifier(keys).verify(forged)


def test_token_with_unknown_kid_is_rejected(private_key, keys):
    token = make_token(private_key, kid="some-other-key")

    with pytest.raises(InvalidTokenError):
        make_verifier(keys).verify(token)


def test_hs256_token_is_rejected(keys):
    # The legacy shared-secret algorithm is never accepted.
    token = jwt.encode(
        {"sub": str(USER_ID)},
        "a-shared-secret-at-least-32-bytes-long!",
        algorithm="HS256",
        headers={"kid": keys.kid},
    )

    with pytest.raises(InvalidTokenError):
        make_verifier(keys).verify(token)


def test_garbage_is_rejected(keys):
    with pytest.raises(InvalidTokenError):
        make_verifier(keys).verify("not-a-jwt")


def test_sub_that_is_not_a_uuid_is_rejected(private_key, keys):
    token = make_token(private_key, sub="service-account")

    with pytest.raises(InvalidTokenError):
        make_verifier(keys).verify(token)


def test_unreachable_keys_are_reported_as_unavailable(private_key, keys):
    keys.error = jwt.PyJWKClientConnectionError("Fail to fetch data from the url")

    with pytest.raises(SigningKeysUnavailableError):
        make_verifier(keys).verify(make_token(private_key))
