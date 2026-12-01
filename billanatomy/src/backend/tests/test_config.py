"""Tests for environment configuration loading and validation."""

import pytest
from pydantic import ValidationError

from app.config import Settings, get_settings


def test_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """Defaults work cleanly even without environment variables set."""
    for key in (
        "BILLANATOMY_MONGODB_URI",
        "BILLANATOMY_MONGODB_DB_NAME",
        "BILLANATOMY_FRONTEND_URI",
        "BILLANATOMY_ENVIRONMENT",
    ):
        monkeypatch.delenv(key, raising=False)

    settings = Settings(_env_file=None)
    assert settings.app_version == "0.2.0"
    assert settings.mongodb_uri == "mongodb://localhost:27017"
    assert settings.mongodb_db_name == "billanatomy"
    assert settings.frontend_uri == "http://localhost:3000"
    assert settings.cors_origins == ["http://localhost:3000", "http://127.0.0.1:3000"]


def test_settings_reads_billanatomy_prefix(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings read BILLANATOMY_* prefixed environment variables."""
    monkeypatch.setenv("BILLANATOMY_MONGODB_URI", "mongodb://db.example.com:27017")
    monkeypatch.setenv("BILLANATOMY_MONGODB_DB_NAME", "custom_db")
    monkeypatch.setenv("BILLANATOMY_FRONTEND_URI", "https://app.billanatomy.in/")
    monkeypatch.setenv("BILLANATOMY_ENVIRONMENT", "production")
    monkeypatch.setenv("BILLANATOMY_GOOGLE_CLIENT_SECRET", "super-secret-value")

    settings = Settings(_env_file=None)
    assert settings.mongodb_uri == "mongodb://db.example.com:27017"
    assert settings.mongodb_db_name == "custom_db"
    assert settings.cors_origins == ["https://app.billanatomy.in"]
    assert settings.google_client_secret.get_secret_value() == "super-secret-value"
    assert "super-secret-value" not in repr(settings)


def test_invalid_mongodb_uri_raises_validation_error() -> None:
    """Non-MongoDB connection strings are rejected."""
    with pytest.raises(ValidationError, match="mongodb://"):
        Settings(_env_file=None, mongodb_uri="postgresql://localhost/db")


def test_invalid_log_level_raises_validation_error() -> None:
    """Unknown log levels fail fast during settings validation."""
    with pytest.raises(ValidationError, match="Invalid log level"):
        Settings(_env_file=None, log_level="VERBOSE")


def test_get_settings_is_cached_and_clearable() -> None:
    """get_settings returns a cached Settings instance that can be cleared."""
    get_settings.cache_clear()
    first = get_settings()
    second = get_settings()
    assert first is second
    get_settings.cache_clear()
