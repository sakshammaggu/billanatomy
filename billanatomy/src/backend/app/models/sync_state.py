"""Sync state document model tracking ingestion progress per source."""

from __future__ import annotations

from datetime import datetime

from beanie import Document, Insert, Replace, Save, before_event
from pydantic import BaseModel, Field, field_validator
from pymongo import ASCENDING, IndexModel

from app.models.common import ensure_utc, normalize_slug, strip_optional_str, utc_now
from app.models.enums import SyncStatus


class SyncStateFields(BaseModel):
    """Shared fields for source sync state tracking."""

    source: str = Field(..., min_length=1, max_length=64)
    account_email: str | None = Field(default=None, max_length=320)
    last_history_id: str | None = Field(default=None, max_length=128)
    last_synced_at: datetime | None = None
    status: SyncStatus = SyncStatus.IDLE
    total_emails_processed: int = Field(default=0, ge=0)
    current_run_total: int = Field(default=0, ge=0)
    current_run_processed: int = Field(default=0, ge=0)
    current_run_failed: int = Field(default=0, ge=0)
    current_run_skipped: int = Field(default=0, ge=0)
    last_error: str | None = Field(default=None, max_length=2000)

    @field_validator("source")
    @classmethod
    def validate_source(cls, value: str) -> str:
        """Normalize source identifier."""
        return normalize_slug(value)

    @field_validator("account_email", "last_history_id", "last_error", mode="before")
    @classmethod
    def clean_optional_fields(cls, value: str | None) -> str | None:
        """Collapse empty optional strings to None."""
        return strip_optional_str(value)

    @field_validator("last_synced_at")
    @classmethod
    def validate_last_synced_at(cls, value: datetime | None) -> datetime | None:
        """Normalize last_synced_at timestamp to UTC."""
        return ensure_utc(value) if value is not None else None


class SyncState(Document, SyncStateFields):
    """Ingestion sync watermark and run telemetry in `sync_states`."""

    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("created_at", "updated_at")
    @classmethod
    def validate_audit_timestamps(cls, value: datetime) -> datetime:
        """Normalize audit timestamps to UTC."""
        return ensure_utc(value)

    @before_event(Insert, Replace, Save)
    def touch_timestamps(self) -> None:
        """Refresh updated_at before writing to MongoDB."""
        now = utc_now()
        if self.created_at is None:
            self.created_at = now
        self.updated_at = now

    class Settings:
        """Beanie collection name and MongoDB index definitions."""

        name = "sync_states"
        indexes = [
            IndexModel([("source", ASCENDING)], name="uniq_sync_source", unique=True),
        ]
