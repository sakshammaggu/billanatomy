"""Processed email ledger model for idempotent Gmail ingestion."""

from __future__ import annotations

from datetime import datetime

from beanie import Document, Insert, Replace, Save, before_event
from pydantic import BaseModel, Field, field_validator
from pymongo import ASCENDING, DESCENDING, IndexModel

from app.models.common import (
    ensure_utc,
    normalize_slug,
    require_non_blank,
    strip_optional_str,
    utc_now,
)
from app.models.enums import ProcessedEmailStatus


class EmailAttachmentMeta(BaseModel):
    """Metadata for an email attachment discovered during Gmail sync."""

    attachment_id: str | None = Field(default=None, max_length=512)
    filename: str = Field(..., min_length=1, max_length=255)
    mime_type: str = Field(default="application/octet-stream", max_length=128)
    size_bytes: int = Field(default=0, ge=0)
    is_pdf: bool = False
    sha256: str | None = Field(default=None, max_length=64)

    @field_validator("filename")
    @classmethod
    def validate_filename(cls, value: str) -> str:
        """Ensure attachment filename is non-blank."""
        return require_non_blank(value, "Attachment filename")

    @field_validator("attachment_id", "sha256", mode="before")
    @classmethod
    def clean_optional_attachment_fields(cls, value: str | None) -> str | None:
        """Collapse empty optional attachment strings to None."""
        return strip_optional_str(value)


class ProcessedEmailFields(BaseModel):
    """Shared fields tracking ingested email processing state."""

    gmail_message_id: str = Field(..., min_length=1, max_length=128)
    thread_id: str | None = Field(default=None, max_length=128)
    history_id: str | None = Field(default=None, max_length=128)
    sender: str = Field(..., min_length=1, max_length=320)
    subject: str = Field(default="", max_length=512)
    received_at: datetime
    status: ProcessedEmailStatus = ProcessedEmailStatus.PENDING
    service_detected: str | None = Field(default=None, max_length=64)
    bill_id: str | None = Field(default=None, max_length=64)
    has_pdf_attachment: bool = False
    attachments: list[EmailAttachmentMeta] = Field(default_factory=list)
    invoice_link_url: str | None = Field(default=None, max_length=2048)
    fetched_pdf_sha256: str | None = Field(default=None, max_length=64)
    error: str | None = Field(default=None, max_length=2000)
    raw_snippet: str | None = Field(default=None, max_length=1000)
    raw_html: str | None = Field(default=None, max_length=2_000_000)
    raw_text: str | None = Field(default=None, max_length=500_000)

    @field_validator("gmail_message_id", "sender")
    @classmethod
    def validate_required_strings(cls, value: str) -> str:
        """Ensure required identifiers are non-blank."""
        return require_non_blank(value, "Field")

    @field_validator("subject")
    @classmethod
    def clean_subject(cls, value: str) -> str:
        """Strip whitespace around email subject."""
        return value.strip()

    @field_validator("service_detected", mode="before")
    @classmethod
    def clean_service(cls, value: str | None) -> str | None:
        """Normalize detected service slug when present."""
        cleaned = strip_optional_str(value)
        return normalize_slug(cleaned) if cleaned is not None else None

    @field_validator(
        "thread_id",
        "history_id",
        "bill_id",
        "invoice_link_url",
        "fetched_pdf_sha256",
        "error",
        "raw_snippet",
        mode="before",
    )
    @classmethod
    def clean_optional_fields(cls, value: str | None) -> str | None:
        """Collapse blank optional strings to None."""
        return strip_optional_str(value)

    @field_validator("raw_html", "raw_text", mode="before")
    @classmethod
    def clean_optional_body(cls, value: str | None) -> str | None:
        """Collapse whitespace-only body strings to None without stripping internal markup."""
        if value is None:
            return None
        return value if value.strip() else None

    @field_validator("received_at")
    @classmethod
    def validate_received_at(cls, value: datetime) -> datetime:
        """Normalize received_at timestamp to UTC."""
        return ensure_utc(value)

    @property
    def has_html(self) -> bool:
        """Return whether extracted HTML body content is stored."""
        return bool(self.raw_html)

    @property
    def has_text(self) -> bool:
        """Return whether extracted plain-text body content is stored."""
        return bool(self.raw_text)


class ProcessedEmail(Document, ProcessedEmailFields):
    """Idempotency and audit record stored in `processed_emails`."""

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

        name = "processed_emails"
        indexes = [
            IndexModel(
                [("gmail_message_id", ASCENDING)],
                name="uniq_gmail_message_id",
                unique=True,
            ),
            IndexModel(
                [("status", ASCENDING), ("received_at", DESCENDING)],
                name="idx_email_status_received_at",
            ),
            IndexModel(
                [("service_detected", ASCENDING), ("received_at", DESCENDING)],
                name="idx_email_service_received_at",
            ),
            IndexModel(
                [("bill_id", ASCENDING)],
                name="idx_processed_email_bill_id",
                partialFilterExpression={"bill_id": {"$type": "string"}},
            ),
        ]
