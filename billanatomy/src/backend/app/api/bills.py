"""Bills API routes — PDF upload & parsing (PR 6), extensible with CRUD/stats in PR 7."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status

from app.api.dependencies import get_db_manager, require_db_ready
from app.config import Settings, get_settings
from app.database import DatabaseManager
from app.models.bill import BillFields
from app.models.catalog import get_service_definition
from app.parsers.pdf_parser import (
    InvalidPDFError,
    PDFEncryptedError,
    PDFNoBillDataError,
    PDFNoTextError,
    parse_pdf_bytes,
    sanitize_pdf_filename,
)
from app.schemas.bill import BillResponse, PDFUploadResponse
from app.services.bill_service import persist_parsed_bill, resolve_canonical_merchant

router = APIRouter(prefix="/bills", tags=["bills"])

_ALLOWED_PDF_MIME_TYPES = frozenset(
    {
        "application/pdf",
        "application/x-pdf",
        "application/octet-stream",
        "",
    }
)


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
