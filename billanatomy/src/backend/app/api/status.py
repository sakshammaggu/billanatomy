"""Live system, vertical, service, and feature introspection endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.config import Settings, get_settings
from app.database import DatabaseManager, db_manager
from app.schemas.status import SystemStatusResponse
from app.services.status_service import get_system_status

router = APIRouter(tags=["status"])


def get_db_manager(request: Request) -> DatabaseManager:
    """Resolve the active DatabaseManager from app state or global fallback."""
    manager = getattr(request.app.state, "db_manager", None)
    return manager if manager is not None else db_manager


@router.get(
    "/status",
    response_model=SystemStatusResponse,
    summary="Live status of infrastructure, verticals, services, and features",
)
async def system_status(
    request: Request,
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> SystemStatusResponse:
    """Return live runtime introspection across DB, Gmail OAuth, catalog services, parsers, and features."""
    openapi_paths = set(request.app.openapi().get("paths", {}).keys())
    direct_paths = {
        str(getattr(route, "path", ""))
        for route in request.app.routes
        if getattr(route, "path", None)
    }
    registered_routes = openapi_paths | direct_paths
    return await get_system_status(
        settings,
        manager,
        registered_routes=registered_routes,
    )
