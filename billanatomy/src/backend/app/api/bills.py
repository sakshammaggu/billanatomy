"""Bills CRUD, aggregation statistics, and PDF upload endpoints."""

from __future__ import annotations

import re
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from pydantic import ValidationError
from pymongo.errors import DuplicateKeyError

from app.api.dependencies import get_db_manager, require_db_ready
from app.config import Settings, get_settings
from app.database import DatabaseManager
from app.models.bill import BillFields
from app.models.catalog import get_service_definition
from app.models.common import parse_filter_datetime
from app.models.enums import DetailLevel, SourceType
from app.models.processed_email import ProcessedEmail
from app.models.stored_pdf import StoredPDF
from app.parsers.pdf_parser import (
    InvalidPDFError,
    PDFEncryptedError,
    PDFNoBillDataError,
    PDFNoTextError,
    parse_pdf_bytes,
    sanitize_pdf_filename,
)
from app.schemas.aggregation import (
    AggregationResponse,
    FeeStatsResponse,
    MerchantStatsResponse,
    RatingsStatsResponse,
    TimelineStatsResponse,
    VerticalStatsResponse,
)
from app.schemas.bill import (
    BillCreate,
    BillDeleteResponse,
    BillFilters,
    BillListResponse,
    BillResponse,
    BillSummary,
    BillUpdate,
    PDFUploadResponse,
)
from app.services.bill_service import (
    BillSortField,
    create_bill,
    delete_bill,
    get_bill_by_id,
    list_bills,
    persist_parsed_bill,
    resolve_canonical_merchant,
    update_bill,
)
from app.services.bill_stats import (
    MerchantSortField,
    TimelineGranularity,
    get_fee_stats,
    get_merchant_stats,
    get_overview_stats,
    get_ratings_stats,
    get_timeline_stats,
    get_vertical_stats,
)
from app.services.gmail import fetch_gmail_attachment_bytes
from app.services.pdf_storage import (
    PDFStorageCandidate,
    build_legacy_source_pdfs,
    extract_sha256_from_raw_ref,
    persist_bill_source_pdfs,
    store_pdf_blob,
)

router = APIRouter(prefix="/bills", tags=["bills"])

_ALLOWED_PDF_MIME_TYPES = frozenset(
    {
        "application/pdf",
        "application/x-pdf",
        "application/octet-stream",
        "",
    }
)


def _split_csv_query(raw_values: list[str] | None) -> list[str] | None:
    """Split repeated or comma-separated query strings into non-empty tokens."""
    if not raw_values:
        return None
    tokens: list[str] = []
    for raw in raw_values:
        for part in raw.split(","):
            cleaned = part.strip()
            if cleaned:
                tokens.append(cleaned)
    return tokens or None


def _build_common_filters_dep(
    service: list[str] | None = Query(
        default=None,
        description="Filter by service slug(s); accepts repeated params or comma-separated values.",
    ),
    date_from: str | None = Query(
        default=None,
        description="Inclusive start date/datetime (YYYY-MM-DD or ISO-8601).",
    ),
    date_to: str | None = Query(
        default=None,
        description="Inclusive end date/datetime (YYYY-MM-DD covers through 23:59:59Z, or ISO-8601).",
    ),
    merchant: str | None = Query(
        default=None,
        description="Case-insensitive merchant name substring filter.",
    ),
    min_amount: float | None = Query(default=None, ge=0.0),
    max_amount: float | None = Query(default=None, ge=0.0),
    detail_level: list[str] | None = Query(
        default=None,
        description="Filter by detail level(s); accepts repeated params or comma-separated values.",
    ),
    is_reviewed: bool | None = Query(default=None),
    tag: list[str] | None = Query(
        default=None,
        description="Filter by user tag(s); accepts repeated params or comma-separated values.",
    ),
    min_rating: int | None = Query(default=None, ge=1, le=5),
    source_type: SourceType | None = Query(default=None),
    vehicle_type: str | None = Query(
        default=None,
        description="Filter rides by exact vehicle/product name (e.g. Uber Premier, Auto Saver).",
    ),
    pickup: str | None = Query(
        default=None,
        description="Filter rides by exact pickup location.",
    ),
    drop: str | None = Query(
        default=None,
        description="Filter rides by exact drop location.",
    ),
    has_surge: bool | None = Query(
        default=None,
        description="Filter bills with non-zero surge fees (`true`) or zero surge fees (`false`).",
    ),
    has_small_cart: bool | None = Query(
        default=None,
        description="Filter orders with non-zero small-cart fees (`true`) or zero small-cart fees (`false`).",
    ),
    fee_type: str | None = Query(
        default=None,
        description=(
            "Filter bills with non-zero hidden fee (`any`, `delivery_fee`, `platform_fee`, "
            "`handling_fee`, `small_cart_fee`, `packaging_fee`, `surge_fee`, `convenience_fee`, "
            "`shipping_fee`, or `other_charges`)."
        ),
    ),
    event_type: str | None = Query(
        default=None,
        description="Filter events by exact category type (e.g. movies, concerts, dining).",
    ),
    venue: str | None = Query(
        default=None,
        description="Filter events by exact venue or cinema name.",
    ),
    search: str | None = Query(
        default=None,
        description="Case-insensitive search across merchant, order_ref, notes, items, ride, and event metadata.",
    ),
) -> BillFilters:
    """Parse and validate bill filters excluding vertical path collisions."""
    try:
        parsed_from = (
            parse_filter_datetime(date_from, end_of_day_if_date_only=False)
            if date_from is not None and date_from.strip()
            else None
        )
        parsed_to = (
            parse_filter_datetime(date_to, end_of_day_if_date_only=True)
            if date_to is not None and date_to.strip()
            else None
        )
        services = _split_csv_query(service)
        raw_detail_levels = _split_csv_query(detail_level)
        parsed_detail_levels = (
            [DetailLevel(item.lower()) for item in raw_detail_levels]
            if raw_detail_levels
            else None
        )
        tags = _split_csv_query(tag)

        return BillFilters(
            service=services[0] if services and len(services) == 1 else None,
            services=services if services and len(services) > 1 else None,
            date_from=parsed_from,
            date_to=parsed_to,
            merchant=merchant,
            min_amount=min_amount,
            max_amount=max_amount,
            detail_level=(
                parsed_detail_levels[0]
                if parsed_detail_levels and len(parsed_detail_levels) == 1
                else None
            ),
            detail_levels=(
                parsed_detail_levels
                if parsed_detail_levels and len(parsed_detail_levels) > 1
                else None
            ),
            is_reviewed=is_reviewed,
            tag=tags[0] if tags and len(tags) == 1 else None,
            tags=tags if tags and len(tags) > 1 else None,
            min_rating=min_rating,
            source_type=source_type,
            vehicle_type=vehicle_type,
            pickup=pickup,
            drop=drop,
            has_surge=has_surge,
            has_small_cart=has_small_cart,
            fee_type=fee_type,
            event_type=event_type,
            venue=venue,
            search=search,
        )
    except (ValidationError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


def _build_bill_filters_dep(
    common: BillFilters = Depends(_build_common_filters_dep),
    vertical: list[str] | None = Query(
        default=None,
        description="Filter by vertical slug(s); accepts repeated params or comma-separated values.",
    ),
) -> BillFilters:
    """Extend common bill filters with optional vertical query parameter(s)."""
    verticals = _split_csv_query(vertical)
    if not verticals:
        return common
    try:
        return BillFilters(
            **{
                **common.model_dump(),
                "vertical": verticals[0] if len(verticals) == 1 else None,
                "verticals": verticals if len(verticals) > 1 else None,
            }
        )
    except (ValidationError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


def _validate_service_override(service: str | None) -> tuple[str | None, bool]:
    """Validate optional `service` override parameter (`None`/`auto` triggers detection)."""
    if service is None:
        return None, False
    cleaned = service.strip().lower()
    if not cleaned or cleaned == "auto":
        return None, False

    definition = get_service_definition(cleaned)
    if definition is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Unsupported service '{service}'. Expected one of: "
                "zomato, uber, blinkit, district, other (or omit for auto-detection)."
            ),
        )
    if not definition.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Service '{definition.label}' is queued for Wave {definition.rollout_wave} rollout. "
                "Omit 'service' for automatic detection or generic fallback."
            ),
        )
    return definition.id.value, True


@router.post(
    "/upload-pdf",
    response_model=PDFUploadResponse,
    summary="Upload and parse a PDF invoice or receipt",
)
async def upload_pdf_bill(
    file: UploadFile = File(..., description="PDF invoice or receipt file (.pdf)"),
    service: str | None = Query(
        default=None,
        description="Optional service override (`zomato`, `uber`, `blinkit`, `district`, `other`, or `auto`).",
    ),
    save: bool = Query(
        default=True,
        description="Persist parsed bill to MongoDB (`false` parses for preview without saving).",
    ),
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> PDFUploadResponse:
    """Extract text/tables from an uploaded PDF bill, parse fields, and persist or preview for review."""
    service_hint, force_service = _validate_service_override(service)
    if save:
        await require_db_ready(settings, manager)

    raw_filename = (file.filename or "").strip()
    content_type = (file.content_type or "").split(";", 1)[0].strip().lower()
    if (
        raw_filename
        and not raw_filename.lower().endswith(".pdf")
        and content_type not in {"application/pdf", "application/x-pdf"}
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files (.pdf) are supported.",
        )
    if content_type and content_type not in _ALLOWED_PDF_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported media type '{content_type}'. Upload a PDF document.",
        )

    max_bytes = settings.pdf_max_upload_bytes
    try:
        pdf_bytes = await file.read(max_bytes + 1)
    finally:
        await file.close()

    if len(pdf_bytes) > max_bytes:
        max_mb = max_bytes / (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"PDF exceeds maximum allowed size of {max_mb:.1f} MB.",
        )

    safe_filename = sanitize_pdf_filename(raw_filename)
    try:
        parsed_result = await parse_pdf_bytes(
            pdf_bytes,
            filename=safe_filename,
            service_hint=service_hint,
            force_service=force_service,
            raise_on_empty_bill=True,
        )
    except InvalidPDFError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except (PDFEncryptedError, PDFNoTextError, PDFNoBillDataError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    parsed_bill = parsed_result.bill
    assert parsed_bill is not None  # guaranteed when raise_on_empty_bill=True

    if not save:
        if parsed_bill.canonical_merchant is None and await manager.ping(settings):
            parsed_bill.canonical_merchant = await resolve_canonical_merchant(
                parsed_bill.source_service,
                parsed_bill.merchant_name,
            )
        preview = BillFields.model_validate(parsed_bill.model_dump())
        return PDFUploadResponse(
            saved=False,
            deduplicated=False,
            upgraded=False,
            detected_service=parsed_result.detected_service,
            vertical=parsed_result.detected_vertical,
            filename=safe_filename,
            sha256=parsed_result.sha256,
            page_count=parsed_result.page_count,
            extraction_method=parsed_result.extraction_method,
            warnings=parsed_result.warnings,
            message=f"Parsed {parsed_result.detected_service} PDF invoice for preview (not saved).",
            bill=None,
            preview=preview,
        )

    await persist_bill_source_pdfs(
        parsed_bill,
        [
            PDFStorageCandidate(
                original_filename=safe_filename,
                pdf_bytes=pdf_bytes,
                sha256=parsed_result.sha256,
                size_bytes=len(pdf_bytes),
                source_kind="upload",
                is_primary=True,
            )
        ],
    )
    saved_bill, created, upgraded = await persist_parsed_bill(parsed_bill)
    bill_dto = BillResponse.from_bill(saved_bill)

    if upgraded:
        msg = f"Upgraded existing {saved_bill.source_service} bill from PDF '{safe_filename}'."
    elif not created:
        msg = f"Duplicate PDF detected; returning existing {saved_bill.source_service} bill."
    else:
        msg = f"Parsed and saved {saved_bill.source_service} PDF bill '{safe_filename}'."

    return PDFUploadResponse(
        saved=created,
        deduplicated=(not created and not upgraded),
        upgraded=upgraded,
        detected_service=parsed_result.detected_service,
        vertical=parsed_result.detected_vertical,
        filename=safe_filename,
        sha256=parsed_result.sha256,
        page_count=parsed_result.page_count,
        extraction_method=parsed_result.extraction_method,
        warnings=parsed_result.warnings,
        message=msg,
        bill=bill_dto,
        preview=None,
    )


@router.get(
    "/stats/overview",
    response_model=AggregationResponse,
    summary="Get cross-vertical spending and hidden-fee overview KPIs",
)
async def bills_overview_stats(
    filters: BillFilters = Depends(_build_bill_filters_dep),
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> AggregationResponse:
    """Aggregate total spend, hidden fees, discounts, detail coverage, and vertical/service shares."""
    await require_db_ready(settings, manager)
    return await get_overview_stats(filters)


@router.get(
    "/stats/fees",
    response_model=FeeStatsResponse,
    summary="Get hidden-cost breakdown, discount reality check, and biggest fee offenders",
)
async def bills_fee_stats(
    offender_threshold_pct: float = Query(
        default=25.0,
        ge=0.0,
        le=100.0,
        description="Minimum fee-to-bill percentage for flagging biggest fee offenders.",
    ),
    offenders_limit: int = Query(default=10, ge=1, le=50),
    tz_offset_minutes: int = Query(default=0, ge=-720, le=840),
    filters: BillFilters = Depends(_build_bill_filters_dep),
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> FeeStatsResponse:
    """Compute fee breakdown by fee type & app, discount reality check, offenders, and monthly trend."""
    await require_db_ready(settings, manager)
    return await get_fee_stats(
        filters,
        offender_threshold_pct=offender_threshold_pct,
        offenders_limit=offenders_limit,
        tz_offset_minutes=tz_offset_minutes,
    )


@router.get(
    "/stats/merchants",
    response_model=MerchantStatsResponse,
    summary="Get top merchants ranked by spend, orders, avg order value, or rating",
)
async def bills_merchant_stats(
    limit: int = Query(default=20, ge=1, le=100),
    sort_by: MerchantSortField = Query(default="total_spend"),
    filters: BillFilters = Depends(_build_bill_filters_dep),
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> MerchantStatsResponse:
    """Aggregate order counts, spend, hidden fees, and average ratings per canonical merchant."""
    await require_db_ready(settings, manager)
    return await get_merchant_stats(filters, limit=limit, sort_by=sort_by)


@router.get(
    "/stats/timeline",
    response_model=TimelineStatsResponse,
    summary="Get chronological spending and hidden-fee trends",
)
async def bills_timeline_stats(
    granularity: TimelineGranularity = Query(default="month"),
    tz_offset_minutes: int = Query(default=0, ge=-720, le=840),
    filters: BillFilters = Depends(_build_bill_filters_dep),
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> TimelineStatsResponse:
    """Return spend, hidden fees, taxes, discounts, and vertical shares grouped by day/week/month."""
    await require_db_ready(settings, manager)
    return await get_timeline_stats(
        filters,
        granularity=granularity,
        tz_offset_minutes=tz_offset_minutes,
    )


@router.get(
    "/stats/ratings",
    response_model=RatingsStatsResponse,
    summary="Get user rating distribution, tags, and merchant rating leaderboards",
)
async def bills_ratings_stats(
    limit: int = Query(default=10, ge=1, le=50),
    filters: BillFilters = Depends(_build_bill_filters_dep),
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> RatingsStatsResponse:
    """Aggregate 1-5 star rating counts, user tags, and top/worst rated merchants."""
    await require_db_ready(settings, manager)
    return await get_ratings_stats(filters, limit=limit)


@router.get(
    "/stats/{vertical}",
    response_model=VerticalStatsResponse,
    summary="Get vertical-specific spending KPIs, cost split, and domain insights",
)
async def bills_vertical_stats(
    vertical: str,
    merchants_limit: int = Query(default=10, ge=1, le=50),
    items_limit: int = Query(default=15, ge=1, le=50),
    tz_offset_minutes: int = Query(default=0, ge=-720, le=840),
    filters: BillFilters = Depends(_build_common_filters_dep),
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> VerticalStatsResponse:
    """Aggregate vertical-specific metrics (Food, Rides, Quick Commerce, Events, etc.) with optional service scoping."""
    await require_db_ready(settings, manager)
    try:
        return await get_vertical_stats(
            vertical,
            filters,
            merchants_limit=merchants_limit,
            items_limit=items_limit,
            tz_offset_minutes=tz_offset_minutes,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get(
    "",
    response_model=BillListResponse,
    summary="List, filter, sort, and paginate bills",
)
async def list_bills_endpoint(
    filters: BillFilters = Depends(_build_bill_filters_dep),
    sort_by: BillSortField = Query(default="order_date"),
    sort_desc: bool = Query(default=True),
    sort_order: Literal["asc", "desc"] | None = Query(
        default=None,
        description="Optional explicit sort order (`asc` or `desc`); overrides `sort_desc` when set.",
    ),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> BillListResponse:
    """Query paginated bills matching service, vertical, date, merchant, amount, tag, and search filters."""
    await require_db_ready(settings, manager)
    effective_desc = (sort_order == "desc") if sort_order is not None else sort_desc
    bills, total = await list_bills(
        filters,
        page=page,
        limit=limit,
        sort_by=sort_by,
        sort_desc=effective_desc,
    )
    return BillListResponse(
        items=[BillSummary.from_bill(bill) for bill in bills],
        total=total,
        page=page,
        limit=limit,
        has_more=(page * limit) < total,
    )


@router.post(
    "",
    response_model=BillResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a manual or structured bill entry",
)
async def create_bill_endpoint(
    payload: BillCreate,
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> BillResponse:
    """Create a new Bill document with automatic vertical inference and merchant canonicalization."""
    await require_db_ready(settings, manager)
    effective_payload = payload
    updates: dict[str, object] = {}
    if "source_type" not in payload.model_fields_set and payload.source_email_id is None:
        updates["source_type"] = SourceType.MANUAL
    if "detail_level" not in payload.model_fields_set and len(payload.items) > 0:
        updates["detail_level"] = DetailLevel.FULL
    if updates:
        effective_payload = payload.model_copy(update=updates)

    try:
        created = await create_bill(effective_payload)
    except DuplicateKeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A bill with the same source_email_id or (source_service, order_ref) already exists.",
        ) from exc
    return BillResponse.from_bill(created)


@router.get(
    "/{bill_id}",
    response_model=BillResponse,
    summary="Get full details for a single bill",
)
async def get_bill_endpoint(
    bill_id: str,
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> BillResponse:
    """Retrieve a single Bill document by MongoDB ObjectId."""
    await require_db_ready(settings, manager)
    bill = await get_bill_by_id(bill_id)
    if bill is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bill not found.",
        )
    if not bill.source_pdfs:
        legacy_pdfs = await build_legacy_source_pdfs(bill)
        if legacy_pdfs:
            bill.source_pdfs = legacy_pdfs
    return BillResponse.from_bill(bill)


def _safe_inline_pdf_filename(raw_name: str | None) -> str:
    """Sanitize Content-Disposition inline filename while keeping clean ASCII slug structure."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (raw_name or "").strip()).strip("._")
    if not cleaned:
        return "invoice.pdf"
    if not cleaned.lower().endswith(".pdf"):
        cleaned = f"{cleaned}.pdf"
    return cleaned[:160]


@router.get(
    "/{bill_id}/pdfs/{sha256}",
    summary="View or download a PDF attached to a bill from MongoDB",
)
async def get_bill_pdf_endpoint(
    bill_id: str,
    sha256: str,
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> Response:
    """Serve stored PDF bytes associated with the bill (falling back to Gmail attachment fetch)."""
    await require_db_ready(settings, manager)
    bill = await get_bill_by_id(bill_id)
    if bill is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bill not found.",
        )

    digest = sha256.strip().lower()
    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid PDF digest.",
        )

    entries = list(bill.source_pdfs) if bill.source_pdfs else await build_legacy_source_pdfs(bill)
    matched_entry = next((entry for entry in entries if entry.sha256.lower() == digest), None)

    known_digests: set[str] = {entry.sha256.lower() for entry in entries}
    raw_ref_sha = extract_sha256_from_raw_ref(bill.raw_content_ref)
    if raw_ref_sha:
        known_digests.add(raw_ref_sha)
    meta_sha = str(bill.metadata.get("pdf_sha256") or "").strip().lower()
    if meta_sha:
        known_digests.add(meta_sha)

    processed_email: ProcessedEmail | None = None
    if bill.source_email_id:
        processed_email = await ProcessedEmail.find_one(
            ProcessedEmail.gmail_message_id == bill.source_email_id
        )
        if processed_email is not None:
            for att in processed_email.attachments:
                if att.is_pdf and att.sha256:
                    known_digests.add(att.sha256.lower())
            if processed_email.fetched_pdf_sha256:
                known_digests.add(processed_email.fetched_pdf_sha256.lower())

    if digest not in known_digests:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="PDF is not linked to this bill.",
        )

    preferred_name = (
        matched_entry.filename
        if matched_entry is not None
        else (bill.metadata.get("pdf_filename") or bill.source_file_path)
    )
    stored = await StoredPDF.find_one(StoredPDF.sha256 == digest)

    if stored is None and processed_email is not None:
        att_match = next(
            (
                att
                for att in processed_email.attachments
                if att.is_pdf and att.sha256 and att.sha256.lower() == digest and att.attachment_id
            ),
            None,
        )
        if att_match is not None and att_match.attachment_id:
            try:
                raw_bytes = await fetch_gmail_attachment_bytes(
                    processed_email.gmail_message_id,
                    att_match.attachment_id,
                    settings=settings,
                )
            except Exception:
                raw_bytes = None
            if raw_bytes:
                stored = await store_pdf_blob(
                    pdf_bytes=raw_bytes,
                    sha256=digest,
                    filename=str(preferred_name or att_match.filename or "invoice.pdf"),
                    original_filename=att_match.filename,
                    source_service=bill.source_service,
                )

    if stored is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="PDF file content is not cached in database yet; run Full Re-sync in Settings to store it.",
        )

    dl_filename = _safe_inline_pdf_filename(str(preferred_name or stored.filename))
    return Response(
        content=bytes(stored.content),
        media_type=stored.mime_type or "application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{dl_filename}"',
            "Cache-Control": "private, max-age=3600",
        },
    )


@router.patch(
    "/{bill_id}",
    response_model=BillResponse,
    summary="Update bill fields or save user rating, notes, and tags",
)
async def update_bill_endpoint(
    bill_id: str,
    payload: BillUpdate,
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> BillResponse:
    """Partially update an existing Bill (manual corrections, ratings, notes, tags, review status)."""
    await require_db_ready(settings, manager)
    try:
        updated = await update_bill(bill_id, payload)
    except DuplicateKeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another bill already uses that (source_service, order_ref).",
        ) from exc
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bill not found.",
        )
    return BillResponse.from_bill(updated)


@router.delete(
    "/{bill_id}",
    response_model=BillDeleteResponse,
    summary="Delete a single bill",
)
async def delete_bill_endpoint(
    bill_id: str,
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> BillDeleteResponse:
    """Delete a Bill document by ID."""
    await require_db_ready(settings, manager)
    deleted = await delete_bill(bill_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bill not found.",
        )
    return BillDeleteResponse(
        deleted=True,
        id=bill_id,
        message="Bill deleted successfully.",
    )
