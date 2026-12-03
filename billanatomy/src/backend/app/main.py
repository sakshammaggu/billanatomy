"""BillAnatomy FastAPI application entrypoint."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pymongo.errors import PyMongoError

from app.api import api_router
from app.api.auth import google_oauth_callback
from app.config import Settings, get_settings
from app.database import DatabaseManager, db_manager
from app.services.sync_engine import shutdown_sync_tasks


def configure_logging(level: str) -> None:
    """Configure application logging format and level."""
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


def create_app(
    settings: Settings | None = None,
    *,
    manager: DatabaseManager | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    app_settings = settings or get_settings()
    active_manager = manager or db_manager
    configure_logging(app_settings.log_level)
    logger = logging.getLogger(__name__)

    @asynccontextmanager
    async def lifespan(fastapi_app: FastAPI) -> AsyncIterator[None]:
        fastapi_app.state.settings = app_settings
        fastapi_app.state.db_manager = active_manager
        logger.info(
            "Starting %s v%s (env=%s, db=%s)",
            app_settings.app_name,
            app_settings.app_version,
            app_settings.environment,
            app_settings.mongodb_db_name,
        )
        try:
            await active_manager.connect(app_settings)
        except (PyMongoError, OSError, TimeoutError) as exc:
            logger.warning(
                "MongoDB unavailable at startup; API starting in degraded mode: %s",
                exc,
            )

        yield

        await shutdown_sync_tasks()
        await active_manager.disconnect()

    application = FastAPI(
        title=app_settings.app_name,
        description="Backend API for BillAnatomy personal spending intelligence",
        version=app_settings.app_version,
        lifespan=lifespan,
    )

    application.state.settings = app_settings
    application.state.db_manager = active_manager
    application.dependency_overrides[get_settings] = lambda: app_settings

    application.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(api_router, prefix="/api")
    application.add_api_route(
        "/auth/google/callback",
        google_oauth_callback,
        methods=["GET"],
        include_in_schema=False,
    )

    @application.get("/", tags=["root"], summary="Service metadata")
    async def root() -> dict[str, str]:
        return {
            "name": app_settings.app_name,
            "status": "ok",
            "version": app_settings.app_version,
            "docs": "/docs",
        }

    return application


app = create_app()
