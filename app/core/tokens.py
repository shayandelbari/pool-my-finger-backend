"""Verify Supabase access tokens (JWTs).

The iOS app signs in with Supabase Auth and sends the session's access token as
`Authorization: Bearer <jwt>`. Supabase signs those tokens with an asymmetric key (ES256 for
this project) and publishes the public keys at `<SUPABASE_URL>/auth/v1/.well-known/jwks.json`,
so the backend verifies them locally, without calling Supabase on each request.

Pure module: no FastAPI, no settings. The key source is passed in, so tests use a key pair
they generate themselves and never touch the network. The FastAPI side is `app/core/auth.py`.
"""

from typing import Any, Protocol
from uuid import UUID

import jwt
from pydantic import BaseModel, ConfigDict

# Asymmetric algorithms only. HS256 (the legacy shared JWT secret) is never accepted: this
# also blocks the classic attack of signing a token with the public key as an HMAC secret.
ALLOWED_ALGORITHMS = ["ES256", "RS256"]

# Claims every Supabase access token carries. A token missing one is rejected.
REQUIRED_CLAIMS = ["exp", "iat", "iss", "aud", "sub"]


class InvalidTokenError(Exception):
    """The token is missing, malformed, expired, or not signed by our Supabase project.

    The message is for logs only; clients just get a 401.
    """


class SigningKeysUnavailableError(Exception):
    """The public keys couldn't be fetched, so no token can be checked right now (503)."""


class SigningKey(Protocol):
    key: Any


class SigningKeySource(Protocol):
    """Finds the public key for a token from its `kid` header.

    `jwt.PyJWKClient` matches this: it downloads the JWKS, caches it, and refetches once
    when it sees an unknown `kid` (after a key rotation).
    """

    def get_signing_key_from_jwt(self, token: str) -> SigningKey: ...


class AuthUser(BaseModel):
    """The signed-in user, as stated by a verified access token."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    """Supabase Auth user ID (`sub`): the value user-owned rows will store as `user_id`."""
    email: str | None = None
    is_anonymous: bool = False


class TokenVerifier:
    """Checks a token's signature, expiry, issuer and audience, and returns its user."""

    def __init__(self, keys: SigningKeySource, *, issuer: str, audience: str) -> None:
        self.keys = keys
        self.issuer = issuer
        self.audience = audience

    def verify(self, token: str) -> AuthUser:
        try:
            signing_key = self.keys.get_signing_key_from_jwt(token)
        except jwt.PyJWKClientConnectionError as error:
            raise SigningKeysUnavailableError(str(error)) from error
        except jwt.PyJWTError as error:
            # Malformed header, no `kid`, or a `kid` the JWKS doesn't have.
            raise InvalidTokenError(f"no signing key for token: {error}") from error

        try:
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=ALLOWED_ALGORITHMS,
                audience=self.audience,
                issuer=self.issuer,
                options={"require": REQUIRED_CLAIMS},
            )
        except jwt.PyJWTError as error:
            raise InvalidTokenError(str(error)) from error

        try:
            user_id = UUID(claims["sub"])
        except (TypeError, ValueError) as error:
            raise InvalidTokenError("sub is not a user ID") from error

        email = claims.get("email")
        return AuthUser(
            id=user_id,
            email=email if isinstance(email, str) and email else None,
            is_anonymous=claims.get("is_anonymous") is True,
        )
