"""Alembic's entry point: connects to the database and runs the migrations.

The URL comes from the app settings (DB_* in .env) and the table definitions come
from the SQLModel models, so `alembic revision --autogenerate` compares the models
with the real database.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import URL, create_engine, pool
from sqlmodel import SQLModel

import app.models  # noqa: F401  (registers every table on SQLModel.metadata)
from app.core.config import get_settings

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = SQLModel.metadata


def database_url() -> URL:
    settings = get_settings()
    if not settings.database_configured:
        raise RuntimeError(
            "Database settings are missing. Set DB_HOST, DB_USER and DB_PASSWORD in .env."
        )
    return settings.database_url


def run_migrations_offline() -> None:
    """Print the SQL instead of running it (`alembic upgrade head --sql`).

    Needs no database or credentials, so anyone can review what a migration does.
    """
    context.configure(
        dialect_name="postgresql",
        target_metadata=target_metadata,
        literal_binds=True,
    )
    with context.begin_transaction():
        context.run_migrations()


# Indexes that exist only in migrations, because the models can't declare them (SQLite in
# the tests has no least/greatest). Without this, autogenerate would drop them.
# Remove `uq_swim_buddy_pair` with the fixed-order buddy pair change (decided 2026-11-27).
MIGRATION_ONLY_INDEXES = {"uq_swim_buddy_pair"}


def include_object(
    obj: object, name: str | None, type_: str, reflected: bool, compare_to: object
) -> bool:
    return not (type_ == "index" and name in MIGRATION_ONLY_INDEXES)


def run_migrations_online() -> None:
    # NullPool: a migration run opens one connection and closes it when it's done.
    engine = create_engine(database_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
