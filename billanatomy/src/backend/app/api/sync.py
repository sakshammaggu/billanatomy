"""Gmail email synchronization trigger, live status, and processed email audit endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response, status

from app.api.dependencies import get_db_manager, require_db_ready
from app.config import Settings, get_settings
from app.database import DatabaseManager
from app.models.enums import ProcessedEmailStatus
from app.schemas.sync import (
    ProcessedEmailDetailResponse,
    ProcessedEmailListResponse,
    ProcessedEmailResponse,
    SyncReparseRequest,
    SyncReparseResponse,
    SyncStatusOverviewResponse,
    SyncTriggerRequest,
    SyncTriggerResponse,
)
from app.services.gmail import (
    GmailConfigError,
    GmailNotConnectedError,
    GmailRateLimitError,
    GmailSyncError,
)
from app.services.sync_engine import (
    SyncAlreadyRunningError,
    SyncNotConfiguredError,
    get_processed_email_by_id,
    get_sync_status,
    list_processed_emails,
    reparse_stored_emails,
    run_sync,
)
from app.utils.crypto import EncryptionConfigurationError

router = APIRouter(prefix="/sync", tags=["sync"])


@router.post(
    "/trigger",
    response_model=SyncTriggerResponse,
    summary="Trigger manual Gmail receipt sync",
)
async def trigger_gmail_sync(
    response: Response,
    payload: SyncTriggerRequest = Body(default_factory=SyncTriggerRequest),
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> SyncTriggerResponse:
    """Trigger an initial backfill or incremental Gmail historyId sync run."""
    await require_db_ready(settings, manager)

    try:
        result = await run_sync(
            settings,
            max_results=payload.max_results,
            days_back=payload.days_back,
            query=payload.query,
            force_full_backfill=payload.force_full_backfill,
            retry_failed=payload.retry_failed,
            upgrade_incomplete=payload.upgrade_incomplete,
            background=payload.background,
        )
    except SyncAlreadyRunningError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except (
        SyncNotConfiguredError,
        GmailNotConnectedError,
        GmailConfigError,
        EncryptionConfigurationError,
    ) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except GmailRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc
    except GmailSyncError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    if payload.background:
        response.status_code = status.HTTP_202_ACCEPTED
    return result


@router.get(
    "/status",
    response_model=SyncStatusOverviewResponse,
    summary="Get current Gmail sync state and progress",
)
async def sync_status(
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> SyncStatusOverviewResponse:
    """Return active sync state, current run counters, and ingested email counts."""
    await require_db_ready(settings, manager)
    return await get_sync_status(settings)


@router.get(
    "/emails",
    response_model=ProcessedEmailListResponse,
    summary="List ingested Gmail messages in sync ledger",
)
async def sync_emails(
    email_status: ProcessedEmailStatus | None = Query(default=None, alias="status"),
    service: str | None = Query(default=None),
    has_pdf: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> ProcessedEmailListResponse:
    """List processed, pending, skipped, and failed Gmail messages recorded by the sync engine."""
    await require_db_ready(settings, manager)
    items, total = await list_processed_emails(
        status_filter=email_status,
        service_detected=service,
        has_pdf_attachment=has_pdf,
        page=page,
        limit=limit,
    )
    return ProcessedEmailListResponse(
        items=[ProcessedEmailResponse.from_processed_email(doc) for doc in items],
        total=total,
        page=page,
        limit=limit,
        has_more=(page * limit) < total,
    )


@router.get(
    "/emails/{email_id}",
    response_model=ProcessedEmailDetailResponse,
    summary="Inspect a single ingested email record",
)
async def sync_email_detail(
    email_id: str,
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> ProcessedEmailDetailResponse:
    """Return full details including extracted HTML/text and attachment metadata."""
    await require_db_ready(settings, manager)
    record = await get_processed_email_by_id(email_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Processed email record not found.",
        )
    return ProcessedEmailDetailResponse.from_processed_email_detail(record)


@router.post(
    "/reparse",
    response_model=SyncReparseResponse,
    summary="Re-run registered parsers over stored pending emails",
)
async def reparse_emails(
    payload: SyncReparseRequest = Body(default_factory=SyncReparseRequest),
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> SyncReparseResponse:
    """Re-parse stored pending (and optionally failed/skipped) emails without calling Gmail."""
    await require_db_ready(settings, manager)
    try:
        return await reparse_stored_emails(
            service=payload.service,
            include_failed=payload.include_failed,
            include_skipped=payload.include_skipped,
            upgrade_incomplete=payload.upgrade_incomplete,
            limit=payload.limit,
            settings=settings,
        )
    except SyncAlreadyRunningError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
