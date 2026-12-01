from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

# --- Teaching SQLite to stand in for Postgres in the `session` fixture -------------------
# These only change how tables are created on SQLite; Postgres is never affected.


@compiles(JSONB, "sqlite")
def _jsonb_on_sqlite(element: JSONB, compiler: object, **kw: object) -> str:
    return "JSON"


@compiles(sa.BigInteger, "sqlite")
@compiles(sa.SmallInteger, "sqlite")
def _integer_ids_on_sqlite(element: sa.Integer, compiler: object, **kw: object) -> str:
    # SQLite only auto-numbers a primary key declared exactly as INTEGER.
    return "INTEGER"


@pytest.fixture
def session() -> Iterator[Session]:
    """A session on a fresh in-memory SQLite database with every table created.

    The default for tests of database logic: needs no credentials, so it always runs.
    Each test gets its own empty database, so committing inside a test is fine.
    Use `db_session` instead for behaviour only Postgres has (row locks, JSONB operators).
    """
    import app.models  # noqa: F401  (registers every table)

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

    def _prepare_sqlite(dbapi_connection, _connection_record) -> None:
        dbapi_connection.execute("PRAGMA foreign_keys=ON")
        # profile.id references auth.users. Supabase owns that table; attaching the
        # schema lets SQLite create the foreign key. The listener runs once per connection.
        dbapi_connection.execute("ATTACH DATABASE ':memory:' AS auth")

    sa.event.listen(engine, "connect", _prepare_sqlite)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


@pytest.fixture
def db_session() -> Iterator[Session]:
    """A session on the real Postgres database, inside a transaction that's always rolled back.

    Tests can add, flush and even commit (commits become savepoints): nothing reaches the
    real database. Use together with the requires_db marker from tests/test_db.py.
    """
    from app.core.db import get_engine

    with get_engine().connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()
