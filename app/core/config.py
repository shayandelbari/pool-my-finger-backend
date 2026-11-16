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

    # How the scraper introduces itself to montreal.ca, and how slowly it goes.
    scraper_user_agent: str = (
        "PoolMyFinger/0.1 (+https://github.com/shayandelbari/pool-my-finger-backend)"
    )
    scraper_min_interval_seconds: float = 3.0
    scraper_timeout_seconds: float = 20.0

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
