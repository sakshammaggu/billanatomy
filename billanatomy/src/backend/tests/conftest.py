"""Shared pytest fixtures for backend API and database tests."""

from collections.abc import AsyncIterator
from unittest.mock import AsyncMock

import httpx
import pytest

from app.config import Settings
from app.database import DatabaseManager
from app.main import create_app


@pytest.fixture
def test_settings() -> Settings:
    """Return isolated Settings without relying on external `.env` state."""
    return Settings(
        _env_file=None,
        environment="development",
        frontend_uri="http://localhost:3000",
        backend_uri="http://localhost:8000",
        mongodb_uri="mongodb://localhost:27017",
        mongodb_db_name="billanatomy_test",
        mongodb_server_selection_timeout_ms=500,
    )


@pytest.fixture
def mock_db_manager() -> DatabaseManager:
    """Return a DatabaseManager instance with mocked network operations."""
    manager = DatabaseManager()
    manager.connect = AsyncMock(return_value=AsyncMock())  # type: ignore[method-assign]
    manager.disconnect = AsyncMock(return_value=None)  # type: ignore[method-assign]
    manager.ping = AsyncMock(return_value=True)  # type: ignore[method-assign]
    return manager


@pytest.fixture
async def api_client(
    test_settings: Settings,
    mock_db_manager: DatabaseManager,
) -> AsyncIterator[httpx.AsyncClient]:
    """Yield an async httpx client bound to a fresh FastAPI app."""
    app = create_app(test_settings, manager=mock_db_manager)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client
