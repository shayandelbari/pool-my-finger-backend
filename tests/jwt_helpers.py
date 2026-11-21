"""Make Supabase-like access tokens for tests, signed with a key pair made on the spot.

Nothing here touches the network: `FakeKeySource` stands in for the project's JWKS.
"""

import time
import uuid
from dataclasses import dataclass
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import ec

from app.core.tokens import TokenVerifier

ISSUER = "https://test-project.supabase.co/auth/v1"
AUDIENCE = "authenticated"
KID = "test-key"
USER_ID = uuid.UUID("2b7c1f0e-6a4d-4c1e-9a53-5f0d7c2e8b41")


def new_private_key() -> ec.EllipticCurvePrivateKey:
    return ec.generate_private_key(ec.SECP256R1())


@dataclass
class FakeSigningKey:
    key: Any


class FakeKeySource:
    """Serves the public half of `private_key` for tokens whose kid matches."""

    def __init__(self, private_key: ec.EllipticCurvePrivateKey, kid: str = KID) -> None:
        self.public_key = private_key.public_key()
        self.kid = kid
        self.error: Exception | None = None

    def get_signing_key_from_jwt(self, token: str) -> FakeSigningKey:
        if self.error is not None:
            raise self.error
        header = jwt.get_unverified_header(token)
        if header.get("kid") != self.kid:
            raise jwt.PyJWKClientError(f"Unable to find a signing key that matches: {header}")
        return FakeSigningKey(self.public_key)


def claims(**overrides: Any) -> dict[str, Any]:
    """The claims of a normal signed-in user's token, valid for an hour."""
    now = int(time.time())
    values: dict[str, Any] = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": str(USER_ID),
        "iat": now,
        "exp": now + 3600,
        "role": "authenticated",
        "email": "swimmer@example.com",
        "is_anonymous": False,
        "session_id": "5e0b6a42-1f3c-4d8e-b6a2-0c9d8e7f6a51",
    }
    values.update(overrides)
    return {key: value for key, value in values.items() if value is not None}


def make_token(
    private_key: ec.EllipticCurvePrivateKey, kid: str = KID, **claim_overrides: Any
) -> str:
    """Sign like Supabase does (ES256 with a kid header). Pass claim=None to drop a claim."""
    return jwt.encode(
        claims(**claim_overrides), private_key, algorithm="ES256", headers={"kid": kid}
    )


def make_verifier(keys: FakeKeySource) -> TokenVerifier:
    return TokenVerifier(keys, issuer=ISSUER, audience=AUDIENCE)
