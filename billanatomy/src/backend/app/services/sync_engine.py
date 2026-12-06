"""Email sync orchestrator fetching Gmail receipts, classifying senders, and storing raw payloads."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime
import hashlib
import importlib.util
import logging
from typing import Any, Literal

from beanie import PydanticObjectId, SortDirection
from googleapiclient.discovery import Resource
from pymongo.errors import DuplicateKeyError

from app.config import Settings, get_settings
from app.models.bill import Bill
from app.models.common import ensure_utc, utc_now
from app.models.enums import DetailLevel, ProcessedEmailStatus, ServiceName, SourceType, SyncStatus
from app.models.oauth import OAuthCredential
from app.models.processed_email import EmailAttachmentMeta, ProcessedEmail
from app.models.stored_pdf import StoredPDF
from app.models.sync_state import SyncState
from app.parsers.base import (
    BaseEmailParser,
    extract_order_ref,
    is_non_receipt_subject,
    round_currency,
)
from app.parsers.blinkit import _BLINKIT_ORDER_REF_PATTERNS, extract_blinkit_invoice_links
from app.parsers.district import DistrictEmailParser, extract_district_identifiers
from app.parsers.pdf_parser import PDFBillParser, PDFParserError, parse_pdf_bytes
from app.parsers.uber import UberEmailParser
from app.parsers.registry import (
    SenderClassification,
    build_gmail_sender_query,
    classify_email as registry_classify_email,
    get_active_catalog_services,
    get_known_senders,
    get_parser,
)
from app.schemas.sync import (
    ProcessedEmailCounts,
    SyncReparseResponse,
    SyncRunSummary,
    SyncStateResponse,
    SyncStatusOverviewResponse,
    SyncTriggerResponse,
)
from app.services.bill_service import (
    apply_bill_upgrade,
    parse_object_id,
    persist_parsed_bill,
    resolve_canonical_merchant,
    should_upgrade_existing_bill,
)
from app.services.blinkit_invoice import fetch_blinkit_invoice_pdf_from_email
from app.services.district_bundle import (
    build_merged_district_bill,
    find_district_bundle_siblings,
    find_existing_district_bundle_bill,
    gather_district_bundle_pdfs,
    link_district_siblings_to_bill,
)
from app.services.uber_receipt import UberReceiptResolution, resolve_uber_receipt_pdf
from app.services.gmail import (
    GMAIL_SYNC_SOURCE,
    GOOGLE_GMAIL_PROVIDER,
    ExtractedAttachment,
    GmailHistoryExpiredError,
    GmailMessageNotFoundError,
    GmailNotConnectedError,
    ParsedEmailHeaders,
    build_gmail_service,
    extract_attachments,
    extract_html_body,
    extract_text_body,
    fetch_emails_initial,
    fetch_emails_since,
    get_auth_status,
    get_email_content,
    parse_email_headers,
)
from app.services.pdf_storage import (
    PDFStorageCandidate,
    extract_sha256_from_raw_ref,
    persist_bill_source_pdfs,
)

logger = logging.getLogger(__name__)

_MAX_RAW_HTML_CHARS = 1_900_000
_MAX_RAW_TEXT_CHARS = 450_000
_MAX_SNIPPET_CHARS = 950

_sync_lock: asyncio.Lock | None = None
_sync_lock_loop: asyncio.AbstractEventLoop | None = None
_active_sync_tasks: dict[str, asyncio.Task[Any]] = {}


class SyncEngineError(Exception):
    """Base error raised by the Gmail sync orchestrator."""


class SyncAlreadyRunningError(SyncEngineError):
    """Raised when a sync run is requested while another sync is actively running."""


class SyncNotConfiguredError(SyncEngineError):
    """Raised when Gmail is disconnected or requires reconnection before syncing."""


@dataclass(frozen=True, slots=True)
class _ParseEmailBillResult:
    """Outcome of parsing an email (HTML, attached PDF, or linked invoice PDF) into a Bill."""

    status: ProcessedEmailStatus
    bill_id: str | None = None
    error: str | None = None
    bill_created: bool = False
    bill_upgraded: bool = False
    invoice_link_url: str | None = None
    fetched_pdf_sha256: str | None = None


@dataclass(frozen=True, slots=True)
class _MessageProcessResult:
    """Structured outcome for processing a single Gmail message."""

    outcome: Literal["processed", "skipped", "failed"]
    is_pending_parse: bool = False
    bill_created: bool = False
    bill_upgraded: bool = False
    was_previously_counted: bool = False
    already_synced_skipped: bool = False


def _get_sync_lock() -> asyncio.Lock:
    """Bind the sync mutual-exclusion lock lazily to the active event loop."""
    global _sync_lock, _sync_lock_loop
    loop = asyncio.get_running_loop()
    if _sync_lock is None or _sync_lock_loop is not loop:
        _sync_lock = asyncio.Lock()
        _sync_lock_loop = loop
    return _sync_lock


def classify_email(
    sender: str,
    subject: str = "",
    *,
    active_only: bool = True,
    has_pdf: bool = False,
) -> SenderClassification | None:
    """Classify an email sender/subject using SERVICE_CATALOG via the parser registry."""
    return registry_classify_email(
        sender,
        subject,
        active_only=active_only,
        has_pdf=has_pdf,
    )


def _is_pdf_parser_available() -> bool:
    """Return True when the PDF parser module (PR 6+) is available."""
    try:
        return importlib.util.find_spec("app.parsers.pdf_parser") is not None
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


def _truncate_text(value: str | None, max_chars: int) -> str | None:
    """Clamp large extracted email text cleanly within MongoDB field limits."""
    if value is None:
        return None
    if len(value) <= max_chars:
        return value
    return value[:max_chars]


def _to_attachment_meta(item: ExtractedAttachment) -> EmailAttachmentMeta:
    """Convert an ExtractedAttachment payload into persistent metadata."""
    return EmailAttachmentMeta(
        attachment_id=item.attachment_id,
        filename=item.filename,
        mime_type=item.mime_type,
        size_bytes=item.size_bytes,
        is_pdf=item.is_pdf,
        sha256=item.sha256,
    )


def _is_stale_sync_lock(sync_state: SyncState, settings: Settings) -> bool:
    """Return True when a `syncing` SyncState record exceeded the stale lock timeout."""
    if sync_state.status != SyncStatus.SYNCING:
        return False
    age_seconds = (utc_now() - ensure_utc(sync_state.updated_at)).total_seconds()
    return age_seconds >= settings.sync_stale_lock_seconds


async def _acquire_sync_slot(
    *,
    account_email: str,
    settings: Settings,
) -> SyncState:
    """Atomically transition Gmail SyncState to SYNCING or raise SyncAlreadyRunningError."""
    async with _get_sync_lock():
        active_task = _active_sync_tasks.get(GMAIL_SYNC_SOURCE)
        if active_task is not None and not active_task.done():
            raise SyncAlreadyRunningError("A Gmail sync is already running.")

        sync_state = await SyncState.find_one(SyncState.source == GMAIL_SYNC_SOURCE)
        if sync_state is None:
            sync_state = SyncState(
                source=GMAIL_SYNC_SOURCE,
                account_email=account_email,
                status=SyncStatus.SYNCING,
            )
            await sync_state.insert()
            return sync_state

        if sync_state.status == SyncStatus.SYNCING and not _is_stale_sync_lock(
            sync_state, settings
        ):
            raise SyncAlreadyRunningError("A Gmail sync is already running.")

        if sync_state.status == SyncStatus.SYNCING:
            logger.warning(
                "Reclaiming stale Gmail sync lock last updated at %s",
                sync_state.updated_at,
            )

        sync_state.account_email = account_email
        sync_state.status = SyncStatus.SYNCING
        sync_state.current_run_total = 0
        sync_state.current_run_processed = 0
        sync_state.current_run_failed = 0
        sync_state.current_run_skipped = 0
        sync_state.last_error = None
        await sync_state.save()
        return sync_state


async def _upsert_processed_email(
    existing: ProcessedEmail | None,
    *,
    gmail_message_id: str,
    thread_id: str | None,
    history_id: str | None,
    sender: str,
    subject: str,
    received_at: datetime,
    status: ProcessedEmailStatus,
    service_detected: str | None = None,
    bill_id: str | None = None,
    has_pdf_attachment: bool = False,
    attachments: list[EmailAttachmentMeta] | None = None,
    invoice_link_url: str | None = None,
    fetched_pdf_sha256: str | None = None,
    error: str | None = None,
    raw_snippet: str | None = None,
    raw_html: str | None = None,
    raw_text: str | None = None,
) -> ProcessedEmail:
    """Create or update a ProcessedEmail audit record idempotently."""
    target = existing or await ProcessedEmail.find_one(
        ProcessedEmail.gmail_message_id == gmail_message_id
    )
    cleaned_attachments = attachments or []
    cleaned_snippet = _truncate_text(raw_snippet, _MAX_SNIPPET_CHARS)
    cleaned_html = _truncate_text(raw_html, _MAX_RAW_HTML_CHARS)
    cleaned_text = _truncate_text(raw_text, _MAX_RAW_TEXT_CHARS)
    cleaned_error = error[:1950] if error else None

    if target is not None:
        target.thread_id = thread_id
        target.history_id = history_id
        target.sender = sender[:320]
        target.subject = subject[:512]
        target.received_at = received_at
        target.status = status
        target.service_detected = service_detected
        target.bill_id = bill_id
        target.has_pdf_attachment = has_pdf_attachment
        target.attachments = cleaned_attachments
        if invoice_link_url is not None:
            target.invoice_link_url = invoice_link_url[:2048]
        if fetched_pdf_sha256 is not None:
            target.fetched_pdf_sha256 = fetched_pdf_sha256[:64]
        target.error = cleaned_error
        target.raw_snippet = cleaned_snippet
        target.raw_html = cleaned_html
        target.raw_text = cleaned_text
        await target.save()
        return target

    doc = ProcessedEmail(
        gmail_message_id=gmail_message_id,
        thread_id=thread_id,
        history_id=history_id,
        sender=sender[:320],
        subject=subject[:512],
        received_at=received_at,
        status=status,
        service_detected=service_detected,
        bill_id=bill_id,
        has_pdf_attachment=has_pdf_attachment,
        attachments=cleaned_attachments,
        invoice_link_url=invoice_link_url[:2048] if invoice_link_url else None,
        fetched_pdf_sha256=fetched_pdf_sha256[:64] if fetched_pdf_sha256 else None,
        error=cleaned_error,
        raw_snippet=cleaned_snippet,
        raw_html=cleaned_html,
        raw_text=cleaned_text,
    )
    try:
        await doc.insert()
        return doc
    except DuplicateKeyError:
        concurrent = await ProcessedEmail.find_one(
            ProcessedEmail.gmail_message_id == gmail_message_id
        )
        if concurrent is None:
            raise
        concurrent.status = status
        concurrent.service_detected = service_detected
        concurrent.bill_id = bill_id
        concurrent.has_pdf_attachment = has_pdf_attachment
        concurrent.attachments = cleaned_attachments
        if invoice_link_url is not None:
            concurrent.invoice_link_url = invoice_link_url[:2048]
        if fetched_pdf_sha256 is not None:
            concurrent.fetched_pdf_sha256 = fetched_pdf_sha256[:64]
        concurrent.error = cleaned_error
        concurrent.raw_snippet = cleaned_snippet
        concurrent.raw_html = cleaned_html
        concurrent.raw_text = cleaned_text
        await concurrent.save()
        return concurrent


_DETAIL_LEVEL_RANK: dict[DetailLevel, int] = {
    DetailLevel.TOTALS_ONLY: 1,
    DetailLevel.PARSED_NEEDS_CHECK: 2,
    DetailLevel.FULL: 3,
}


def _bill_quality_key(bill: Bill) -> tuple[int, int, int, int, float]:
    """Rank parsed bills preferring itemized Order_ID summaries over partial tax/fee invoices."""
    file_hint = (
        bill.source_file_path
        or str(bill.metadata.get("pdf_original_filename") or "")
    ).strip().lower()
    if "order_id" in file_hint or "order_summary" in file_hint:
        summary_priority = 2
    elif (
        "order_invoice" in file_hint
        or "restaurant_invoice" in file_hint
        or "user_charge" in file_hint
    ):
        summary_priority = 0
    else:
        summary_priority = 1

    return (
        1 if bill.items else 0,
        _DETAIL_LEVEL_RANK.get(bill.detail_level, 0),
        summary_priority,
        len(bill.items),
        round_currency(bill.total_paid),
    )


async def _try_parse_pdf_attachments(
    *,
    attachments: list[ExtractedAttachment],
    service_slug: str,
    received_at: datetime,
    gmail_message_id: str,
) -> tuple[Bill | None, str | None]:
    """Attempt PDF extraction across all downloaded PDF attachments on an email."""
    pdf_candidates: list[Bill] = []
    last_error: str | None = None

    for att in attachments:
        if not att.is_pdf or not att.data:
            continue
        try:
            parsed = await parse_pdf_bytes(
                att.data,
                filename=att.filename,
                received_at=received_at,
                service_hint=service_slug,
                source_email_id=gmail_message_id,
                raise_on_empty_bill=False,
            )
            if parsed.bill is not None:
                pdf_candidates.append(parsed.bill)
            else:
                last_error = (
                    f"PDF attachment '{att.filename}' did not contain recognizable bill data."
                )
        except PDFParserError as exc:
            last_error = f"PDF attachment '{att.filename}': {exc}"
            logger.warning(
                "PDF parse failed for Gmail message %s (%s): %s",
                gmail_message_id,
                att.filename,
                exc,
            )

    if not pdf_candidates:
        return None, last_error

    best_pdf = max(pdf_candidates, key=_bill_quality_key)
    return best_pdf, None


def _select_preferred_bill(
    *,
    pdf_bill: Bill | None,
    html_bill: Bill | None,
) -> Bill | None:
    """Prefer parsed PDF bill over HTML body when both exist (without discarding FULL detail for TOTALS_ONLY)."""
    if pdf_bill is None:
        return html_bill
    if html_bill is None:
        return pdf_bill

    pdf_key = (
        1 if pdf_bill.items else 0,
        _DETAIL_LEVEL_RANK.get(pdf_bill.detail_level, 0),
        len(pdf_bill.items),
    )
    html_key = (
        1 if html_bill.items else 0,
        _DETAIL_LEVEL_RANK.get(html_bill.detail_level, 0),
        len(html_bill.items),
    )
    if pdf_key >= html_key:
        if not pdf_bill.order_ref and html_bill.order_ref:
            pdf_bill.order_ref = html_bill.order_ref
        if not pdf_bill.payment_method and html_bill.payment_method:
            pdf_bill.payment_method = html_bill.payment_method
        return pdf_bill

    if pdf_bill.metadata:
        for key in ("pdf_filename", "pdf_sha256", "pdf_page_count"):
            if key in pdf_bill.metadata and key not in html_bill.metadata:
                html_bill.metadata[key] = pdf_bill.metadata[key]
    return html_bill


@dataclass(slots=True)
class _LinkedBlinkitPDFOutcome:
    """Result from fetching and parsing a Blinkit invoice URL inside an email."""

    bill: Bill | None
    error: str | None = None
    source_url: str | None = None
    sha256: str | None = None
    pdf_bytes: bytes | None = None
    filename: str | None = None


async def _try_parse_blinkit_linked_pdf(
    *,
    subject: str,
    received_at: datetime,
    html_content: str | None,
    text_content: str | None,
    gmail_message_id: str,
    settings: Settings | None,
) -> _LinkedBlinkitPDFOutcome:
    """Resolve Blinkit invoice links in an email, download the PDF, and parse a Bill."""
    fetched_pdf, fetch_err, _ = await fetch_blinkit_invoice_pdf_from_email(
        html_content,
        text_content,
        settings=settings,
    )
    if fetched_pdf is None:
        return _LinkedBlinkitPDFOutcome(bill=None, error=fetch_err)

    try:
        parsed_result = await parse_pdf_bytes(
            fetched_pdf.pdf_bytes,
            filename=fetched_pdf.filename,
            received_at=received_at,
            service_hint=ServiceName.BLINKIT.value,
            force_service=True,
            source_email_id=gmail_message_id,
            raise_on_empty_bill=False,
        )
    except PDFParserError as exc:
        logger.warning(
            "Linked Blinkit PDF parse failed for email %s (%s): %s",
            gmail_message_id,
            fetched_pdf.final_url,
            exc,
        )
        return _LinkedBlinkitPDFOutcome(
            bill=None,
            error=f"Linked Blinkit PDF '{fetched_pdf.filename}': {exc}",
            source_url=fetched_pdf.source_url,
            sha256=fetched_pdf.sha256,
            pdf_bytes=fetched_pdf.pdf_bytes,
            filename=fetched_pdf.filename,
        )

    linked_bill = parsed_result.bill
    if linked_bill is None:
        return _LinkedBlinkitPDFOutcome(
            bill=None,
            error=f"Linked Blinkit PDF '{fetched_pdf.filename}' did not contain recognizable bill data.",
            source_url=fetched_pdf.source_url,
            sha256=fetched_pdf.sha256,
            pdf_bytes=fetched_pdf.pdf_bytes,
            filename=fetched_pdf.filename,
        )

    if not linked_bill.order_ref:
        fallback_ref = extract_order_ref(
            "\n".join(part for part in (text_content, html_content) if part),
            _BLINKIT_ORDER_REF_PATTERNS,
        ) or extract_order_ref(subject, _BLINKIT_ORDER_REF_PATTERNS)
        if fallback_ref:
            linked_bill.order_ref = fallback_ref[:128]

    linked_bill.metadata["invoice_source"] = "email_link"
    linked_bill.metadata["invoice_link_url"] = fetched_pdf.source_url
    linked_bill.metadata["invoice_final_url"] = fetched_pdf.final_url
    linked_bill.metadata["invoice_redirects_followed"] = fetched_pdf.redirects_followed
    return _LinkedBlinkitPDFOutcome(
        bill=linked_bill,
        error=None,
        source_url=fetched_pdf.source_url,
        sha256=fetched_pdf.sha256,
        pdf_bytes=fetched_pdf.pdf_bytes,
        filename=fetched_pdf.filename,
    )


def _build_pdf_storage_candidates(
    parsed_bill: Bill,
    *,
    pdf_attachments: list[ExtractedAttachment],
    linked_outcome: _LinkedBlinkitPDFOutcome | None = None,
    uber_res: UberReceiptResolution | None = None,
    max_pdf_bytes: int,
) -> list[PDFStorageCandidate]:
    """Collect valid %PDF attachment/link binary payloads for MongoDB StoredPDF persistence."""
    primary_sha = extract_sha256_from_raw_ref(parsed_bill.raw_content_ref) or (
        str(parsed_bill.metadata.get("pdf_sha256") or "").strip().lower() or None
    )
    candidates: list[PDFStorageCandidate] = []
    for att in pdf_attachments:
        if (
            att.data
            and att.data.lstrip().startswith(b"%PDF")
            and len(att.data) <= max_pdf_bytes
        ):
            sha = (att.sha256 or hashlib.sha256(att.data).hexdigest()).strip().lower()
            candidates.append(
                PDFStorageCandidate(
                    original_filename=att.filename,
                    pdf_bytes=att.data,
                    sha256=sha,
                    size_bytes=len(att.data),
                    source_kind="attachment",
                    is_primary=bool(primary_sha and sha == primary_sha),
                )
            )
    if linked_outcome is not None and linked_outcome.pdf_bytes and linked_outcome.sha256:
        linked_sha = linked_outcome.sha256.strip().lower()
        if len(linked_outcome.pdf_bytes) <= max_pdf_bytes:
            candidates.append(
                PDFStorageCandidate(
                    original_filename=linked_outcome.filename,
                    pdf_bytes=linked_outcome.pdf_bytes,
                    sha256=linked_sha,
                    size_bytes=len(linked_outcome.pdf_bytes),
                    source_kind="email_link",
                    source_url=linked_outcome.source_url,
                    is_primary=bool(primary_sha and linked_sha == primary_sha),
                )
            )
    if uber_res is not None and uber_res.pdf_bytes and uber_res.sha256:
        uber_sha = uber_res.sha256.strip().lower()
        if len(uber_res.pdf_bytes) <= max_pdf_bytes:
            candidates.append(
                PDFStorageCandidate(
                    original_filename=uber_res.filename,
                    pdf_bytes=uber_res.pdf_bytes,
                    sha256=uber_sha,
                    size_bytes=len(uber_res.pdf_bytes),
                    source_kind="email_link",
                    source_url=uber_res.direct_pdf_url or uber_res.email_button_url,
                    is_primary=bool(primary_sha and uber_sha == primary_sha),
                )
            )
    return candidates


async def _try_parse_email_to_bill(
    *,
    service_slug: str,
    sender: str,
    subject: str,
    received_at: datetime,
    html_content: str | None,
    text_content: str | None,
    gmail_message_id: str,
    attachments: list[ExtractedAttachment] | None = None,
    settings: Settings | None = None,
    gmail_client: Resource | None = None,
    download_pdfs: bool = True,
) -> _ParseEmailBillResult:
    """Parse PDF attachments, Blinkit invoice links, and/or email body into a structured Bill."""
    if is_non_receipt_subject(subject):
        logger.info(
            "Skipped non-receipt email %s for service '%s' (subject=%r)",
            gmail_message_id,
            service_slug,
            subject[:120],
        )
        return _ParseEmailBillResult(
            status=ProcessedEmailStatus.SKIPPED,
            error=f"Message did not match parser receipt rules for '{service_slug}'.",
        )

    parser = get_parser(service_slug)
    pdf_attachments = [att for att in (attachments or []) if att.is_pdf and att.data]
    has_pdf_bytes = bool(pdf_attachments)
    html_allowed = bool(parser is not None and await parser.can_parse(sender, subject))

    if parser is None and not has_pdf_bytes:
        return _ParseEmailBillResult(status=ProcessedEmailStatus.PENDING)

    if not html_allowed and not has_pdf_bytes:
        logger.info(
            "Skipped non-receipt email %s for service '%s' (subject=%r)",
            gmail_message_id,
            service_slug,
            subject[:120],
        )
        return _ParseEmailBillResult(
            status=ProcessedEmailStatus.SKIPPED,
            error=f"Message did not match parser receipt rules for '{service_slug}'.",
        )

    max_pdf_bytes = settings.pdf_max_upload_bytes if settings is not None else 15 * 1024 * 1024

    # District sends 3 correlated emails at the same date & time (ticket mail + bill summary PDF + charges invoice PDF).
    if service_slug == ServiceName.DISTRICT.value:
        cur_order_id, cur_booking_id = extract_district_identifiers(
            text_content or html_content or "",
            subject,
            [a.filename for a in (attachments or []) if a.filename],
        )
        siblings = await find_district_bundle_siblings(
            gmail_message_id=gmail_message_id,
            received_at=received_at,
            district_order_id=cur_order_id,
            booking_id=cur_booking_id,
        )
        if siblings:
            bundle_pdfs = await gather_district_bundle_pdfs(
                siblings,
                list(attachments or []),
                gmail_client=gmail_client,
                settings=settings,
                download_pdfs=download_pdfs,
            )
            merged_bill, canonical_msg_id, bundle_err = await build_merged_district_bill(
                gmail_message_id=gmail_message_id,
                sender=sender,
                subject=subject,
                received_at=received_at,
                html_content=html_content,
                text_content=text_content,
                siblings=siblings,
                bundle_pdfs=bundle_pdfs,
            )
            if merged_bill is not None:
                storage_candidates = _build_pdf_storage_candidates(
                    merged_bill,
                    pdf_attachments=bundle_pdfs,
                    max_pdf_bytes=max_pdf_bytes,
                )
                if storage_candidates:
                    await persist_bill_source_pdfs(merged_bill, storage_candidates)

                existing_bundle_bill = await find_existing_district_bundle_bill(
                    current_msg_id=gmail_message_id,
                    siblings=siblings,
                    master_bill=merged_bill,
                )
                if existing_bundle_bill is not None:
                    created = False
                    upgraded = False
                    needs_bundle_refresh = (
                        should_upgrade_existing_bill(existing_bundle_bill, merged_bill)
                        or (
                            not existing_bundle_bill.is_reviewed
                            and (
                                len(merged_bill.source_pdfs) != len(existing_bundle_bill.source_pdfs)
                                or existing_bundle_bill.metadata.get("district_order_id") != merged_bill.metadata.get("district_order_id")
                            )
                        )
                    )
                    if needs_bundle_refresh:
                        if merged_bill.canonical_merchant is None:
                            merged_bill.canonical_merchant = await resolve_canonical_merchant(
                                merged_bill.source_service,
                                merged_bill.merchant_name,
                            )
                        apply_bill_upgrade(existing_bundle_bill, merged_bill)
                        await existing_bundle_bill.save()
                        upgraded = True
                    saved_bill = existing_bundle_bill
                else:
                    saved_bill, created, upgraded = await persist_parsed_bill(
                        merged_bill,
                        gmail_message_id=canonical_msg_id or gmail_message_id,
                    )

                await link_district_siblings_to_bill(siblings, bill_id=str(saved_bill.id))
                return _ParseEmailBillResult(
                    status=ProcessedEmailStatus.PROCESSED,
                    bill_id=str(saved_bill.id),
                    bill_created=created,
                    bill_upgraded=upgraded,
                )
            if bundle_err and not html_content and not text_content:
                return _ParseEmailBillResult(
                    status=ProcessedEmailStatus.FAILED,
                    error=bundle_err,
                )

    pdf_bill: Bill | None = None
    pdf_error: str | None = None
    if has_pdf_bytes and _is_pdf_parser_available():
        pdf_bill, pdf_error = await _try_parse_pdf_attachments(
            attachments=pdf_attachments,
            service_slug=service_slug,
            received_at=received_at,
            gmail_message_id=gmail_message_id,
        )

    invoice_link_url: str | None = None
    fetched_pdf_sha256: str | None = None
    link_error: str | None = None
    linked_outcome: _LinkedBlinkitPDFOutcome | None = None
    if (
        service_slug == ServiceName.BLINKIT.value
        and html_allowed
        and (settings is None or settings.blinkit_fetch_invoice_links)
        and _is_pdf_parser_available()
        and bool(html_content or text_content)
        and (pdf_bill is None or pdf_bill.detail_level != DetailLevel.FULL)
    ):
        linked_outcome = await _try_parse_blinkit_linked_pdf(
            subject=subject,
            received_at=received_at,
            html_content=html_content,
            text_content=text_content,
            gmail_message_id=gmail_message_id,
            settings=settings,
        )
        link_error = linked_outcome.error
        invoice_link_url = linked_outcome.source_url
        fetched_pdf_sha256 = linked_outcome.sha256
        if linked_outcome.bill is not None:
            pdf_bill = _select_preferred_bill(pdf_bill=linked_outcome.bill, html_bill=pdf_bill)

    uber_res: UberReceiptResolution | None = None
    if (
        service_slug == ServiceName.UBER.value
        and html_allowed
        and pdf_bill is None
        and bool(html_content or text_content)
    ):
        uber_res = await resolve_uber_receipt_pdf(
            html_content,
            text_content,
            settings=settings,
        )
        if uber_res is not None:
            invoice_link_url = uber_res.direct_pdf_url or uber_res.email_button_url
            fetched_pdf_sha256 = uber_res.sha256
            if uber_res.pdf_bytes and _is_pdf_parser_available():
                try:
                    uber_pdf_parsed = await parse_pdf_bytes(
                        uber_res.pdf_bytes,
                        filename=uber_res.filename or "uber_trip_receipt.pdf",
                        received_at=received_at,
                        service_hint=ServiceName.UBER.value,
                        force_service=True,
                        source_email_id=gmail_message_id,
                        raise_on_empty_bill=False,
                    )
                    if uber_pdf_parsed.bill is not None:
                        pdf_bill = uber_pdf_parsed.bill
                except PDFParserError as exc:
                    logger.debug("Uber PDF URL downloaded non-parseable PDF: %s", exc)

    html_bill: Bill | None = None
    body_to_parse = html_content or text_content
    if html_allowed and parser is not None and body_to_parse:
        html_bill = await parser.parse(body_to_parse, subject, received_at)

    if not body_to_parse and pdf_bill is None:
        detail = pdf_error or link_error or "Email had neither HTML, plain-text body, nor parseable PDF attachment."
        logger.warning(
            "Failed parsing email %s for service '%s': %s",
            gmail_message_id,
            service_slug,
            detail,
        )
        return _ParseEmailBillResult(
            status=ProcessedEmailStatus.FAILED,
            error=detail,
            invoice_link_url=invoice_link_url,
            fetched_pdf_sha256=fetched_pdf_sha256,
        )

    parsed_bill = _select_preferred_bill(pdf_bill=pdf_bill, html_bill=html_bill)
    if parsed_bill is None:
        if link_error is not None:
            logger.warning(
                "Blinkit invoice link fetch/parse failed for email %s: %s",
                gmail_message_id,
                link_error,
            )
            return _ParseEmailBillResult(
                status=ProcessedEmailStatus.FAILED,
                error=link_error,
                invoice_link_url=invoice_link_url,
                fetched_pdf_sha256=fetched_pdf_sha256,
            )

        logger.info(
            "No bill data extracted from email %s by '%s' parser (subject=%r)",
            gmail_message_id,
            service_slug,
            subject[:120],
        )
        return _ParseEmailBillResult(
            status=ProcessedEmailStatus.SKIPPED,
            error=pdf_error or f"No bill data extracted by '{service_slug}' parser.",
        )

    if parsed_bill.detail_level == DetailLevel.PARSED_NEEDS_CHECK:
        logger.warning(
            "Bill validation mismatch on email %s (%s, source=%s): items=%.2f charges=%.2f upfront_discount=%.2f total_paid=%.2f",
            gmail_message_id,
            service_slug,
            parsed_bill.source_type,
            parsed_bill.items_subtotal,
            parsed_bill.charges.total_charges,
            parsed_bill.discounts.upfront_discount,
            parsed_bill.total_paid,
        )

    if uber_res is not None:
        resolved_url = uber_res.direct_pdf_url or uber_res.email_button_url
        parsed_bill.metadata["receipt_pdf_url"] = resolved_url
        if uber_res.email_button_url and uber_res.email_button_url != resolved_url:
            parsed_bill.metadata["receipt_pdf_email_url"] = uber_res.email_button_url
        parsed_bill.metadata["receipt_pdf_requires_auth"] = uber_res.requires_auth

    storage_candidates = _build_pdf_storage_candidates(
        parsed_bill,
        pdf_attachments=pdf_attachments,
        linked_outcome=linked_outcome,
        uber_res=uber_res,
        max_pdf_bytes=max_pdf_bytes,
    )
    if storage_candidates:
        await persist_bill_source_pdfs(parsed_bill, storage_candidates)

    saved_bill, created, upgraded = await persist_parsed_bill(
        parsed_bill,
        gmail_message_id=gmail_message_id,
    )
    return _ParseEmailBillResult(
        status=ProcessedEmailStatus.PROCESSED,
        bill_id=str(saved_bill.id),
        bill_created=created,
        bill_upgraded=upgraded,
        invoice_link_url=invoice_link_url,
        fetched_pdf_sha256=fetched_pdf_sha256,
    )


def _is_bill_upgrade_candidate(bill: Bill | None, email_doc: ProcessedEmail) -> bool:
    """Return True when an existing Bill has room for richer PDF/item extraction, timezone fix, or DB PDF links."""
    if bill is None or bill.is_reviewed:
        return False
    if bill.detail_level != DetailLevel.FULL:
        return True
    if not bill.items and (
        email_doc.has_pdf_attachment
        or email_doc.service_detected == ServiceName.BLINKIT.value
        or bill.source_type != SourceType.PDF
    ):
        return True
    if bill.source_type == SourceType.PDF and bill.parser_version != f"pdf:{PDFBillParser.parser_version}":
        return True
    if bill.source_type == SourceType.EMAIL and bill.parser_version != BaseEmailParser.parser_version:
        return True
    if bill.source_service == ServiceName.DISTRICT.value and (
        not bill.source_pdfs
        or bill.parser_version != DistrictEmailParser.parser_version
        or bill.metadata.get("is_partial_charges_invoice")
        or not bill.metadata.get("district_order_id")
    ):
        return True
    if bill.source_service == ServiceName.UBER.value and (
        ("receipt_pdf_url" not in bill.metadata and not bill.source_pdfs)
        or (bill.source_type == SourceType.EMAIL and bill.parser_version != UberEmailParser.parser_version)
    ):
        return True
    if (
        email_doc.has_pdf_attachment
        or email_doc.fetched_pdf_sha256
        or bill.source_type == SourceType.PDF
    ) and not bill.source_pdfs:
        return True
    file_hint = (
        bill.source_file_path
        or str(bill.metadata.get("pdf_original_filename") or "")
    ).strip().lower()
    if (
        "order_invoice" in file_hint
        or "restaurant_invoice" in file_hint
        or "user_charge" in file_hint
    ):
        return True
    return False


def _should_skip_existing_email(
    existing: ProcessedEmail,
    *,
    retry_failed: bool,
    upgrade_incomplete: bool = False,
    existing_bill: Bill | None = None,
) -> bool:
    """Return True if an already-recorded Gmail message needs no further work in this run."""
    if existing.status == ProcessedEmailStatus.PROCESSED:
        if upgrade_incomplete and _is_bill_upgrade_candidate(existing_bill, existing):
            return False
        return True
    if existing.status == ProcessedEmailStatus.SKIPPED:
        if existing.service_detected:
            from app.models.catalog import is_service_active

            if is_service_active(existing.service_detected):
                if (
                    existing.service_detected == ServiceName.DISTRICT.value
                    and upgrade_incomplete
                    and (existing.has_pdf_attachment or existing.bill_id is None)
                ):
                    return False
                if (
                    existing.service_detected == ServiceName.BLINKIT.value
                    and existing.bill_id is None
                    and (existing.error or "").startswith("No bill data extracted")
                    and (existing.raw_html or existing.raw_text)
                    and extract_blinkit_invoice_links(existing.raw_html, existing.raw_text)
                ):
                    return False
                if existing.raw_html is not None and get_parser(existing.service_detected) is not None:
                    return True
                return False
        else:
            reclassified = classify_email(
                existing.sender,
                existing.subject,
                active_only=True,
                has_pdf=existing.has_pdf_attachment,
            )
            if reclassified is not None:
                return False
        return True
    if existing.status == ProcessedEmailStatus.PENDING:
        if existing.has_pdf_attachment and _is_pdf_parser_available():
            return False
        return get_parser(existing.service_detected or "") is None
    if existing.status == ProcessedEmailStatus.FAILED:
        return not retry_failed
    return False


async def _process_single_message(
    *,
    msg_id: str,
    mode: Literal["initial", "incremental", "fallback_backfill"],
    retry_failed: bool,
    upgrade_incomplete: bool = False,
    download_pdfs: bool,
    prefetched_existing: ProcessedEmail | None,
    prefetched_bill: Bill | None = None,
    gmail_client: Resource,
    settings: Settings,
) -> _MessageProcessResult:
    """Fetch, classify, extract, and persist a single Gmail message."""
    existing = prefetched_existing or await ProcessedEmail.find_one(
        ProcessedEmail.gmail_message_id == msg_id
    )
    if existing is not None and existing.service_detected == ServiceName.DISTRICT.value:
        # Refresh District email state because companion bundle messages processed earlier in the same run
        # may have already linked this message to the unified Bill.
        refreshed = await ProcessedEmail.find_one(ProcessedEmail.gmail_message_id == msg_id)
        if refreshed is not None:
            existing = refreshed
            prefetched_bill = None
    if existing is not None:
        existing_bill = prefetched_bill
        if (
            existing_bill is None
            and upgrade_incomplete
            and existing.status == ProcessedEmailStatus.PROCESSED
            and existing.bill_id
        ):
            obj_id = parse_object_id(existing.bill_id)
            if obj_id is not None:
                existing_bill = await Bill.get(obj_id)

        if _should_skip_existing_email(
            existing,
            retry_failed=retry_failed,
            upgrade_incomplete=upgrade_incomplete,
            existing_bill=existing_bill,
        ):
            return _MessageProcessResult(
                outcome="skipped",
                already_synced_skipped=True,
            )

        reclassified_service = existing.service_detected
        if not reclassified_service and existing.status == ProcessedEmailStatus.SKIPPED:
            reclassified = classify_email(
                existing.sender,
                existing.subject,
                active_only=True,
                has_pdf=existing.has_pdf_attachment,
            )
            if reclassified is not None:
                reclassified_service = reclassified.service
                existing.service_detected = reclassified_service

        pdf_atts_meta = [att for att in existing.attachments if att.is_pdf]
        all_pdfs_cached = False
        if pdf_atts_meta and all(att.sha256 for att in pdf_atts_meta):
            all_pdfs_cached = True
            for att in pdf_atts_meta:
                if await StoredPDF.find_one(StoredPDF.sha256 == (att.sha256 or "").lower()) is None:
                    all_pdfs_cached = False
                    break
        has_undownloaded_pdf = (
            download_pdfs
            and existing.has_pdf_attachment
            and not all_pdfs_cached
        )
        if (
            existing.status
            in {
                ProcessedEmailStatus.PENDING,
                ProcessedEmailStatus.SKIPPED,
                ProcessedEmailStatus.FAILED,
            }
            and reclassified_service
            and (existing.raw_html or existing.raw_text)
            and get_parser(reclassified_service) is not None
            and not has_undownloaded_pdf
        ):
            cached_attachments: list[ExtractedAttachment] = []
            for att in pdf_atts_meta:
                if att.sha256:
                    stored = await StoredPDF.find_one(StoredPDF.sha256 == att.sha256.lower())
                    if stored is not None and stored.content:
                        cached_attachments.append(
                            ExtractedAttachment(
                                attachment_id=att.attachment_id,
                                filename=att.filename,
                                mime_type=att.mime_type,
                                size_bytes=len(stored.content),
                                is_pdf=True,
                                data=bytes(stored.content),
                                sha256=att.sha256,
                            )
                        )
            prev_status = existing.status
            parse_res = await _try_parse_email_to_bill(
                service_slug=reclassified_service,
                sender=existing.sender,
                subject=existing.subject,
                received_at=existing.received_at,
                html_content=existing.raw_html,
                text_content=existing.raw_text,
                gmail_message_id=msg_id,
                attachments=cached_attachments or None,
                settings=settings,
                gmail_client=gmail_client,
                download_pdfs=download_pdfs,
            )
            existing.status = parse_res.status
            existing.bill_id = parse_res.bill_id
            existing.error = parse_res.error
            if parse_res.invoice_link_url is not None:
                existing.invoice_link_url = parse_res.invoice_link_url[:2048]
            if parse_res.fetched_pdf_sha256 is not None:
                existing.fetched_pdf_sha256 = parse_res.fetched_pdf_sha256[:64]
            await existing.save()
            if parse_res.status == ProcessedEmailStatus.SKIPPED:
                return _MessageProcessResult(outcome="skipped")
            if parse_res.status == ProcessedEmailStatus.FAILED:
                return _MessageProcessResult(outcome="failed")
            return _MessageProcessResult(
                outcome="processed",
                bill_created=parse_res.bill_created,
                bill_upgraded=parse_res.bill_upgraded,
                was_previously_counted=(prev_status == ProcessedEmailStatus.PENDING),
            )

    was_previously_counted = (
        existing is not None
        and existing.status in {ProcessedEmailStatus.PROCESSED, ProcessedEmailStatus.PENDING}
    )

    if mode == "incremental":
        meta_msg = await get_email_content(
            msg_id,
            msg_format="metadata",
            metadata_headers=["From", "Subject", "Date"],
            service=gmail_client,
            settings=settings,
        )
        headers: ParsedEmailHeaders = parse_email_headers(meta_msg)
        active_match = classify_email(
            headers.sender,
            headers.subject,
            active_only=True,
        )
        if active_match is None:
            catalog_match = classify_email(
                headers.sender,
                headers.subject,
                active_only=False,
            )
            skip_reason = (
                f"Service '{catalog_match.service}' is queued for Wave 2 rollout."
                if catalog_match is not None
                else None
            )
            await _upsert_processed_email(
                existing,
                gmail_message_id=msg_id,
                thread_id=meta_msg.get("threadId"),
                history_id=str(meta_msg.get("historyId") or "") or None,
                sender=headers.sender,
                subject=headers.subject,
                received_at=headers.received_at,
                status=ProcessedEmailStatus.SKIPPED,
                service_detected=catalog_match.service if catalog_match else None,
                error=skip_reason,
            )
            return _MessageProcessResult(outcome="skipped")

    full_msg = await get_email_content(
        msg_id,
        msg_format="full",
        service=gmail_client,
        settings=settings,
    )
    headers = parse_email_headers(full_msg)
    active_match = classify_email(
        headers.sender,
        headers.subject,
        active_only=True,
    )

    if active_match is None:
        meta_attachments = await extract_attachments(
            full_msg,
            service=gmail_client,
            settings=settings,
            download_pdfs=False,
        )
        has_pdf_hint = any(att.is_pdf for att in meta_attachments)
        if has_pdf_hint:
            active_match = classify_email(
                headers.sender,
                headers.subject,
                active_only=True,
                has_pdf=True,
            )

    if active_match is None:
        catalog_match = classify_email(
            headers.sender,
            headers.subject,
            active_only=False,
        )
        skip_reason = (
            f"Service '{catalog_match.service}' is queued for Wave 2 rollout."
            if catalog_match is not None
            else None
        )
        await _upsert_processed_email(
            existing,
            gmail_message_id=msg_id,
            thread_id=full_msg.get("threadId"),
            history_id=str(full_msg.get("historyId") or "") or None,
            sender=headers.sender,
            subject=headers.subject,
            received_at=headers.received_at,
            status=ProcessedEmailStatus.SKIPPED,
            service_detected=catalog_match.service if catalog_match else None,
            error=skip_reason,
        )
        return _MessageProcessResult(outcome="skipped")

    raw_html = extract_html_body(full_msg)
    raw_text = extract_text_body(full_msg)
    extracted_attachments = await extract_attachments(
        full_msg,
        service=gmail_client,
        settings=settings,
        download_pdfs=download_pdfs,
    )
    attachment_metas = [_to_attachment_meta(att) for att in extracted_attachments]
    has_pdf = any(att.is_pdf for att in attachment_metas)

    parse_res = await _try_parse_email_to_bill(
        service_slug=active_match.service,
        sender=headers.sender,
        subject=headers.subject,
        received_at=headers.received_at,
        html_content=raw_html,
        text_content=raw_text,
        gmail_message_id=msg_id,
        attachments=extracted_attachments,
        settings=settings,
        gmail_client=gmail_client,
        download_pdfs=download_pdfs,
    )

    await _upsert_processed_email(
        existing,
        gmail_message_id=msg_id,
        thread_id=full_msg.get("threadId"),
        history_id=str(full_msg.get("historyId") or "") or None,
        sender=headers.sender,
        subject=headers.subject,
        received_at=headers.received_at,
        status=parse_res.status,
        service_detected=active_match.service,
        bill_id=parse_res.bill_id,
        has_pdf_attachment=has_pdf,
        attachments=attachment_metas,
        invoice_link_url=parse_res.invoice_link_url,
        fetched_pdf_sha256=parse_res.fetched_pdf_sha256,
        error=parse_res.error,
        raw_snippet=full_msg.get("snippet"),
        raw_html=raw_html,
        raw_text=raw_text,
    )

    if parse_res.status == ProcessedEmailStatus.SKIPPED:
        return _MessageProcessResult(outcome="skipped")
    if parse_res.status == ProcessedEmailStatus.FAILED:
        return _MessageProcessResult(outcome="failed")

    return _MessageProcessResult(
        outcome="processed",
        is_pending_parse=(parse_res.status == ProcessedEmailStatus.PENDING),
        bill_created=parse_res.bill_created,
        bill_upgraded=parse_res.bill_upgraded,
        was_previously_counted=was_previously_counted,
    )


async def _execute_sync_run(
    *,
    sync_state: SyncState,
    gmail_client: Resource,
    settings: Settings,
    max_results: int,
    days_back: int,
    custom_query: str | None,
    force_full_backfill: bool,
    retry_failed: bool,
    upgrade_incomplete: bool = False,
) -> SyncTriggerResponse:
    """Execute backfill or incremental Gmail sync using an acquired SyncState lock."""
    started_at = utc_now()
    pending_parse = 0
    bills_created = 0
    bills_upgraded = 0
    already_synced_skipped = 0

    try:
        has_custom_query = bool(custom_query and custom_query.strip())
        is_initial = force_full_backfill or not sync_state.last_history_id or has_custom_query

        if is_initial:
            mode: Literal["initial", "incremental", "fallback_backfill"] = "initial"
            effective_query = build_gmail_sender_query(
                active_only=True,
                days_back=days_back if not has_custom_query else None,
                custom_query=custom_query,
            )
            initial_result = await fetch_emails_initial(
                max_results=max_results,
                query=effective_query,
                service=gmail_client,
                settings=settings,
            )
            candidate_ids = initial_result.message_ids
            target_history_id = initial_result.latest_history_id
        else:
            mode = "incremental"
            try:
                history_result = await fetch_emails_since(
                    sync_state.last_history_id or "",
                    max_results=max_results,
                    service=gmail_client,
                    settings=settings,
                )
                candidate_ids = history_result.message_ids
                target_history_id = history_result.latest_history_id
            except GmailHistoryExpiredError as exc:
                logger.warning(
                    "Stored Gmail historyId '%s' expired (%s); falling back to %d-day backfill.",
                    sync_state.last_history_id,
                    exc,
                    days_back,
                )
                mode = "fallback_backfill"
                effective_query = build_gmail_sender_query(
                    active_only=True,
                    days_back=days_back,
                )
                fallback_result = await fetch_emails_initial(
                    max_results=max_results,
                    query=effective_query,
                    service=gmail_client,
                    settings=settings,
                )
                candidate_ids = fallback_result.message_ids
                target_history_id = fallback_result.latest_history_id

        existing_by_id: dict[str, ProcessedEmail] = {}
        if candidate_ids:
            existing_docs = await ProcessedEmail.find(
                {"gmail_message_id": {"$in": candidate_ids}}
            ).to_list()
            existing_by_id = {doc.gmail_message_id: doc for doc in existing_docs}

        existing_bills_by_id: dict[str, Bill] = {}
        if not has_custom_query:
            seen_candidate_ids = set(candidate_ids)
            pending_backlog = await ProcessedEmail.find(
                {"status": ProcessedEmailStatus.PENDING.value}
            ).to_list()
            for doc in pending_backlog:
                can_parse_body = bool(
                    doc.service_detected
                    and (doc.raw_html or doc.raw_text)
                    and get_parser(doc.service_detected) is not None
                )
                can_parse_pdf = bool(
                    doc.service_detected
                    and doc.has_pdf_attachment
                    and _is_pdf_parser_available()
                )
                if (
                    doc.gmail_message_id not in seen_candidate_ids
                    and (can_parse_body or can_parse_pdf)
                ):
                    candidate_ids.append(doc.gmail_message_id)
                    seen_candidate_ids.add(doc.gmail_message_id)
                    existing_by_id[doc.gmail_message_id] = doc

            if settings.blinkit_fetch_invoice_links and _is_pdf_parser_available():
                blinkit_link_backlog = await ProcessedEmail.find(
                    {
                        "service_detected": ServiceName.BLINKIT.value,
                        "status": ProcessedEmailStatus.SKIPPED.value,
                        "bill_id": None,
                    }
                ).to_list()
                for doc in blinkit_link_backlog:
                    if doc.gmail_message_id in seen_candidate_ids:
                        continue
                    if (
                        (doc.error or "").startswith("No bill data extracted")
                        and (doc.raw_html or doc.raw_text)
                        and extract_blinkit_invoice_links(doc.raw_html, doc.raw_text)
                    ):
                        candidate_ids.append(doc.gmail_message_id)
                        seen_candidate_ids.add(doc.gmail_message_id)
                        existing_by_id[doc.gmail_message_id] = doc

            unclassified_skipped = await ProcessedEmail.find(
                {
                    "status": ProcessedEmailStatus.SKIPPED.value,
                    "service_detected": None,
                }
            ).to_list()
            for doc in unclassified_skipped:
                if doc.gmail_message_id in seen_candidate_ids:
                    continue
                if (
                    classify_email(
                        doc.sender,
                        doc.subject,
                        active_only=True,
                        has_pdf=doc.has_pdf_attachment,
                    )
                    is not None
                ):
                    candidate_ids.append(doc.gmail_message_id)
                    seen_candidate_ids.add(doc.gmail_message_id)
                    existing_by_id[doc.gmail_message_id] = doc

            if upgrade_incomplete:
                candidate_bills = await Bill.find(
                    {
                        "is_reviewed": False,
                        "source_email_id": {"$ne": None},
                    }
                ).to_list()
                bill_by_id: dict[str, Bill] = {str(b.id): b for b in candidate_bills}
                if bill_by_id:
                    upgrade_emails = await ProcessedEmail.find(
                        {
                            "status": ProcessedEmailStatus.PROCESSED.value,
                            "bill_id": {"$in": list(bill_by_id.keys())},
                        }
                    ).to_list()
                    for doc in upgrade_emails:
                        linked = bill_by_id.get(doc.bill_id or "")
                        if linked is None or not _is_bill_upgrade_candidate(linked, doc):
                            continue
                        existing_bills_by_id[str(linked.id)] = linked
                        if doc.gmail_message_id not in seen_candidate_ids:
                            candidate_ids.append(doc.gmail_message_id)
                            seen_candidate_ids.add(doc.gmail_message_id)
                            existing_by_id[doc.gmail_message_id] = doc

                district_skipped = await ProcessedEmail.find(
                    {
                        "service_detected": ServiceName.DISTRICT.value,
                        "status": ProcessedEmailStatus.SKIPPED.value,
                    }
                ).to_list()
                for doc in district_skipped:
                    if doc.gmail_message_id in seen_candidate_ids:
                        continue
                    if doc.has_pdf_attachment or doc.bill_id is None:
                        candidate_ids.append(doc.gmail_message_id)
                        seen_candidate_ids.add(doc.gmail_message_id)
                        existing_by_id[doc.gmail_message_id] = doc

        sync_state.current_run_total = len(candidate_ids)
        await sync_state.save()

        download_pdfs = _is_pdf_parser_available()
        unsaved_skips = 0

        for idx, msg_id in enumerate(candidate_ids):
            prefetched_existing = existing_by_id.get(msg_id)
            prefetched_bill = (
                existing_bills_by_id.get(prefetched_existing.bill_id)
                if prefetched_existing is not None and prefetched_existing.bill_id
                else None
            )
            did_work = True
            try:
                result = await _process_single_message(
                    msg_id=msg_id,
                    mode=mode,
                    retry_failed=retry_failed,
                    upgrade_incomplete=upgrade_incomplete,
                    download_pdfs=download_pdfs,
                    prefetched_existing=prefetched_existing,
                    prefetched_bill=prefetched_bill,
                    gmail_client=gmail_client,
                    settings=settings,
                )
                if result.outcome == "skipped":
                    sync_state.current_run_skipped += 1
                    if result.already_synced_skipped:
                        already_synced_skipped += 1
                        did_work = False
                elif result.outcome == "failed":
                    sync_state.current_run_failed += 1
                else:
                    sync_state.current_run_processed += 1
                    if not result.was_previously_counted:
                        sync_state.total_emails_processed += 1
                    if result.is_pending_parse:
                        pending_parse += 1
                    if result.bill_created:
                        bills_created += 1
                    if result.bill_upgraded:
                        bills_upgraded += 1

            except GmailMessageNotFoundError as exc:
                logger.info("Skipping vanished Gmail message %s: %s", msg_id, exc)
                await _upsert_processed_email(
                    prefetched_existing,
                    gmail_message_id=msg_id,
                    thread_id=None,
                    history_id=None,
                    sender="unknown",
                    subject="",
                    received_at=utc_now(),
                    status=ProcessedEmailStatus.SKIPPED,
                    error=str(exc),
                )
                sync_state.current_run_skipped += 1

            except (GmailNotConnectedError, asyncio.CancelledError):
                raise

            except Exception as exc:
                logger.exception("Failed syncing Gmail message '%s': %s", msg_id, exc)
                await _upsert_processed_email(
                    prefetched_existing,
                    gmail_message_id=msg_id,
                    thread_id=prefetched_existing.thread_id if prefetched_existing else None,
                    history_id=prefetched_existing.history_id if prefetched_existing else None,
                    sender=prefetched_existing.sender if prefetched_existing else "unknown",
                    subject=prefetched_existing.subject if prefetched_existing else "",
                    received_at=(
                        prefetched_existing.received_at if prefetched_existing else utc_now()
                    ),
                    status=ProcessedEmailStatus.FAILED,
                    service_detected=(
                        prefetched_existing.service_detected if prefetched_existing else None
                    ),
                    error=str(exc),
                )
                sync_state.current_run_failed += 1

            if did_work:
                unsaved_skips = 0
                await sync_state.save()
                if settings.sync_gmail_batch_delay_seconds > 0:
                    await asyncio.sleep(settings.sync_gmail_batch_delay_seconds)
            else:
                unsaved_skips += 1
                if unsaved_skips >= 10 or idx == len(candidate_ids) - 1:
                    unsaved_skips = 0
                    await sync_state.save()

        completed_at = utc_now()
        sync_state.last_synced_at = completed_at
        if (not has_custom_query or not sync_state.last_history_id) and target_history_id:
            sync_state.last_history_id = target_history_id
        sync_state.status = SyncStatus.IDLE
        sync_state.last_error = None
        await sync_state.save()

        summary = SyncRunSummary(
            mode=mode,
            total=sync_state.current_run_total,
            processed=sync_state.current_run_processed,
            failed=sync_state.current_run_failed,
            skipped=sync_state.current_run_skipped,
            pending_parse=pending_parse,
            bills_created=bills_created,
            bills_upgraded=bills_upgraded,
            already_synced_skipped=already_synced_skipped,
            last_history_id=sync_state.last_history_id,
            started_at=started_at,
            completed_at=completed_at,
        )
        msg_parts = [f"{summary.processed} processed"]
        if pending_parse > 0:
            msg_parts.append(f"{pending_parse} awaiting parser")
        if bills_created > 0:
            msg_parts.append(f"{bills_created} bills created")
        if bills_upgraded > 0:
            msg_parts.append(f"{bills_upgraded} bills upgraded")
        if summary.skipped > 0:
            msg_parts.append(f"{summary.skipped} skipped")
        if summary.failed > 0:
            msg_parts.append(f"{summary.failed} failed")

        return SyncTriggerResponse(
            started=True,
            message=f"Gmail {mode} sync completed: {', '.join(msg_parts)}.",
            summary=summary,
            sync_state=SyncStateResponse.from_sync_state(sync_state),
        )

    except asyncio.CancelledError:
        sync_state.status = SyncStatus.IDLE
        sync_state.last_error = "Sync was interrupted before completion."
        await sync_state.save()
        raise

    except GmailNotConnectedError as exc:
        cred_doc = await OAuthCredential.find_one(
            OAuthCredential.provider == GOOGLE_GMAIL_PROVIDER
        )
        if cred_doc is not None and not cred_doc.needs_reauth:
            cred_doc.needs_reauth = True
            await cred_doc.save()
        sync_state.status = SyncStatus.ERROR
        sync_state.last_error = str(exc)[:1950]
        await sync_state.save()
        raise

    except Exception as exc:
        sync_state.status = SyncStatus.ERROR
        sync_state.last_error = str(exc)[:1950]
        await sync_state.save()
        raise


async def run_sync(
    settings: Settings | None = None,
    *,
    max_results: int | None = None,
    days_back: int | None = None,
    query: str | None = None,
    force_full_backfill: bool = False,
    retry_failed: bool = True,
    upgrade_incomplete: bool = False,
    background: bool = False,
    gmail_service: Resource | None = None,
) -> SyncTriggerResponse:
    """Orchestrate a Gmail backfill or incremental sync run (blocking or background)."""
    cfg = settings or get_settings()
    auth_status = await get_auth_status(cfg)
    if not auth_status.connected or not auth_status.email:
        raise SyncNotConfiguredError(
            "Gmail account is not connected or requires reconnection before syncing."
        )

    gmail_client = gmail_service or await build_gmail_service(cfg)
    sync_state = await _acquire_sync_slot(
        account_email=auth_status.email,
        settings=cfg,
    )

    effective_max_results = max_results or cfg.sync_default_max_results
    effective_days_back = days_back or cfg.sync_default_backfill_days

    if background:
        started_at = utc_now()

        async def _bg_runner() -> None:
            try:
                await _execute_sync_run(
                    sync_state=sync_state,
                    gmail_client=gmail_client,
                    settings=cfg,
                    max_results=effective_max_results,
                    days_back=effective_days_back,
                    custom_query=query,
                    force_full_backfill=force_full_backfill,
                    retry_failed=retry_failed,
                    upgrade_incomplete=upgrade_incomplete,
                )
            except asyncio.CancelledError:
                sync_state.status = SyncStatus.IDLE
                sync_state.last_error = "Sync cancelled during server shutdown."
                await sync_state.save()
                raise
            except Exception as exc:
                logger.warning("Background Gmail sync failed: %s", exc)
            finally:
                _active_sync_tasks.pop(GMAIL_SYNC_SOURCE, None)

        task = asyncio.create_task(_bg_runner(), name="gmail-sync-run")
        _active_sync_tasks[GMAIL_SYNC_SOURCE] = task

        return SyncTriggerResponse(
            started=True,
            message="Gmail sync started in background.",
            summary=SyncRunSummary(
                mode="background",
                last_history_id=sync_state.last_history_id,
                started_at=started_at,
                completed_at=None,
            ),
            sync_state=SyncStateResponse.from_sync_state(sync_state),
        )

    return await _execute_sync_run(
        sync_state=sync_state,
        gmail_client=gmail_client,
        settings=cfg,
        max_results=effective_max_results,
        days_back=effective_days_back,
        custom_query=query,
        force_full_backfill=force_full_backfill,
        retry_failed=retry_failed,
        upgrade_incomplete=upgrade_incomplete,
    )


async def shutdown_sync_tasks() -> None:
    """Cancel and await any active background Gmail sync tasks during app shutdown."""
    tasks = list(_active_sync_tasks.values())
    for task in tasks:
        if not task.done():
            task.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)
    _active_sync_tasks.clear()


async def get_sync_status(settings: Settings | None = None) -> SyncStatusOverviewResponse:
    """Return current Gmail sync watermark, active catalog senders, and email counts."""
    cfg = settings or get_settings()
    auth_status = await get_auth_status(cfg)
    sync_state = await SyncState.find_one(SyncState.source == GMAIL_SYNC_SOURCE)

    emails_col = ProcessedEmail.get_pymongo_collection()
    total = int(await emails_col.count_documents({}))
    processed = int(
        await emails_col.count_documents({"status": ProcessedEmailStatus.PROCESSED.value})
    )
    pending = int(
        await emails_col.count_documents({"status": ProcessedEmailStatus.PENDING.value})
    )
    failed = int(
        await emails_col.count_documents({"status": ProcessedEmailStatus.FAILED.value})
    )
    skipped = int(
        await emails_col.count_documents({"status": ProcessedEmailStatus.SKIPPED.value})
    )
    with_pdf = int(await emails_col.count_documents({"has_pdf_attachment": True}))

    active_services = [svc.id.value for svc in get_active_catalog_services()]
    known_senders_count = len(get_known_senders(active_only=True))

    return SyncStatusOverviewResponse(
        gmail_connected=auth_status.connected,
        needs_reauth=auth_status.needs_reauth,
        account_email=auth_status.email,
        is_syncing=bool(sync_state and sync_state.status == SyncStatus.SYNCING),
        active_services=active_services,
        known_senders_count=known_senders_count,
        sync_state=SyncStateResponse.from_sync_state(sync_state) if sync_state else None,
        email_counts=ProcessedEmailCounts(
            total=total,
            processed=processed,
            pending=pending,
            failed=failed,
            skipped=skipped,
            with_pdf=with_pdf,
        ),
    )


async def list_processed_emails(
    *,
    status_filter: ProcessedEmailStatus | None = None,
    service_detected: str | None = None,
    has_pdf_attachment: bool | None = None,
    page: int = 1,
    limit: int = 20,
) -> tuple[list[ProcessedEmail], int]:
    """Query paginated ProcessedEmail records with optional status/service/PDF filters."""
    if page < 1:
        raise ValueError("page must be >= 1")
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    query: dict[str, Any] = {}
    if status_filter is not None:
        query["status"] = status_filter.value
    if service_detected is not None and service_detected.strip():
        query["service_detected"] = service_detected.strip().lower()
    if has_pdf_attachment is not None:
        query["has_pdf_attachment"] = has_pdf_attachment

    cursor = ProcessedEmail.find(query)
    total = await cursor.count()
    items = (
        await cursor.sort(("received_at", SortDirection.DESCENDING))
        .skip((page - 1) * limit)
        .limit(limit)
        .to_list()
    )
    return items, total


async def get_processed_email_by_id(
    email_id: str | PydanticObjectId,
) -> ProcessedEmail | None:
    """Fetch a single ProcessedEmail document by ObjectId or Gmail message ID."""
    oid = parse_object_id(email_id)
    if oid is not None:
        return await ProcessedEmail.get(oid)
    if isinstance(email_id, str) and email_id.strip():
        return await ProcessedEmail.find_one(
            ProcessedEmail.gmail_message_id == email_id.strip()
        )
    return None


async def reparse_stored_emails(
    *,
    service: str | None = None,
    include_failed: bool = False,
    include_skipped: bool = False,
    upgrade_incomplete: bool = False,
    limit: int = 200,
    settings: Settings | None = None,
) -> SyncReparseResponse:
    """Re-run registered HTML parsers & Blinkit link fetchers over stored ProcessedEmail payloads."""
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be between 1 and 1000")

    cfg = settings or get_settings()
    active_task = _active_sync_tasks.get(GMAIL_SYNC_SOURCE)
    if active_task is not None and not active_task.done():
        raise SyncAlreadyRunningError("Cannot reparse while a Gmail sync run is in progress.")

    statuses = [ProcessedEmailStatus.PENDING.value]
    if include_failed:
        statuses.append(ProcessedEmailStatus.FAILED.value)
    if include_skipped:
        statuses.append(ProcessedEmailStatus.SKIPPED.value)
    if upgrade_incomplete:
        statuses.append(ProcessedEmailStatus.PROCESSED.value)

    query: dict[str, Any] = {"status": {"$in": statuses}}
    if service is not None and service.strip():
        query["service_detected"] = service.strip().lower()

    candidates = (
        await ProcessedEmail.find(query)
        .sort(("received_at", SortDirection.DESCENDING))
        .limit(limit)
        .to_list()
    )

    evaluated = 0
    processed = 0
    bills_created = 0
    bills_upgraded = 0
    skipped = 0
    failed = 0

    for doc in candidates:
        service_slug = doc.service_detected
        if not service_slug:
            reclassified = classify_email(
                doc.sender,
                doc.subject,
                active_only=True,
                has_pdf=doc.has_pdf_attachment,
            )
            if reclassified is not None:
                service_slug = reclassified.service
                doc.service_detected = service_slug
        if not service_slug or get_parser(service_slug) is None:
            continue
        if doc.status == ProcessedEmailStatus.PROCESSED:
            linked_bill = None
            if doc.bill_id:
                bill_oid = parse_object_id(doc.bill_id)
                if bill_oid is not None:
                    linked_bill = await Bill.get(bill_oid)
            if not _is_bill_upgrade_candidate(linked_bill, doc):
                continue
        if not doc.raw_html and not doc.raw_text:
            continue

        evaluated += 1
        try:
            parse_res = await _try_parse_email_to_bill(
                service_slug=service_slug,
                sender=doc.sender,
                subject=doc.subject,
                received_at=doc.received_at,
                html_content=doc.raw_html,
                text_content=doc.raw_text,
                gmail_message_id=doc.gmail_message_id,
                settings=cfg,
            )
            doc.status = parse_res.status
            doc.bill_id = parse_res.bill_id
            doc.error = parse_res.error
            if parse_res.invoice_link_url is not None:
                doc.invoice_link_url = parse_res.invoice_link_url[:2048]
            if parse_res.fetched_pdf_sha256 is not None:
                doc.fetched_pdf_sha256 = parse_res.fetched_pdf_sha256[:64]
            await doc.save()

            if parse_res.status == ProcessedEmailStatus.PROCESSED:
                processed += 1
                if parse_res.bill_created:
                    bills_created += 1
                if parse_res.bill_upgraded:
                    bills_upgraded += 1
            elif parse_res.status == ProcessedEmailStatus.SKIPPED:
                skipped += 1
            elif parse_res.status == ProcessedEmailStatus.FAILED:
                failed += 1
        except Exception as exc:
            logger.exception("Failed reparsing stored email '%s': %s", doc.gmail_message_id, exc)
            doc.status = ProcessedEmailStatus.FAILED
            doc.error = str(exc)[:1950]
            await doc.save()
            failed += 1

    return SyncReparseResponse(
        evaluated=evaluated,
        processed=processed,
        bills_created=bills_created,
        bills_upgraded=bills_upgraded,
        skipped=skipped,
        failed=failed,
        message=(
            f"Reparsed {evaluated} stored email(s): {processed} processed, "
            f"{bills_created} bills created, {bills_upgraded} upgraded, "
            f"{skipped} skipped, {failed} failed."
        ),
    )
