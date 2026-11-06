from fastapi import APIRouter

from app.core.config import get_settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    """Simple check that the server is up."""
    settings = get_settings()
    return {"status": "ok", "environment": settings.environment}
