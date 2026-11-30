from fastapi import APIRouter, FastAPI

from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.routers import health, me

settings = get_settings()

app = FastAPI(title=settings.app_name)
register_error_handlers(app)

# Health stays unversioned: monitors already call /health. App routes live under /v1.
api = APIRouter(prefix="/v1")
api.include_router(me.router)

app.include_router(health.router)
app.include_router(api)
