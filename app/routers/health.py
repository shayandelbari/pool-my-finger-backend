from fastapi import APIRouter
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import SessionDep

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    """Simple check that the server is up."""
    settings = get_settings()
    return {"status": "ok", "environment": settings.environment}


@router.get("/health/db")
def health_db(session: SessionDep) -> dict[str, str]:
    """Check that the API can reach the database."""
    session.execute(text("SELECT 1"))
    return {"database": "ok"}
