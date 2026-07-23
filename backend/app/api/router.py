from fastapi import APIRouter

from app.api.routes.admin import router as admin_router
from app.api.routes.auth import router as auth_router
from app.api.routes.dashboard import router as dashboard_router
from app.api.routes.health import router as health_router
from app.api.routes.lead_generation import router as lead_generation_router
from app.api.routes.strategy import router as strategy_router
from app.api.routes.verticals import router as verticals_router


api_router = APIRouter()
api_router.include_router(health_router, tags=["health"])
api_router.include_router(auth_router, tags=["auth"])
api_router.include_router(admin_router, tags=["admin"])
api_router.include_router(dashboard_router, tags=["client"])
api_router.include_router(verticals_router, tags=["client"])
api_router.include_router(strategy_router, tags=["client"])
api_router.include_router(lead_generation_router, tags=["client"])
