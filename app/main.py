from fastapi import APIRouter, FastAPI

from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.routers import (
    buddies,
    calendar,
    goals,
    health,
    healthkit,
    invites,
    leaderboards,
    me,
    notices,
    plans,
    pools,
    profile,
    swims,
)

settings = get_settings()

app = FastAPI(title=settings.app_name)
register_error_handlers(app)

# Health stays unversioned: monitors already call /health. App routes live under /v1.
api = APIRouter(prefix="/v1")
api.include_router(me.router)
api.include_router(profile.router)
api.include_router(swims.router)
api.include_router(goals.router)
api.include_router(buddies.router)
api.include_router(invites.router)
api.include_router(notices.router)
api.include_router(calendar.router)
api.include_router(calendar.swims)
api.include_router(plans.router)
api.include_router(pools.router)
api.include_router(healthkit.router)
api.include_router(leaderboards.router)

app.include_router(health.router)
app.include_router(api)
