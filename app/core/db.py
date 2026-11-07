from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy import Engine
from sqlmodel import Session, create_engine

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    """Create the database engine once, the first time it's needed."""
    settings = get_settings()
    if not settings.database_configured:
        raise RuntimeError(
            "Database settings are missing. Set DB_HOST, DB_USER and DB_PASSWORD in .env."
        )

    # pool_pre_ping checks a connection is still alive before using it,
    # which avoids errors after the pooler closes idle connections.
    return create_engine(settings.database_url, pool_pre_ping=True)


def get_session() -> Iterator[Session]:
    """Give each request its own database session, closed when the request ends."""
    with Session(get_engine()) as session:
        yield session


# Use this as a route parameter type: def route(session: SessionDep): ...
SessionDep = Annotated[Session, Depends(get_session)]
