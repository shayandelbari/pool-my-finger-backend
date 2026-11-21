from collections.abc import Iterator

import pytest

from app.core import auth
from app.core.config import Settings


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Settings]]:
    """Build the verifier from the given settings instead of .env."""
    current: list[Settings] = []
    monkeypatch.setattr(auth, "get_settings", lambda: current[0])
    auth.get_token_verifier.cache_clear()
    yield current
    auth.get_token_verifier.cache_clear()


def test_issuer_and_jwks_url_come_from_the_project_url():
    # supabase_jwks_url is set explicitly so a SUPABASE_JWKS_URL in .env doesn't win.
    settings = Settings(supabase_url="https://abc.supabase.co/", supabase_jwks_url="")

    assert settings.auth_configured is True
    assert settings.supabase_jwt_issuer == "https://abc.supabase.co/auth/v1"
    assert settings.supabase_jwks == "https://abc.supabase.co/auth/v1/.well-known/jwks.json"


def test_explicit_jwks_url_wins():
    settings = Settings(
        supabase_url="https://abc.supabase.co",
        supabase_jwks_url="https://keys.example.com/jwks.json",
    )

    assert settings.supabase_jwks == "https://keys.example.com/jwks.json"


def test_auth_not_configured_without_project_url():
    assert Settings(supabase_url="").auth_configured is False


def test_verifier_uses_the_project_settings(settings: list[Settings]):
    settings.append(Settings(supabase_url="https://abc.supabase.co"))

    verifier = auth.get_token_verifier()

    assert verifier.issuer == "https://abc.supabase.co/auth/v1"
    assert verifier.audience == "authenticated"


def test_verifier_needs_the_project_url(settings: list[Settings]):
    settings.append(Settings(supabase_url=""))

    with pytest.raises(RuntimeError, match="SUPABASE_URL"):
        auth.get_token_verifier()
