"""Tests for root metadata, health endpoint, CORS, and resilient lifespan."""

from unittest.mock import AsyncMock

import httpx
from pymongo.errors import ConnectionFailure

from app.config import Settings
from app.database import DatabaseManager
from app.main import create_app


async def test_root_endpoint(api_client: httpx.AsyncClient) -> None:
    """Root endpoint returns service metadata."""
    response = await api_client.get("/")
    assert response.status_code == 200
    assert response.json() == {
        "name": "BillAnatomy API",
        "status": "ok",
        "version": "0.2.0",
        "docs": "/docs",
    }


async def test_health_endpoint_healthy(api_client: httpx.AsyncClient) -> None:
    """Health endpoint returns 200 and connected status when DB ping succeeds."""
    response = await api_client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "db": "connected",
        "version": "0.2.0",
    }


async def test_health_endpoint_degraded_when_db_down(
    test_settings: Settings,
    mock_db_manager: DatabaseManager,
) -> None:
    """Health endpoint returns 503 with disconnected status when DB is unreachable."""
    mock_db_manager.ping = AsyncMock(return_value=False)  # type: ignore[method-assign]
    app = create_app(test_settings, manager=mock_db_manager)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        response = await client.get("/api/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "degraded",
        "db": "disconnected",
        "version": "0.2.0",
    }


async def test_lifespan_starts_gracefully_without_mongodb(test_settings: Settings) -> None:
    """App lifespan does not crash if MongoDB is down during startup."""
    manager = DatabaseManager()
    manager.connect = AsyncMock(side_effect=ConnectionFailure("mongo offline"))  # type: ignore[method-assign]
    manager.disconnect = AsyncMock(return_value=None)  # type: ignore[method-assign]
    manager.ping = AsyncMock(return_value=False)  # type: ignore[method-assign]

    app = create_app(test_settings, manager=manager)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            response = await client.get("/api/health")
            assert response.status_code == 503
            assert response.json()["db"] == "disconnected"

    manager.connect.assert_awaited_once_with(test_settings)
    manager.disconnect.assert_awaited_once()


async def test_cors_allows_configured_frontend_origin(api_client: httpx.AsyncClient) -> None:
    """CORS headers permit requests from the configured frontend URL."""
    response = await api_client.options(
        "/api/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"
