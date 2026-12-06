"""Deduplicated binary PDF invoice/receipt storage model in MongoDB."""

from __future__ import annotations

from datetime import datetime

from beanie import Document, Insert, Replace, Save, before_event
from pydantic import Field, field_validator
from pymongo import ASCENDING, IndexModel

from app.models.common import ensure_utc, require_non_blank, strip_optional_str, utc_now


class StoredPDF(Document):
    """Binary PDF document stored in MongoDB (`stored_pdfs`) and keyed by SHA-256."""

    sha256: str = Field(..., min_length=64, max_length=64)
    filename: str = Field(..., min_length=1, max_length=255)
    original_filename: str | None = Field(default=None, max_length=255)
    mime_type: str = Field(default="application/pdf", max_length=128)
    size_bytes: int = Field(..., ge=1)
    content: bytes
    source_service: str | None = Field(default=None, max_length=64)
    source_url: str | None = Field(default=None, max_length=2048)

    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("sha256")
    @classmethod
    def normalize_sha(cls, value: str) -> str:
        """Normalize lowercase hex SHA-256."""
        return value.strip().lower()

    @field_validator("filename")
    @classmethod
    def clean_filename(cls, value: str) -> str:
        """Ensure PDF filename is non-blank."""
        return require_non_blank(value, "PDF filename")

    @field_validator("original_filename", "source_service", "source_url", mode="before")
    @classmethod
    def clean_optional_strings(cls, value: str | None) -> str | None:
        """Collapse blank optional metadata strings to None."""
        return strip_optional_str(value)

    @field_validator("created_at", "updated_at")
    @classmethod
    def normalize_timestamps(cls, value: datetime) -> datetime:
        """Normalize storage timestamps to UTC."""
        return ensure_utc(value)

    @before_event(Insert, Replace, Save)
    def touch_updated_at(self) -> None:
        """Refresh updated_at before persisting."""
        self.updated_at = utc_now()

    class Settings:
        name = "stored_pdfs"
        indexes = [
            IndexModel([("sha256", ASCENDING)], unique=True, name="uniq_stored_pdf_sha256"),
        ]
