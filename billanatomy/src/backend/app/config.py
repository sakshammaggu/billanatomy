"""Application configuration loaded from BILLANATOMY_* environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from cryptography.fernet import Fernet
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
    google_oauth_scopes: list[str] = Field(
        default_factory=lambda: ["https://www.googleapis.com/auth/gmail.readonly"]
    )
    oauth_state_ttl_seconds: int = Field(default=600, ge=60, le=3600)

    jwt_secret: SecretStr = SecretStr("")
    token_encryption_key: SecretStr = SecretStr("")

    sync_default_max_results: int = Field(default=100, ge=1, le=500)
    sync_default_backfill_days: int = Field(default=365, ge=1, le=3650)
    sync_stale_lock_seconds: int = Field(default=120, ge=30, le=86400)
    sync_gmail_batch_delay_seconds: float = Field(default=0.02, ge=0.0, le=5.0)
    sync_max_retries: int = Field(default=3, ge=0, le=10)
    blinkit_fetch_invoice_links: bool = True
    blinkit_invoice_fetch_timeout_seconds: float = Field(default=15.0, ge=1.0, le=60.0)
    blinkit_invoice_max_redirects: int = Field(default=8, ge=1, le=20)
    blinkit_invoice_max_candidate_links: int = Field(default=5, ge=1, le=10)
    pdf_max_upload_bytes: int = Field(
        default=10 * 1024 * 1024,
        ge=1024,
        le=50 * 1024 * 1024,
    )

    @field_validator("token_encryption_key")
    @classmethod
    def validate_token_encryption_key(cls, value: SecretStr) -> SecretStr:
        """Validate Fernet key format whenever an explicit encryption key is provided."""
        raw = value.get_secret_value().strip()
        if not raw:
            return SecretStr("")
        try:
            Fernet(raw.encode("utf-8"))
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "BILLANATOMY_TOKEN_ENCRYPTION_KEY must be a valid 32-byte URL-safe base64 Fernet key"
            ) from exc
        return SecretStr(raw)

    @field_validator("google_redirect_uri")
    @classmethod
    def validate_google_redirect_uri(cls, value: str) -> str:
        """Trim surrounding whitespace while preserving exact URI path characters."""
        return value.strip()

    @field_validator("google_oauth_scopes")
    @classmethod
    def validate_google_oauth_scopes(cls, value: list[str]) -> list[str]:
        """Ensure at least one non-blank OAuth scope is configured."""
        cleaned = [scope.strip() for scope in value if scope.strip()]
        if not cleaned:
            raise ValueError("BILLANATOMY_GOOGLE_OAUTH_SCOPES cannot be empty")
        return cleaned

    @property
    def is_google_oauth_configured(self) -> bool:
        """Return whether required Google OAuth client settings are populated."""
        return bool(
            self.google_client_id.strip()
            and self.google_client_secret.get_secret_value().strip()
            and self.google_redirect_uri.strip()
        )

    @property
    def google_client_config(self) -> dict[str, Any]:
        """Return Google OAuth2 'web' client configuration mapping for Flow creation."""
        return {
            "web": {
                "client_id": self.google_client_id.strip(),
                "client_secret": self.google_client_secret.get_secret_value().strip(),
                "auth_uri": self.google_auth_uri.strip(),
                "token_uri": self.google_token_uri.strip(),
                "redirect_uris": [self.google_redirect_uri.strip()],
            }
        }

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
