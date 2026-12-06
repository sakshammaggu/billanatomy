"""Pydantic request and response schemas for ingestion sync state and processed emails."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.common import ObjectIdStr
from app.models.enums import ProcessedEmailStatus, SyncStatus
from app.models.processed_email import EmailAttachmentMeta, ProcessedEmail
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
    """Serialized audit view of an ingested Gmail message (without heavy HTML body)."""

    model_config = ConfigDict(from_attributes=True)

    id: ObjectIdStr
    gmail_message_id: str
    thread_id: str | None = None
    history_id: str | None = None
    sender: str
    subject: str
    received_at: datetime
    status: ProcessedEmailStatus
    service_detected: str | None = None
    bill_id: str | None = None
    has_pdf_attachment: bool
    attachments: list[EmailAttachmentMeta] = Field(default_factory=list)
    invoice_link_url: str | None = None
    fetched_pdf_sha256: str | None = None
    has_html: bool = False
    has_text: bool = False
    error: str | None = None
    raw_snippet: str | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_processed_email(cls, record: ProcessedEmail) -> ProcessedEmailResponse:
        """Convert a ProcessedEmail document into a serialized response DTO."""
        return cls.model_validate(record, from_attributes=True)


class ProcessedEmailDetailResponse(ProcessedEmailResponse):
    """Detailed view of a ProcessedEmail including stored raw HTML and plain-text body."""

    raw_html: str | None = None
    raw_text: str | None = None

    @classmethod
    def from_processed_email_detail(
        cls, record: ProcessedEmail
    ) -> ProcessedEmailDetailResponse:
        """Convert a ProcessedEmail document into a full detail DTO."""
        return cls.model_validate(record, from_attributes=True)


class ProcessedEmailListResponse(BaseModel):
    """Paginated list of processed email records."""

    model_config = ConfigDict(extra="forbid")

    items: list[ProcessedEmailResponse]
    total: int = Field(..., ge=0)
    page: int = Field(..., ge=1)
    limit: int = Field(..., ge=1)
    has_more: bool


class ProcessedEmailCounts(BaseModel):
    """Live aggregate counts of processed emails grouped by status."""

    model_config = ConfigDict(extra="forbid")

    total: int = Field(default=0, ge=0)
    processed: int = Field(default=0, ge=0)
    pending: int = Field(default=0, ge=0)
    failed: int = Field(default=0, ge=0)
    skipped: int = Field(default=0, ge=0)
    with_pdf: int = Field(default=0, ge=0)


class SyncTriggerRequest(BaseModel):
    """Optional parameters controlling a manual Gmail sync run."""

    model_config = ConfigDict(extra="forbid")

    max_results: int | None = Field(default=None, ge=1, le=500)
    days_back: int | None = Field(default=None, ge=1, le=3650)
    query: str | None = Field(default=None, max_length=500)
    force_full_backfill: bool = False
    retry_failed: bool = True
    upgrade_incomplete: bool = False
    background: bool = False


class SyncRunSummary(BaseModel):
    """Telemetry summary for a triggered Gmail sync run."""

    model_config = ConfigDict(extra="forbid")

    mode: Literal["initial", "incremental", "fallback_backfill", "background"]
    total: int = Field(default=0, ge=0)
    processed: int = Field(default=0, ge=0)
    failed: int = Field(default=0, ge=0)
    skipped: int = Field(default=0, ge=0)
    pending_parse: int = Field(default=0, ge=0)
    bills_created: int = Field(default=0, ge=0)
    bills_upgraded: int = Field(default=0, ge=0)
    already_synced_skipped: int = Field(default=0, ge=0)
    last_history_id: str | None = None
    started_at: datetime
    completed_at: datetime | None = None


class SyncTriggerResponse(BaseModel):
    """Response returned by POST /api/sync/trigger."""

    model_config = ConfigDict(extra="forbid")

    started: bool = True
    message: str
    summary: SyncRunSummary
    sync_state: SyncStateResponse


class SyncStatusOverviewResponse(BaseModel):
    """Current Gmail sync state, progress, active sender config, and email counts."""

    model_config = ConfigDict(extra="forbid")

    gmail_connected: bool
    needs_reauth: bool = False
    account_email: str | None = None
    is_syncing: bool = False
    active_services: list[str] = Field(default_factory=list)
    known_senders_count: int = Field(default=0, ge=0)
    sync_state: SyncStateResponse | None = None
    email_counts: ProcessedEmailCounts = Field(default_factory=ProcessedEmailCounts)


class SyncReparseRequest(BaseModel):
    """Parameters for re-running registered parsers over stored ProcessedEmail bodies."""

    model_config = ConfigDict(extra="forbid")

    service: str | None = Field(default=None, max_length=64)
    include_failed: bool = False
    include_skipped: bool = False
    upgrade_incomplete: bool = False
    limit: int = Field(default=200, ge=1, le=1000)


class SyncReparseResponse(BaseModel):
    """Summary of offline re-parsing over stored ProcessedEmail documents."""

    model_config = ConfigDict(extra="forbid")

    evaluated: int = Field(default=0, ge=0)
    processed: int = Field(default=0, ge=0)
    bills_created: int = Field(default=0, ge=0)
    bills_upgraded: int = Field(default=0, ge=0)
    skipped: int = Field(default=0, ge=0)
    failed: int = Field(default=0, ge=0)
    message: str
