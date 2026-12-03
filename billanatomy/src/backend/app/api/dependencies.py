"""Shared FastAPI route dependencies for database readiness and manager lookup."""

from __future__ import annotations

from fastapi import HTTPException, Request, status

from app.config import Settings
from app.database import DatabaseManager, db_manager


def get_db_manager(request: Request) -> DatabaseManager:
    """Resolve the active DatabaseManager from app state or global fallback."""
    manager = getattr(request.app.state, "db_manager", None)
    return manager if manager is not None else db_manager


async def require_db_ready(settings: Settings, manager: DatabaseManager) -> None:
    """Verify MongoDB and Beanie ODM are ready before running database operations."""
    if not await manager.ping(settings):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is unavailable. Start MongoDB and try again.",
        )
