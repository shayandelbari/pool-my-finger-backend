from pathlib import Path

from alembic import command
from alembic.config import Config

from tests.test_db import requires_db

ALEMBIC_INI = Path(__file__).parents[1] / "alembic.ini"


@requires_db
def test_migrations_match_models():
    """Fails if a model changed without a migration, or the database isn't at head.

    Run `uv run alembic upgrade head` first. If this fails after you change a model,
    create the migration: `uv run alembic revision --autogenerate -m "..."`.
    """
    command.check(Config(str(ALEMBIC_INI)))
