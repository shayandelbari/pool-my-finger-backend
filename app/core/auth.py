"""The current user for a request, from the `Authorization: Bearer <jwt>` header.

Use it as a route parameter type: `def route(user: CurrentUserDep): ...`. The route then
only runs for a valid Supabase access token, and `user.id` is the Supabase user ID.

The backend connects to Postgres as a role that bypasses Row Level Security, so routes
that touch user-owned data must also filter by `user.id` themselves.
"""

from functools import lru_cache
from typing import Annotated

import jwt
from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings
from app.core.errors import APIError
from app.core.tokens import (
    AuthUser,
    InvalidTokenError,
    SigningKeysUnavailableError,
    TokenVerifier,
)

# auto_error=False so a missing header gets the same 401 (and WWW-Authenticate) as a bad
# token, instead of FastAPI's default 403.
bearer_scheme = HTTPBearer(auto_error=False, description="Supabase access token")

# How long the downloaded public keys are reused before being fetched again (seconds).
# An unknown kid (after a key rotation) triggers a refetch right away regardless.
JWKS_CACHE_SECONDS = 600
JWKS_TIMEOUT_SECONDS = 5


@lru_cache
def get_token_verifier() -> TokenVerifier:
    """Create the verifier once, the first time a protected route is called."""
    settings = get_settings()
    if not settings.auth_configured:
        raise RuntimeError("Auth settings are missing. Set SUPABASE_URL in .env.")

    keys = jwt.PyJWKClient(
        settings.supabase_jwks,
        lifespan=JWKS_CACHE_SECONDS,
        timeout=JWKS_TIMEOUT_SECONDS,
    )
    return TokenVerifier(
        keys,
        issuer=settings.supabase_jwt_issuer,
        audience=settings.supabase_jwt_audience,
    )


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    verifier: Annotated[TokenVerifier, Depends(get_token_verifier)],
) -> AuthUser:
    unauthorized = APIError(
        status.HTTP_401_UNAUTHORIZED,
        "unauthorized",
        "Not signed in",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized

    try:
        return verifier.verify(credentials.credentials)
    except InvalidTokenError as error:
        raise unauthorized from error
    except SigningKeysUnavailableError as error:
        raise APIError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "unavailable",
            "Sign-in can't be checked right now, try again shortly",
        ) from error


CurrentUserDep = Annotated[AuthUser, Depends(get_current_user)]
