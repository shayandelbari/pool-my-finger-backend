from collections.abc import Iterator

import pytest


@pytest.fixture
def db_session() -> Iterator[object]:
    """A session inside a transaction that's always rolled back.

    Tests can add, flush and even commit (commits become savepoints): nothing reaches the
    real database. Use together with the requires_db marker from tests/test_db.py.
    """
    from sqlmodel import Session

    from app.core.db import get_engine

    with get_engine().connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()
