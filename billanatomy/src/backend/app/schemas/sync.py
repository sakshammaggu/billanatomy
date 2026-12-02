"""Pydantic response schemas for ingestion sync state and processed emails."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.common import ObjectIdStr
from app.models.enums import ProcessedEmailStatus, SyncStatus
from app.models.processed_email import ProcessedEmail
from app.models.sync_state import SyncState


class SyncStateResponse(BaseModel):
    """Serialized view of a source's sync watermark and run telemetry."""

    model_config = ConfigDict(from_attributes=True)

    id: ObjectIdStr
    source: str
    account_email: str | None = None
    last_history_id: str | None = None
    last_synced_at: datetime | None = None
    status: SyncStatus
    total_emails_processed: int
    current_run_total: int
    current_run_processed: int
    current_run_failed: int
    current_run_skipped: int
    last_error: str | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_sync_state(cls, state: SyncState) -> SyncStateResponse:
        """Convert a SyncState document into a serialized response DTO."""
        return cls.model_validate(state, from_attributes=True)


class ProcessedEmailResponse(BaseModel):
    """Serialized audit view of an ingested Gmail message."""

    model_config = ConfigDict(from_attributes=True)

    id: ObjectIdStr
    gmail_message_id: str
    thread_id: str | None = None
    sender: str
    subject: str
    received_at: datetime
    status: ProcessedEmailStatus
    service_detected: str | None = None
    bill_id: str | None = None
    has_pdf_attachment: bool
    error: str | None = None
    raw_snippet: str | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_processed_email(cls, record: ProcessedEmail) -> ProcessedEmailResponse:
        """Convert a ProcessedEmail document into a serialized response DTO."""
        return cls.model_validate(record, from_attributes=True)
