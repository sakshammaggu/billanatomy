"""Health check API endpoint."""

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.database import DatabaseManager, db_manager
from app.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


def get_db_manager(request: Request) -> DatabaseManager:
    """Resolve the active DatabaseManager from app state or global fallback."""
    manager = getattr(request.app.state, "db_manager", None)
    return manager if manager is not None else db_manager


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={
        status.HTTP_200_OK: {"model": HealthResponse, "description": "Service and database are healthy"},
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": HealthResponse,
            "description": "Service is running but database is unreachable",
        },
    },
    summary="Health check",
)
async def health_check(
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> JSONResponse:
    """Report application health, version, and MongoDB connection status."""
    db_ok = await manager.ping(settings)
    payload = HealthResponse(
        status="healthy" if db_ok else "degraded",
        db="connected" if db_ok else "disconnected",
        version=settings.app_version,
    )
    http_status = status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=http_status, content=payload.model_dump())
