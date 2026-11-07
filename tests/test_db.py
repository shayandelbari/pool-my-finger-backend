import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.config import Settings, get_settings
from app.main import app

requires_db = pytest.mark.skipif(
    not get_settings().database_configured,
    reason="DB_HOST / DB_USER / DB_PASSWORD not set in .env",
)


def test_database_url_is_built_from_settings():
    settings = Settings(
        db_host="db.example.com",
        db_port=5432,
        db_database="postgres",
        db_user="postgres.abc",
        db_password="p@ss/word",
    )

    url = settings.database_url

    assert url.drivername == "postgresql+psycopg"
    assert url.host == "db.example.com"
    assert url.database == "postgres"
    assert url.username == "postgres.abc"
    assert url.password == "p@ss/word"


def test_database_not_configured_without_password():
    settings = Settings(db_host="db.example.com", db_user="postgres.abc", db_password="")

    assert settings.database_configured is False


def test_password_is_hidden_when_printed():
    settings = Settings(db_password="super-secret")

    assert "super-secret" not in repr(settings)


@requires_db
def test_can_connect_to_database():
    from app.core.db import get_engine

    with get_engine().connect() as connection:
        assert connection.execute(text("SELECT 1")).scalar() == 1


@requires_db
def test_health_db_endpoint():
    client = TestClient(app)

    response = client.get("/health/db")

    assert response.status_code == 200
    assert response.json() == {"database": "ok"}
