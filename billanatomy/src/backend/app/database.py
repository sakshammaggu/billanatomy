"""MongoDB connection lifecycle and Beanie ODM initialization."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from typing import TYPE_CHECKING

from beanie import Document, init_beanie
import certifi
from pymongo import AsyncMongoClient
from pymongo.errors import PyMongoError

from app.config import Settings, get_settings
from app.models import DOCUMENT_MODELS

if TYPE_CHECKING:
    from pymongo.asynchronous.database import AsyncDatabase

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Manages the async PyMongo client and Beanie ODM initialization."""

    def __init__(self) -> None:
        self._client: AsyncMongoClient | None = None
        self._database: AsyncDatabase | None = None
        self._beanie_initialized: bool = False
        self._lock: asyncio.Lock | None = None
        self._lock_loop: asyncio.AbstractEventLoop | None = None

    def _get_lock(self) -> asyncio.Lock:
        """Bind a lock lazily to the active event loop so tests remain isolated."""
        loop = asyncio.get_running_loop()
        if self._lock is None or self._lock_loop is not loop:
            self._lock = asyncio.Lock()
            self._lock_loop = loop
        return self._lock

    @property
    def is_connected(self) -> bool:
        """Return whether a verified database client and Beanie session exist."""
        return self._client is not None and self._database is not None and self._beanie_initialized

    @property
    def database(self) -> AsyncDatabase:
        """Return the active MongoDB database instance."""
        if self._database is None:
            raise RuntimeError("Database is not initialized. Call connect() first.")
        return self._database

    async def connect(
        self,
        settings: Settings | None = None,
        *,
        document_models: Sequence[type[Document]] | None = None,
    ) -> AsyncDatabase:
        """Connect to MongoDB, verify connectivity, and initialize Beanie ODM."""
        cfg = settings or get_settings()
        models = list(document_models if document_models is not None else DOCUMENT_MODELS)

        async with self._get_lock():
            if self.is_connected and self._database is not None:
                return self._database

            client_kwargs: dict[str, object] = {
                "serverSelectionTimeoutMS": cfg.mongodb_server_selection_timeout_ms,
            }
            uri_lower = cfg.mongodb_uri.lower()
            if (
                uri_lower.startswith("mongodb+srv://")
                and "tlscafile=" not in uri_lower
                and "tls=false" not in uri_lower
            ):
                client_kwargs["tlsCAFile"] = certifi.where()

            client = AsyncMongoClient(cfg.mongodb_uri, **client_kwargs)
            try:
                await client.admin.command("ping")
                database = client[cfg.mongodb_db_name]
                await init_beanie(database=database, document_models=models)
            except Exception:
                await client.close()
                self._client = None
                self._database = None
                self._beanie_initialized = False
                raise

            self._client = client
            self._database = database
            self._beanie_initialized = True
            logger.info("Connected to MongoDB database '%s'", cfg.mongodb_db_name)
            return database

    async def disconnect(self) -> None:
        """Close the MongoDB client and reset connection state."""
        async with self._get_lock():
            if self._client is not None:
                await self._client.close()
                logger.info("Disconnected from MongoDB")
            self._client = None
            self._database = None
            self._beanie_initialized = False

    async def ping(self, settings: Settings | None = None) -> bool:
        """Check MongoDB connectivity, attempting lazy initialization if disconnected."""
        cfg = settings or get_settings()
        if self._client is None or not self._beanie_initialized:
            try:
                await self.connect(cfg)
                return True
            except (PyMongoError, OSError, TimeoutError) as exc:
                logger.warning("MongoDB health check connection failed: %s", exc)
                return False

        try:
            await self._client.admin.command("ping")
            return True
        except (PyMongoError, OSError, TimeoutError) as exc:
            logger.warning("MongoDB ping failed: %s", exc)
            await self.disconnect()
            return False


db_manager = DatabaseManager()


async def connect_db(settings: Settings | None = None) -> AsyncDatabase:
    """Connect the global database manager."""
    return await db_manager.connect(settings)


async def close_db() -> None:
    """Disconnect the global database manager."""
    await db_manager.disconnect()


def get_db() -> AsyncDatabase:
    """FastAPI dependency returning the active MongoDB database."""
    return db_manager.database
