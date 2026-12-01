from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    """App settings, read from environment variables or a local .env file."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Pool My Finger API"
    environment: str = "development"

    # Postgres connection details from Supabase (Dashboard > Connect > Session pooler).
    # Prefixed with DB_ because USER is already an environment variable on macOS/Linux.
    db_host: str = ""
    db_port: int = 5432
    db_database: str = "postgres"
    db_user: str = ""
    db_password: SecretStr = SecretStr("")

    # Supabase Auth, used to verify the access tokens the iOS app sends.
    # SUPABASE_URL is the project URL (Dashboard > Settings > API Keys), e.g.
    # https://<project-ref>.supabase.co. SUPABASE_JWKS_URL is optional: it defaults to the
    # project's public keys endpoint.
    supabase_url: str = ""
    supabase_jwks_url: str = ""
    # Supabase puts "authenticated" in the aud claim of signed-in users' tokens.
    supabase_jwt_audience: str = "authenticated"

    # Montréal clock for catalog days, "today", and the leaderboard week. One zone for
    # everyone, set here rather than read from a profile (docs/contract/api-contract.md).
    catalog_timezone: str = "America/Toronto"

    @property
    def auth_configured(self) -> bool:
        return bool(self.supabase_url)

    @property
    def supabase_jwt_issuer(self) -> str:
        # Supabase sets iss to the project's Auth URL.
        return self.supabase_url.rstrip("/") + "/auth/v1"

    @property
    def supabase_jwks(self) -> str:
        return self.supabase_jwks_url or self.supabase_jwt_issuer + "/.well-known/jwks.json"

    # How the scraper introduces itself to montreal.ca, and how slowly it goes.
    scraper_user_agent: str = (
        "PoolMyFinger/0.1 (+https://github.com/shayandelbari/pool-my-finger-backend)"
    )
    scraper_min_interval_seconds: float = 3.0
    scraper_timeout_seconds: float = 20.0

    # Gemini. Each budget is its own Google project with its own key and quota, because
    # Gemini counts requests per project (see ARCHITECTURE.md, "Quota").
    gemini_api_key_scraper: SecretStr = SecretStr("")
    # Models to try, cheapest first, and how many requests a day each budget may send to
    # each. Google changes both: check AI Studio for your project's real names and limits.
    llm_models: list[str] = ["gemini-3.5-flash-lite", "gemini-3.5-flash"]
    llm_daily_requests: dict[str, int] = {"gemini-3.5-flash-lite": 200, "gemini-3.5-flash": 50}
    # Pause between model calls in a batch, to stay under the per-minute limit.
    llm_min_interval_seconds: float = 6.0

    # Google Calendar. The client secret and the token key stay on the server.
    # CALENDAR_TOKEN_KEY is a Fernet key (url-safe base64, 32 bytes). Leave it empty
    # until a calendar connection is configured; access tokens are never stored.
    google_oauth_client_id: str = ""
    google_oauth_client_secret: SecretStr = SecretStr("")
    calendar_token_key: SecretStr = SecretStr("")

    def llm_api_key(self, budget: str) -> str:
        """The API key for a budget (e.g. "scraper"), or "" if it has none."""
        secret = getattr(self, f"gemini_api_key_{budget}", None)
        return secret.get_secret_value() if isinstance(secret, SecretStr) else ""

    @property
    def database_configured(self) -> bool:
        return bool(self.db_host and self.db_user and self.db_password.get_secret_value())

    @property
    def database_url(self) -> URL:
        # URL.create escapes special characters in the password for us.
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.db_user,
            password=self.db_password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=self.db_database,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
