"""Tests for MongoDB DatabaseManager lifecycle and resilience."""

from unittest.mock import AsyncMock, MagicMock, patch

import certifi
import pytest
from pymongo.errors import ConnectionFailure

from app.config import Settings
from app.database import DatabaseManager


def _make_fake_client(*, ping_error: Exception | None = None) -> MagicMock:
    client = MagicMock()
    client.admin = MagicMock()
    if ping_error is not None:
        client.admin.command = AsyncMock(side_effect=ping_error)
    else:
        client.admin.command = AsyncMock(return_value={"ok": 1.0})
    client.__getitem__ = MagicMock(return_value=MagicMock(name="mock_database"))
    client.close = AsyncMock(return_value=None)
    return client


async def test_connect_and_disconnect_lifecycle(test_settings: Settings) -> None:
    """connect() verifies ping, initializes Beanie, and disconnect() closes client."""
    manager = DatabaseManager()
    fake_client = _make_fake_client()

    with (
        patch("app.database.AsyncMongoClient", return_value=fake_client) as client_cls,
        patch("app.database.init_beanie", new_callable=AsyncMock) as init_beanie_mock,
    ):
        db = await manager.connect(test_settings)
        assert db is fake_client[test_settings.mongodb_db_name]
        assert manager.is_connected is True
        client_cls.assert_called_once_with(
            test_settings.mongodb_uri,
            serverSelectionTimeoutMS=test_settings.mongodb_server_selection_timeout_ms,
        )
        fake_client.admin.command.assert_awaited_once_with("ping")
        init_beanie_mock.assert_awaited_once()

        assert await manager.ping(test_settings) is True
        await manager.disconnect()
        assert manager.is_connected is False
        fake_client.close.assert_awaited_once()


async def test_connect_cleans_up_client_on_failure(test_settings: Settings) -> None:
    """Failed ping closes the temporary PyMongo client and keeps state disconnected."""
    manager = DatabaseManager()
    fake_client = _make_fake_client(ping_error=ConnectionFailure("refused"))

    with patch("app.database.AsyncMongoClient", return_value=fake_client):
        with pytest.raises(ConnectionFailure):
            await manager.connect(test_settings)

    assert manager.is_connected is False
    fake_client.close.assert_awaited_once()
    with pytest.raises(RuntimeError, match="not initialized"):
        _ = manager.database


async def test_ping_recovers_when_mongodb_starts_later(test_settings: Settings) -> None:
    """ping() reconnects lazily after an initial outage."""
    manager = DatabaseManager()
    failing_client = _make_fake_client(ping_error=ConnectionFailure("down"))
    healthy_client = _make_fake_client()

    with (
        patch("app.database.AsyncMongoClient", side_effect=[failing_client, healthy_client]),
        patch("app.database.init_beanie", new_callable=AsyncMock),
    ):
        assert await manager.ping(test_settings) is False
        assert manager.is_connected is False

        assert await manager.ping(test_settings) is True
        assert manager.is_connected is True

        await manager.disconnect()


async def test_ping_resets_state_when_existing_connection_drops(test_settings: Settings) -> None:
    """ping() returns False and disconnects when an active connection drops."""
    manager = DatabaseManager()
    fake_client = _make_fake_client()

    with (
        patch("app.database.AsyncMongoClient", return_value=fake_client),
        patch("app.database.init_beanie", new_callable=AsyncMock),
    ):
        await manager.connect(test_settings)
        fake_client.admin.command = AsyncMock(side_effect=ConnectionFailure("lost"))

        assert await manager.ping(test_settings) is False
        assert manager.is_connected is False
        fake_client.close.assert_awaited_once()


async def test_connect_uses_certifi_ca_for_atlas_srv() -> None:
    """Atlas mongodb+srv:// URIs automatically configure certifi's CA bundle."""
    atlas_settings = Settings(
        _env_file=None,
        mongodb_uri="mongodb+srv://user:pass@cluster0.example.mongodb.net/?retryWrites=true&w=majority",
        mongodb_db_name="billanatomy_atlas",
    )
    manager = DatabaseManager()
    fake_client = _make_fake_client()

    with (
        patch("app.database.AsyncMongoClient", return_value=fake_client) as client_cls,
        patch("app.database.init_beanie", new_callable=AsyncMock),
    ):
        await manager.connect(atlas_settings)
        client_cls.assert_called_once_with(
            atlas_settings.mongodb_uri,
            serverSelectionTimeoutMS=atlas_settings.mongodb_server_selection_timeout_ms,
            tlsCAFile=certifi.where(),
        )
        await manager.disconnect()
