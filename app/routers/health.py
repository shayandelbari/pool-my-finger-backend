from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import SessionDep
from app.scraper.service import scraper_health
from app.scraper.status import ScraperHealth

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


@router.get(
    "/health/scraper",
    response_model=ScraperHealth,
    responses={503: {"model": ScraperHealth, "description": "Scraper data is incomplete"}},
)
def health_scraper(session: SessionDep, response: Response) -> ScraperHealth:
    """Is the scraper watching exactly the seeded pools, and when did it last fetch?

    Returns 503 when degraded, so uptime monitors and CI can alert on the status code;
    the body always says what's wrong in `problems`.
    """
    report = scraper_health(session)
    if report.status != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return report
