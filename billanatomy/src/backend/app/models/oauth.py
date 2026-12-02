"""MongoDB Beanie document models for encrypted OAuth tokens and CSRF state."""

from __future__ import annotations

from datetime import datetime

from beanie import Document, Insert, Replace, Save, before_event
from pydantic import BaseModel, Field, field_validator
from pymongo import ASCENDING, IndexModel

from app.models.common import ensure_utc, normalize_slug, require_non_blank, strip_optional_str, utc_now


class OAuthCredentialFields(BaseModel):
    """Shared fields for an encrypted OAuth2 provider credential."""

    provider: str = Field(default="google_gmail", min_length=1, max_length=64)
    account_email: str = Field(..., min_length=3, max_length=320)
    encrypted_refresh_token: str = Field(..., min_length=1)
    encrypted_access_token: str | None = None
    token_expiry: datetime | None = None
    scopes: list[str] = Field(default_factory=list)
    token_uri: str = Field(
        default="https://oauth2.googleapis.com/token",
        min_length=1,
        max_length=512,
    )
    needs_reauth: bool = False
    connected_at: datetime = Field(default_factory=utc_now)
    last_refreshed_at: datetime | None = None

    @field_validator("provider")
    @classmethod
    def validate_provider(cls, value: str) -> str:
        """Normalize provider slug."""
        return normalize_slug(value)

    @field_validator("account_email")
    @classmethod
    def validate_account_email(cls, value: str) -> str:
        """Normalize email address and verify basic structure."""
        cleaned = require_non_blank(value, "Account email").lower()
        if "@" not in cleaned or cleaned.startswith("@") or cleaned.endswith("@"):
            raise ValueError("Invalid account email address")
        return cleaned

    @field_validator("encrypted_access_token", mode="before")
    @classmethod
    def clean_optional_access_token(cls, value: str | None) -> str | None:
        """Collapse empty access token strings to None."""
        return strip_optional_str(value)

    @field_validator("scopes", mode="before")
    @classmethod
    def normalize_scopes(cls, value: list[str] | str | None) -> list[str]:
        """Deduplicate granted scopes while preserving order."""
        if value is None:
            return []
        raw_items = value.split() if isinstance(value, str) else value
        seen: set[str] = set()
        result: list[str] = []
        for item in raw_items:
            cleaned = str(item).strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                result.append(cleaned)
        return result

    @field_validator("token_expiry", "last_refreshed_at")
    @classmethod
    def validate_optional_timestamps(cls, value: datetime | None) -> datetime | None:
        """Normalize optional timestamps to UTC."""
        return ensure_utc(value) if value is not None else None

    @field_validator("connected_at")
    @classmethod
    def validate_connected_at(cls, value: datetime) -> datetime:
        """Normalize connected_at timestamp to UTC."""
        return ensure_utc(value)


class OAuthCredential(Document, OAuthCredentialFields):
    """Encrypted OAuth2 credential stored in `oauth_credentials`."""

    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("created_at", "updated_at")
    @classmethod
    def validate_audit_timestamps(cls, value: datetime) -> datetime:
        """Normalize audit timestamps to UTC."""
        return ensure_utc(value)

    @before_event(Insert, Replace, Save)
    def touch_timestamps(self) -> None:
        """Refresh updated_at before persisting to MongoDB."""
        now = utc_now()
        if self.created_at is None:
            self.created_at = now
        self.updated_at = now

    class Settings:
        """Beanie collection name and MongoDB index definitions."""

        name = "oauth_credentials"
        indexes = [
            IndexModel([("provider", ASCENDING)], name="uniq_oauth_provider", unique=True),
        ]


class OAuthState(Document):
    """Short-lived single-use OAuth CSRF state & encrypted PKCE verifier in `oauth_states`."""

    state_nonce: str = Field(..., min_length=8, max_length=256)
    provider: str = Field(default="google_gmail", min_length=1, max_length=64)
    encrypted_code_verifier: str = Field(..., min_length=1)
    expires_at: datetime
    created_at: datetime = Field(default_factory=utc_now)

    @field_validator("provider")
    @classmethod
    def validate_provider(cls, value: str) -> str:
        """Normalize provider slug."""
        return normalize_slug(value)

    @field_validator("expires_at", "created_at")
    @classmethod
    def validate_timestamps(cls, value: datetime) -> datetime:
        """Normalize timestamps to UTC."""
        return ensure_utc(value)

    class Settings:
        """Beanie collection name and MongoDB TTL + uniqueness indexes."""

        name = "oauth_states"
        indexes = [
            IndexModel([("state_nonce", ASCENDING)], name="uniq_oauth_state_nonce", unique=True),
            IndexModel(
                [("expires_at", ASCENDING)],
                name="ttl_oauth_state_expires",
                expireAfterSeconds=0,
            ),
        ]
