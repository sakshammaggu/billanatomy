"""Application configuration loaded from BILLANATOMY_* environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent.parent.parent


class Settings(BaseSettings):
    """Typed application settings sourced from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_prefix="BILLANATOMY_",
        env_file=(REPO_ROOT / ".env", BACKEND_DIR / ".env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "BillAnatomy API"
    app_version: str = "0.2.0"
    environment: Literal["development", "staging", "production"] = "development"
    log_level: str = "INFO"

    frontend_uri: str = "http://localhost:3000"
    backend_uri: str = "http://localhost:8000"

    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "billanatomy"
    mongodb_server_selection_timeout_ms: int = Field(default=5000, ge=100, le=60000)

    google_client_id: str = ""
    google_client_secret: SecretStr = SecretStr("")
    google_auth_uri: str = "https://accounts.google.com/o/oauth2/auth"
    google_token_uri: str = "https://oauth2.googleapis.com/token"
    google_redirect_uri: str = "http://localhost:8000/api/auth/google/callback"

    jwt_secret: SecretStr = SecretStr("")

    @field_validator("mongodb_uri")
    @classmethod
    def validate_mongodb_uri(cls, value: str) -> str:
        """Ensure MongoDB connection strings use a valid MongoDB URI scheme."""
        cleaned = value.strip()
        if not cleaned.startswith(("mongodb://", "mongodb+srv://")):
            raise ValueError("BILLANATOMY_MONGODB_URI must start with mongodb:// or mongodb+srv://")
        return cleaned

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        """Normalize log level names to uppercase."""
        normalized = value.strip().upper()
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if normalized not in allowed:
            raise ValueError(f"Invalid log level '{value}'. Expected one of {sorted(allowed)}")
        return normalized

    @property
    def cors_origins(self) -> list[str]:
        """Return deduplicated allowed CORS origins."""
        origins: list[str] = []
        primary = self.frontend_uri.strip().rstrip("/")
        if primary:
            origins.append(primary)
        if self.environment == "development":
            for dev_origin in ("http://localhost:3000", "http://127.0.0.1:3000"):
                if dev_origin not in origins:
                    origins.append(dev_origin)
        return origins


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
