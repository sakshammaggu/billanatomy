"""API router assembly."""

from fastapi import APIRouter

from app.api.auth import router as auth_router
from app.api.bills import router as bills_router
from app.api.health import router as health_router
from app.api.status import router as status_router
from app.api.sync import router as sync_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(bills_router)
api_router.include_router(status_router)
api_router.include_router(sync_router)

__all__ = ["api_router"]
