"""PDF invoice/receipt extraction and Wave 1 + generic fallback bill parser."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
import hashlib
import io
import logging
from pathlib import Path
import re
from typing import Any, Literal

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfminer.pdfparser import PDFSyntaxError
from pdfplumber.utils.exceptions import MalformedPDFException, PdfminerException

from app.models.bill import Bill, BillCharges, BillDiscounts, BillItem
from app.models.catalog import infer_vertical_for_service
from app.models.common import ensure_utc, round_currency, utc_now
from app.models.enums import DetailLevel, ServiceName, SourceType, Vertical
from app.parsers.base import (
    DEFAULT_VALIDATION_TOLERANCE,
    NON_ITEM_LABEL_RE,
    BaseEmailParser,
    build_soup,
    clean_text,
    extract_datetime_from_text,
    extract_datetime_with_precision,
    extract_order_ref,
    extract_payment_method,
    extract_retail_financials,
    parse_inr_amount,
    parse_inr_or_free,
    parse_quantity_and_name,
    reconcile_item_prices,
)
from app.parsers.blinkit import _BLINKIT_ORDER_REF_PATTERNS, _extract_store_name
from app.parsers.district import (
    _DISTRICT_BOOKING_REF_PATTERNS,
    _extract_event_details,
    categorize_district_items,
    extract_district_identifiers,
    extract_district_labeled_items,
)
from app.parsers.uber import (
    _UBER_TRIP_REF_PATTERNS,
    _detect_vehicle_type,
    _extract_route_details,
    extract_uber_financials,
)
from app.parsers.zomato import _ZOMATO_ORDER_REF_PATTERNS, _extract_restaurant_name

logger = logging.getLogger(__name__)

_PDF_HEADER_MAGIC = b"%PDF-"
_CID_RUPEE_RE = re.compile(r"\(cid:8377\)|\u20a8", re.IGNORECASE)
_SPACE_COLLAPSE_RE = re.compile(r"[ \t]+")
_MULTI_SPACE_SPLIT_RE = re.compile(r"\s{2,}|\t+")
_COLON_PAIR_RE = re.compile(r"^\s*(?P<label>[^:\n]{2,80}?)\s*:\s*(?P<value>.+?)\s*$")
_INLINE_MULTI_KEY_SPLIT_RE = re.compile(
    r"\s+(?=(?:"
    r"Order\s*(?:ID|No\.?|Number|Date|Time)|"
    r"Ordered\s*(?:on|from|at)|"
    r"Invoice\s*(?:No\.?|Number|ID|Date)|"
    r"Booking\s*(?:ID|No\.?|Number|Date)|"
    r"Booked\s*(?:on|at)|"
    r"Trip\s*(?:ID|No\.?|Date)|"
    r"Ride\s*(?:ID|No\.?|Date)|"
    r"Delivered\s*(?:to|on|at)|"
    r"Delivery\s*(?:Address|Date)|"
    r"Payment\s*(?:Method|Mode)|"
    r"Paid\s*(?:via|using|by)|"
    r"Show\s*(?:Time|Date)|Showtime|Screen|Audi|Seats?|"
    r"Duration|Distance|Venue|Cinema|GSTIN|FSSAI|Date"
    r")\s*:)",
    re.IGNORECASE,
)
_SPACED_CURRENCY_PAIR_RE = re.compile(
    r"^\s*(?P<label>.+?)\s+(?P<value>(?:\(\s*)?[-−+]?\s*(?:₹|rs\.?|inr)\s*[-−+]?\s*[\d,]+(?:\.\d{1,2})?(?:\s*/-)?(?:\s*\))?|FREE)\s*$",
    re.IGNORECASE,
)
_STANDALONE_INR_AMOUNT_RE = re.compile(
    r"^\s*(?:\(\s*)?[-−+]?\s*(?:₹|rs\.?|inr)\s*[-−+]?\s*[\d,]+(?:\.\d{1,2})?(?:\s*/-)?(?:\s*\))?\s*$",
    re.IGNORECASE,
)
_WRAPPED_FINANCIAL_LABEL_RE = re.compile(
    r"\b(?:packaging|packing|delivery|handling|platform|small\s*cart|low\s*cart|surge|convenience|shipping|gst|cgst|sgst|igst|tax(?:es)?|tip|donation|feeding\s*india|coupon|discount)\b",
    re.IGNORECASE,
)
_BARE_DECIMAL_TOKEN_RE = re.compile(
    r"^\s*(?:\(\s*)?[-−+]?\s*(?:\d{1,3}(?:,\d{2,3})+|\d{1,6})(?:\.\d{1,2})?(?:\s*\))?\s*$"
)
_TEXT_ITEM_WITH_QTY_RE = re.compile(
    r"^\s*(?P<qty>\d{1,3})\s*[x×]\s*(?P<name>.+?)\s+(?P<amt>(?:₹|rs\.?|inr)\s*[\d,]+(?:\.\d{1,2})?(?:\s*/-)?)\s*$",
    re.IGNORECASE,
)
_TEXT_ITEM_PLAIN_RE = re.compile(
    r"^\s*(?P<name>[A-Za-z][^|\n]{1,120}?)\s{2,}(?P<amt>(?:₹|rs\.?|inr)\s*[\d,]+(?:\.\d{1,2})?(?:\s*/-)?)\s*$",
    re.IGNORECASE,
)
_SUMMARY_CONTEXT_RE = re.compile(
    r"\b(?:item\s*total|sub[\s-]*total|grand\s*total|delivery\s*(?:fee|charge)|handling\s*(?:fee|charge)|platform\s*fee|taxes|gst|amount\s*paid)\b",
    re.IGNORECASE,
)
_PDF_QTY_CELL_RE = re.compile(
    r"^(?:qty\s*[:\-]?\s*)?(?P<qty>\d{1,3})(?:\.0+)?\s*(?:x|×|nos?\.?|pcs?|units?)?$",
    re.IGNORECASE,
)
_SERIAL_NO_RE = re.compile(r"^\d{1,3}\.?$")
_HEADER_CELL_RE = re.compile(
    r"\b(?:sr\.?\s*no\.?|item|particulars|description|product|dish|goods|hsn|sac|qty|quantity|rate|unit\s*price|mrp|discount|taxable|cgst|sgst|igst|gst|amount|total|value)\b",
    re.IGNORECASE,
)
_NON_ITEM_META_LABEL_RE = re.compile(
    r"\b(?:order|invoice|booking|trip|ride|receipt|gstin|fssai|pan|tan|date|time|phone|mobile|email|address|customer|delivered|pickup|drop|venue|cinema|screen|seat|payment|paid|status)\b|"
    r"\b(?:hsn|sac)\s*(?:code|no\.?|number|:)|^(?:hsn|sac)$",
    re.IGNORECASE,
)
_INLINE_HSN_SAC_TAG_RE = re.compile(
    r"\s*\(\s*(?:HSN|SAC)(?:\s*[-:]?\s*[A-Z0-9]{2,12})?\s*(?:\)|$)",
    re.IGNORECASE,
)
_ANNEXURE_TABLE_HEADER_RE = re.compile(
    r"\b(?:nature\s+of\s+charge|tax\s+rate|cess\s+rate)\b",
    re.IGNORECASE,
)
_GENERIC_INVOICE_HEADING_RE = re.compile(
    r"^(?:tax\s+invoice|invoice|receipt|bill(?:\s+of\s+supply)?|order\s+(?:summary|details|receipt)|payment\s+receipt|original\s+for\s+recipient|duplicate\s+for\s+supplier|page\s+\d+(?:\s+of\s+\d+)?)$",
    re.IGNORECASE,
)
_GENERIC_VENDOR_LINE_RE = re.compile(
    r"^(?:sold\s+by|billed\s+by|issued\s+by|invoice\s+from|ordered\s+from|merchant|vendor|seller|store)\s*[:\-]\s*(?P<name>.{2,120})$",
    re.IGNORECASE,
)
_DATE_OR_CODE_LINE_RE = re.compile(
    r"^(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2}|gstin\b|fssai\b|pan\b|cin\b|sac\b|hsn\b|ph(?:one)?\b|tel\b)",
    re.IGNORECASE,
)

# Service disambiguation patterns (Wave 1 active services)
_DISTRICT_CONTEXT_RE = re.compile(
    r"\b(?:district\.in|district\s+by\s+zomato|zomato\s+entertainment|district\s+(?:events?|movies?|dining)|"
    r"orbgen\s+technologies|ticketnew(?:\.com)?)\b",
    re.IGNORECASE,
)
_DISTRICT_WORD_RE = re.compile(r"\bdistrict\b", re.IGNORECASE)
_DISTRICT_EVENT_CLUES_RE = re.compile(
    r"\b(?:booking\s*id|convenience\s*fee|cinema|theatre|theater|screen|audi|seat[s]?|showtime|ticket[s]?|concert|movie)\b",
    re.IGNORECASE,
)
_BLINKIT_STRONG_RE = re.compile(
    r"\b(?:blinkit\.com|blinkit|blink\s+commerce(?:\s+private\s+limited)?|grofers)\b",
    re.IGNORECASE,
)
_BLINKIT_CLUE_RE = re.compile(
    r"\b(?:dark\s+store|small\s+cart\s*(?:fee|charge)|handling\s*(?:fee|charge))\b",
    re.IGNORECASE,
)
_UBER_STRONG_RE = re.compile(
    r"\b(?:uber\.com|uber\s+india(?:\s+systems)?|uber\s+b\.?v\.?|thanks\s+for\s+riding|you\s+rode\s+with|uber\s+(?:go|auto|moto|premier|comfort|rentals|shuttle|reserve|green|black|pool|xl|pet|intercity))\b",
    re.IGNORECASE,
)
_UBER_WORD_RE = re.compile(r"\buber\b", re.IGNORECASE)
_ZOMATO_STRONG_RE = re.compile(
    r"\b(?:zomato\.com|zomato\s+limited|zomato\s+order|ordered\s+from.+zomato)\b",
    re.IGNORECASE,
)
_ZOMATO_WORD_RE = re.compile(r"\bzomato\b", re.IGNORECASE)
_ZOMATO_CLUE_RE = re.compile(
    r"\b(?:restaurant\s+packaging|feeding\s+india|delivery\s+partner)\b",
    re.IGNORECASE,
)

_WAVE1_ACTIVE_SERVICES = frozenset(
    {
        ServiceName.ZOMATO.value,
        ServiceName.UBER.value,
        ServiceName.BLINKIT.value,
        ServiceName.DISTRICT.value,
    }
)


class PDFParserError(Exception):
    """Base error raised during PDF validation, text extraction, or bill parsing."""


class InvalidPDFError(PDFParserError):
    """Raised when uploaded bytes are empty, missing PDF magic header, or corrupt."""


class PDFEncryptedError(PDFParserError):
    """Raised when a PDF requires a password and cannot be decrypted."""


class PDFNoTextError(PDFParserError):
    """Raised when a valid PDF contains zero extractable text (e.g. scanned images)."""


class PDFNoBillDataError(PDFParserError):
    """Raised when readable PDF text contains no recognizable bill or payable total."""


@dataclass(frozen=True, slots=True)
class ExtractedPDFContent:
    """Extracted text, layout lines, tables, and SHA-256 metadata across all PDF pages."""

    page_count: int
    pages_text: tuple[str, ...]
    pages_layout_text: tuple[str, ...]
    tables: tuple[list[list[str]], ...]
    raw_text: str
    layout_text: str
    sha256: str
    extraction_method: Literal["pdfplumber", "pypdf2_fallback"]
    pages_tables: tuple[list[list[list[str]]], ...] = ()


@dataclass(slots=True)
class ParsedPDFResult:
    """Complete PDF parse output including Bill document and extraction diagnostics."""

    bill: Bill | None
    detected_service: str
    detected_vertical: str
    page_count: int
    sha256: str
    extraction_method: str
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class _TableColumnMap:
    """Detected column indices inside an invoice line-item table."""

    sr_idx: int | None
    name_idx: int
    qty_idx: int | None
    unit_price_idx: int | None
    taxable_idx: int | None
    amount_idx: int | None


def sanitize_pdf_filename(filename: str | None) -> str:
    """Extract a safe single-segment PDF filename without directory traversal."""
    if not filename or not filename.strip():
        return "uploaded_invoice.pdf"
    base = Path(filename.replace("\\", "/")).name.strip()
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]+", "_", base).strip(" ._")
    if not cleaned:
        return "uploaded_invoice.pdf"
    if not cleaned.lower().endswith(".pdf"):
        cleaned = f"{cleaned}.pdf"
    return cleaned[:255]


def _normalize_pdf_text(raw: str, *, collapse_spaces: bool = True) -> str:
    """Normalize zero-width chars, NBSP, and common Rupee CID artifacts in PDF text."""
    if not raw:
        return ""
    text = raw.replace("\xa0", " ")
    text = re.sub(r"[\u200b-\u200d\ufeff]", "", text)
    text = _CID_RUPEE_RE.sub("₹", text)
    lines: list[str] = []
    for line in text.splitlines():
        stripped = line.rstrip()
        if collapse_spaces:
            stripped = _SPACE_COLLAPSE_RE.sub(" ", stripped).strip()
        if stripped:
            lines.append(stripped)
    return "\n".join(lines)


def _clean_pdf_tables(raw_tables: list[list[list[str | None]]]) -> list[list[list[str]]]:
    """Normalize cell text inside pdfplumber tables while preserving column indices."""
    cleaned_tables: list[list[list[str]]] = []
    for table in raw_tables:
        rows: list[list[str]] = []
        for row in table or []:
            if not row:
                continue
            normalized_row = [clean_text(_CID_RUPEE_RE.sub("₹", cell or "")) for cell in row]
            if any(normalized_row):
                rows.append(normalized_row)
        if rows:
            cleaned_tables.append(rows)
    return cleaned_tables


def _has_pdf_magic(pdf_bytes: bytes) -> bool:
    """Check whether bytes begin with a valid `%PDF-` header within the first 1 KiB."""
    return _PDF_HEADER_MAGIC in pdf_bytes[:1024]


def _is_encrypted_pdf_error(exc: BaseException) -> bool:
    """Detect whether an exception from pdfplumber/pdfminer indicates an encrypted PDF."""
    if isinstance(exc, PDFPasswordIncorrect):
        return True
    if exc.args and isinstance(exc.args[0], PDFPasswordIncorrect):
        return True
    return "password" in str(exc).lower()


def _extract_with_pypdf2(pdf_bytes: bytes) -> tuple[int, list[str]]:
    """Fallback text extraction across all pages via PyPDF2."""
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        from PyPDF2 import PdfReader
        from PyPDF2.errors import FileNotDecryptedError, PdfReadError

    try:
        reader = PdfReader(io.BytesIO(pdf_bytes), strict=False)
        if reader.is_encrypted:
            try:
                decrypted = reader.decrypt("")
            except Exception as exc:
                raise PDFEncryptedError(
                    "PDF is password-protected or encrypted and cannot be parsed."
                ) from exc
            if not decrypted:
                raise PDFEncryptedError(
                    "PDF is password-protected or encrypted and cannot be parsed."
                )

        page_count = len(reader.pages)
        if page_count == 0:
            raise InvalidPDFError("PDF document contains zero pages.")

        pages_text = [
            _normalize_pdf_text(page.extract_text() or "")
            for page in reader.pages
        ]
        return page_count, pages_text
    except PDFParserError:
        raise
    except (FileNotDecryptedError,) as exc:
        raise PDFEncryptedError(
            "PDF is password-protected or encrypted and cannot be parsed."
        ) from exc
    except (PdfReadError, ValueError, TypeError, KeyError, IndexError, OSError) as exc:
        raise InvalidPDFError(f"Unable to read PDF document: {exc}") from exc


def extract_pdf_content(pdf_bytes: bytes) -> ExtractedPDFContent:
    """Extract text, layout-spaced text, and tables across all pages using pdfplumber."""
    if not pdf_bytes:
        raise InvalidPDFError("Uploaded PDF file is empty.")
    if not _has_pdf_magic(pdf_bytes):
        raise InvalidPDFError("File is not a valid PDF document (missing %PDF header).")

    sha256_hex = hashlib.sha256(pdf_bytes).hexdigest()
    pages_text: list[str] = []
    pages_layout_text: list[str] = []
    pages_tables: list[list[list[list[str]]]] = []
    all_tables: list[list[list[str]]] = []
    extraction_method: Literal["pdfplumber", "pypdf2_fallback"] = "pdfplumber"

    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            page_count = len(pdf.pages)
            if page_count == 0:
                raise InvalidPDFError("PDF document contains zero pages.")
            for page in pdf.pages:
                text = page.extract_text(x_tolerance=2, y_tolerance=3) or page.extract_text() or ""
                norm_text = _normalize_pdf_text(text, collapse_spaces=True)
                pages_text.append(norm_text)

                raw_layout = page.extract_text(layout=True) or text
                norm_layout = _normalize_pdf_text(raw_layout, collapse_spaces=False)
                pages_layout_text.append(norm_layout)

                tables = _clean_pdf_tables(page.extract_tables() or [])
                pages_tables.append(tables)
                all_tables.extend(tables)

    except PDFParserError:
        raise
    except (
        PdfminerException,
        MalformedPDFException,
        PDFSyntaxError,
        PDFPasswordIncorrect,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OSError,
    ) as exc:
        if _is_encrypted_pdf_error(exc):
            raise PDFEncryptedError(
                "PDF is password-protected or encrypted and cannot be parsed."
            ) from exc
        logger.warning("pdfplumber failed, falling back to PyPDF2: %s", exc)
        extraction_method = "pypdf2_fallback"
        page_count, pages_text = _extract_with_pypdf2(pdf_bytes)
        pages_layout_text = list(pages_text)
        all_tables = []

    raw_text = "\n".join(part for part in pages_text if part).strip()
    layout_text = "\n".join(part for part in pages_layout_text if part).strip()
    has_table_text = any(any(cell for cell in row) for table in all_tables for row in table)

    if not raw_text and not has_table_text and extraction_method == "pdfplumber":
        # Some PDFs use font encodings that PyPDF2 decodes cleanly even when pdfplumber yields blank text.
        try:
            fallback_count, fallback_pages = _extract_with_pypdf2(pdf_bytes)
            fallback_text = "\n".join(part for part in fallback_pages if part).strip()
            if fallback_text:
                page_count = fallback_count
                pages_text = fallback_pages
                pages_layout_text = list(fallback_pages)
                raw_text = fallback_text
                layout_text = fallback_text
                extraction_method = "pypdf2_fallback"
        except PDFParserError as fallback_exc:
            if isinstance(fallback_exc, PDFEncryptedError):
                raise

    if not raw_text and not has_table_text:
        raise PDFNoTextError(
            "No extractable text found in PDF (scanned image PDFs without a text layer are not supported)."
        )

    return ExtractedPDFContent(
        page_count=page_count,
        pages_text=tuple(pages_text),
        pages_layout_text=tuple(pages_layout_text),
        tables=tuple(all_tables),
        raw_text=raw_text,
        layout_text=layout_text,
        sha256=sha256_hex,
        extraction_method=extraction_method,
        pages_tables=tuple(pages_tables),
    )


async def extract_pdf_content_async(pdf_bytes: bytes) -> ExtractedPDFContent:
    """Run CPU-bound PDF extraction in a worker thread without blocking FastAPI's event loop."""
    return await asyncio.to_thread(extract_pdf_content, pdf_bytes)


def identify_service_from_pdf(
    content: ExtractedPDFContent | str,
    *,
    filename: str | None = None,
    service_hint: str | None = None,
) -> tuple[str, str]:
    """Identify Wave 1 service slug and vertical from PDF text/filename, or fallback to `other`."""
    text = content.raw_text if isinstance(content, ExtractedPDFContent) else content
    fname = (filename or "").lower()
    normalized = clean_text(text)

    scores: dict[str, int] = {
        ServiceName.DISTRICT.value: 0,
        ServiceName.BLINKIT.value: 0,
        ServiceName.UBER.value: 0,
        ServiceName.ZOMATO.value: 0,
    }

    # District (check before Zomato because District legal entities say "District by Zomato" / "Zomato Entertainment")
    if _DISTRICT_CONTEXT_RE.search(normalized):
        scores[ServiceName.DISTRICT.value] += 6
    if _DISTRICT_WORD_RE.search(normalized) and _DISTRICT_EVENT_CLUES_RE.search(normalized):
        scores[ServiceName.DISTRICT.value] += 4
    if re.search(r"\bmovie\s+theatre\b|\bmovie\s*&\s*showtime\b|\bbooking\s+charge\b", normalized, re.IGNORECASE):
        scores[ServiceName.DISTRICT.value] += 4
    if any(k in fname for k in ("district", "ticketnew", "bill-summary", "bill_summary")):
        scores[ServiceName.DISTRICT.value] += 2

    # Blinkit (check before Zomato because Blinkit is a Zomato group entity)
    if _BLINKIT_STRONG_RE.search(normalized):
        scores[ServiceName.BLINKIT.value] += 6
    if _BLINKIT_CLUE_RE.search(normalized):
        scores[ServiceName.BLINKIT.value] += 2
    if "blinkit" in fname:
        scores[ServiceName.BLINKIT.value] += 2

    # Uber
    if _UBER_STRONG_RE.search(normalized):
        scores[ServiceName.UBER.value] += 6
    elif _UBER_WORD_RE.search(normalized):
        scores[ServiceName.UBER.value] += 3
    if "uber" in fname:
        scores[ServiceName.UBER.value] += 2

    # Zomato (strip District-by-Zomato / Zomato Entertainment mentions first)
    zomato_probe = _DISTRICT_CONTEXT_RE.sub(" ", normalized)
    if _ZOMATO_STRONG_RE.search(zomato_probe):
        scores[ServiceName.ZOMATO.value] += 6
    elif _ZOMATO_WORD_RE.search(zomato_probe):
        scores[ServiceName.ZOMATO.value] += 4
    if _ZOMATO_CLUE_RE.search(zomato_probe):
        scores[ServiceName.ZOMATO.value] += 2
    if "zomato" in fname and "district" not in fname:
        scores[ServiceName.ZOMATO.value] += 2

    priority_order = (
        ServiceName.DISTRICT.value,
        ServiceName.BLINKIT.value,
        ServiceName.UBER.value,
        ServiceName.ZOMATO.value,
    )
    best_service: str | None = None
    best_score = 0
    for svc in priority_order:
        score = scores[svc]
        if score > best_score:
            best_score = score
            best_service = svc

    if best_service is not None and best_score >= 3:
        vertical = infer_vertical_for_service(best_service) or Vertical.OTHER.value
        return best_service, vertical

    if service_hint:
        cleaned_hint = service_hint.strip().lower()
        if cleaned_hint in _WAVE1_ACTIVE_SERVICES or cleaned_hint == ServiceName.OTHER.value:
            vertical = infer_vertical_for_service(cleaned_hint) or Vertical.OTHER.value
            return cleaned_hint, vertical

    return ServiceName.OTHER.value, Vertical.OTHER.value


def _parse_pdf_qty(cell: str) -> int | None:
    """Parse an integer item quantity from a PDF table cell."""
    cleaned = clean_text(cell)
    if not cleaned:
        return None
    match = _PDF_QTY_CELL_RE.match(cleaned)
    if not match:
        return None
    qty = int(match.group("qty"))
    return qty if 1 <= qty <= 500 else None


def _is_pdf_item_header(cells: list[str]) -> _TableColumnMap | None:
    """Detect whether a table or spaced row is an invoice item header and map column indices."""
    non_empty = [c for c in cells if c]
    if len(non_empty) < 2:
        return None
    if any(_ANNEXURE_TABLE_HEADER_RE.search(c) for c in non_empty) and not any(
        re.search(r"\b(?:item|particulars|description|product|dish|goods|qty|quantity|total)\b", c, re.IGNORECASE)
        for c in non_empty
    ):
        return None
    header_hits = sum(1 for c in non_empty if _HEADER_CELL_RE.search(c))
    if header_hits < 2:
        return None

    sr_idx: int | None = None
    name_idx: int | None = None
    qty_idx: int | None = None
    unit_price_idx: int | None = None
    taxable_idx: int | None = None
    amount_idx: int | None = None

    for idx, cell in enumerate(cells):
        low = cell.lower()
        if not low:
            continue
        if sr_idx is None and re.match(r"^(?:sr\.?\s*no\.?|s\.?\s*no\.?|#|no\.?)$", low):
            sr_idx = idx
        elif name_idx is None and re.search(
            r"\b(?:item|particulars|description|product|dish|goods|service|menu|name)\b",
            low,
        ):
            name_idx = idx
        elif qty_idx is None and re.search(r"\b(?:qty|quantity|units?|nos?\.?)\b", low):
            qty_idx = idx
        elif (
            unit_price_idx is None
            and re.search(r"\b(?:rate|unit\s*price|mrp|price)\b", low)
            and not re.search(r"\b(?:tax|gst)\b", low)
        ):
            unit_price_idx = idx
        elif taxable_idx is None and re.search(r"\btaxable\b", low):
            taxable_idx = idx
        elif re.search(
            r"\b(?:total|net\s*amount|gross\s*amount|line\s*total|amount|value|payable)\b",
            low,
        ) and not re.search(r"\b(?:taxable|cgst|sgst|igst|discount)\b", low):
            amount_idx = idx

    if name_idx is None:
        # Fallback to first non-serial column
        for idx, cell in enumerate(cells):
            if cell and idx != sr_idx and idx != qty_idx and idx != amount_idx:
                name_idx = idx
                break
    if name_idx is None:
        return None
    if amount_idx is None:
        # Prefer rightmost non-empty column when header says "Rate / Value"
        for idx in range(len(cells) - 1, name_idx, -1):
            if cells[idx] and idx != qty_idx:
                amount_idx = idx
                break

    return _TableColumnMap(
        sr_idx=sr_idx,
        name_idx=name_idx,
        qty_idx=qty_idx,
        unit_price_idx=unit_price_idx,
        taxable_idx=taxable_idx,
        amount_idx=amount_idx,
    )


_STANDALONE_TOTAL_ROW_RE = re.compile(
    r"^(?:total|invoice\s+(?:value|total)|total\s+(?:amount|invoice\s+value))(?:\s*\([^)]*\))?$",
    re.IGNORECASE,
)


def _is_non_item_label(label: str) -> bool:
    """Return True if a row label belongs to summary, charges, taxes, or metadata rather than an item."""
    cleaned = clean_text(label)
    if not cleaned or not re.search(r"[A-Za-z]", cleaned):
        return True
    if _STANDALONE_TOTAL_ROW_RE.match(cleaned):
        return True
    if NON_ITEM_LABEL_RE.search(cleaned):
        return True
    if _NON_ITEM_META_LABEL_RE.search(cleaned):
        return True
    if _GENERIC_INVOICE_HEADING_RE.match(cleaned):
        return True
    return False


def _looks_like_pdf_amount_value(text: str) -> bool:
    """Return True when text contains an INR currency expression, FREE, or bare decimal."""
    cleaned = clean_text(text)
    if not cleaned:
        return False
    if parse_inr_or_free(cleaned, allow_bare_number=False) is not None:
        return True
    return bool(_BARE_DECIMAL_TOKEN_RE.match(cleaned))


def _extract_colon_segments(cells: list[str], add_pair: Any) -> bool:
    """Extract `Label: Value` pairs when side-by-side columns or lines hold multiple metadata keys."""
    matched = False
    for cell in cells:
        segments = _INLINE_MULTI_KEY_SPLIT_RE.split(cell)
        for seg in segments:
            colon = _COLON_PAIR_RE.match(seg)
            if colon:
                add_pair(colon.group("label"), colon.group("value"))
                matched = True
    return matched


@dataclass(slots=True)
class _ExtractedPDFSignals:
    pairs: list[tuple[str, str]]
    total_track_items: list[tuple[str, int, float, str | None]]
    taxable_track_items: list[tuple[str, int, float, str | None]]


class _SignalAccumulator:
    """Mutable accumulator deduplicating structured PDF key-value pairs and line items."""

    def __init__(self, *, default_category: str | None) -> None:
        self.default_category = default_category
        self.pairs: list[tuple[str, str]] = []
        self.seen_pairs: set[tuple[str, str]] = set()
        self.seen_label_amounts: set[tuple[str, float]] = set()
        self.table_row_signatures: set[str] = set()
        self.structured_line_signatures: set[str] = set()
        self.total_track: list[tuple[str, int, float, str | None]] = []
        self.taxable_track: list[tuple[str, int, float, str | None]] = []

    def add_pair(
        self,
        label: str,
        value: str,
        *,
        from_structured: bool,
        allow_duplicate_structured: bool = False,
    ) -> None:
        cleaned_label = clean_text(label).strip(":-–— ")
        cleaned_value = clean_text(value)
        if not cleaned_label or not cleaned_value or len(cleaned_label) > 120:
            return
        sig_key = (cleaned_label.lower(), cleaned_value.lower())
        if sig_key in self.seen_pairs and not (from_structured and allow_duplicate_structured):
            return
        amt = parse_inr_or_free(cleaned_value, allow_bare_number=True)
        if amt is not None and not from_structured:
            # Skip plain-text duplicate when structured table/layout already captured same label & amount
            if (cleaned_label.lower(), amt) in self.seen_label_amounts:
                return
        self.seen_pairs.add(sig_key)
        if amt is not None:
            self.seen_label_amounts.add((cleaned_label.lower(), amt))
        self.pairs.append((cleaned_label, cleaned_value))

    def append_item(
        self,
        name: str,
        qty: int,
        total_amt: float,
        taxable_amt: float | None,
    ) -> None:
        self.total_track.append((name, qty, total_amt, self.default_category))
        self.taxable_track.append(
            (name, qty, taxable_amt if taxable_amt is not None else total_amt, self.default_category)
        )


def _extract_table_signals(
    tables: tuple[list[list[str]], ...],
    acc: _SignalAccumulator,
) -> None:
    """Extract pairs and GST-aware line items from bordered pdfplumber tables."""
    for table in tables:
        col_map: _TableColumnMap | None = None
        is_annexure_table = any(
            _ANNEXURE_TABLE_HEADER_RE.search(cell)
            for row in table[:2]
            for cell in row
            if cell
        )
        if is_annexure_table:
            continue
        for row in table:
            non_empty = [c for c in row if c]
            if not non_empty:
                continue
            acc.table_row_signatures.add(clean_text(" ".join(non_empty)).lower())

            detected_header = _is_pdf_item_header(row)
            if detected_header is not None:
                col_map = detected_header
                continue

            first_cell = non_empty[0]
            if len(non_empty) == 2 and (
                _is_non_item_label(first_cell)
                or col_map is None
                or first_cell.endswith(":")
            ):
                if not _extract_colon_segments(
                    non_empty if all(":" in c for c in non_empty) else [],
                    lambda l, v: acc.add_pair(l, v, from_structured=True),
                ):
                    acc.add_pair(non_empty[0], non_empty[1], from_structured=True)
                continue

            if len(non_empty) >= 2 and (
                NON_ITEM_LABEL_RE.search(first_cell)
                or (
                    col_map is not None
                    and col_map.name_idx < len(row)
                    and row[col_map.name_idx]
                    and NON_ITEM_LABEL_RE.search(row[col_map.name_idx])
                )
            ):
                label_cell = (
                    row[col_map.name_idx]
                    if (
                        col_map is not None
                        and col_map.name_idx < len(row)
                        and row[col_map.name_idx]
                        and NON_ITEM_LABEL_RE.search(row[col_map.name_idx])
                    )
                    else first_cell
                )
                amt_cell = (
                    row[col_map.amount_idx]
                    if (
                        col_map is not None
                        and col_map.amount_idx is not None
                        and col_map.amount_idx < len(row)
                        and row[col_map.amount_idx]
                    )
                    else non_empty[-1]
                )
                # Skip merged multi-row summary cells (e.g. "Booking Charge / SubTotal / IGST" + "₹75 ₹75 ₹13.50");
                # layout signals already extract each clean individual row without conflating totals.
                currency_hits = re.findall(r"(?:₹|rs\.?|inr)\s*[\d,]+(?:\.\d{1,2})?", amt_cell, re.IGNORECASE)
                if len(currency_hits) < 2:
                    acc.add_pair(
                        label_cell,
                        amt_cell,
                        from_structured=True,
                        allow_duplicate_structured=(col_map is not None),
                    )
                continue

            if col_map is not None and col_map.name_idx < len(row):
                raw_name = row[col_map.name_idx]
                qty_raw = (
                    row[col_map.qty_idx]
                    if col_map.qty_idx is not None and col_map.qty_idx < len(row)
                    else ""
                )
                unit_raw = (
                    row[col_map.unit_price_idx]
                    if col_map.unit_price_idx is not None and col_map.unit_price_idx < len(row)
                    else ""
                )
                taxable_raw = (
                    row[col_map.taxable_idx]
                    if col_map.taxable_idx is not None and col_map.taxable_idx < len(row)
                    else ""
                )
                amt_raw = (
                    row[col_map.amount_idx]
                    if col_map.amount_idx is not None and col_map.amount_idx < len(row)
                    else non_empty[-1]
                )

                amt = parse_inr_amount(amt_raw, allow_bare_number=True)
                unit_amt = parse_inr_amount(unit_raw, allow_bare_number=True) if unit_raw else None
                taxable_amt = (
                    parse_inr_amount(taxable_raw, allow_bare_number=True) if taxable_raw else None
                )
                parsed_qty = _parse_pdf_qty(qty_raw)

                raw_name_clean = clean_text(_INLINE_HSN_SAC_TAG_RE.sub("", raw_name)) or clean_text(raw_name)
                # Multi-line wrapped item description inside pdfplumber table
                if (
                    raw_name_clean
                    and amt is None
                    and parsed_qty is None
                    and acc.total_track
                    and not _is_non_item_label(raw_name_clean)
                    and not _DATE_OR_CODE_LINE_RE.match(raw_name_clean)
                ):
                    prev_name, prev_q, prev_a, prev_c = acc.total_track[-1]
                    merged_name = f"{prev_name} {raw_name_clean}"[:240]
                    acc.total_track[-1] = (merged_name, prev_q, prev_a, prev_c)
                    _, tq, ta, tc = acc.taxable_track[-1]
                    acc.taxable_track[-1] = (merged_name, tq, ta, tc)
                    continue

                if raw_name_clean and amt is not None and amt >= 0.0 and not _is_non_item_label(raw_name_clean):
                    inferred_qty, clean_name = parse_quantity_and_name(raw_name_clean)
                    qty = parsed_qty if parsed_qty is not None else inferred_qty
                    pre_tax = taxable_amt
                    if pre_tax is None and unit_amt is not None and unit_amt > 0:
                        candidate_pre = round_currency(qty * unit_amt)
                        if candidate_pre + 0.5 < amt:
                            pre_tax = candidate_pre
                    acc.append_item(clean_name, qty, amt, pre_tax)
                    continue

            # Headerless multi-column item rows
            working = list(non_empty)
            if len(working) >= 4 and _SERIAL_NO_RE.match(working[0]):
                working = working[1:]
            if len(working) >= 3:
                amt = parse_inr_amount(working[-1], allow_bare_number=False)
                qty_mid = _parse_pdf_qty(working[1])
                if (
                    amt is not None
                    and amt >= 0.0
                    and qty_mid is not None
                    and not _is_non_item_label(working[0])
                ):
                    _, clean_name = parse_quantity_and_name(working[0])
                    acc.append_item(clean_name, qty_mid, amt, None)
                    continue
            if len(working) >= 3 and all(":" in cell for cell in working):
                _extract_colon_segments(
                    working, lambda l, v: acc.add_pair(l, v, from_structured=True)
                )


def _extract_layout_signals(
    content: ExtractedPDFContent,
    *,
    service: str,
    collect_borderless_items: bool,
    has_summary_ctx: bool,
    acc: _SignalAccumulator,
) -> None:
    """Extract aligned pairs and borderless column items from layout-preserved text."""
    borderless_col_map: _TableColumnMap | None = None

    for raw_line in content.layout_text.splitlines():
        sig = clean_text(raw_line).lower()
        if not sig or sig in acc.table_row_signatures:
            continue
        cols = [clean_text(c) for c in _MULTI_SPACE_SPLIT_RE.split(raw_line.strip()) if clean_text(c)]
        if len(cols) < 2:
            continue
        acc.structured_line_signatures.add(sig)

        if all(":" in c for c in cols):
            _extract_colon_segments(
                cols, lambda l, v: acc.add_pair(l, v, from_structured=True)
            )
            continue

        if len(cols) == 2:
            left, right = cols[0], cols[1]
            is_financial_or_meta_row = (
                service == ServiceName.UBER.value
                or _is_non_item_label(left)
                or left.endswith(":")
                or bool(
                    re.search(
                        r"\b(?:subtotal|total|fee|charge|tax|gst|tip|promo|coupon|discount|cashback|round)\b",
                        left,
                        re.IGNORECASE,
                    )
                )
            )
            if is_financial_or_meta_row and (
                left.endswith(":") or _looks_like_pdf_amount_value(right)
            ):
                acc.add_pair(left, right, from_structured=True)
            elif (
                not collect_borderless_items
                and _looks_like_pdf_amount_value(right)
                and not re.match(r"^\d+\s*[x×]", left, re.IGNORECASE)
            ):
                acc.add_pair(left, right, from_structured=True)
        elif NON_ITEM_LABEL_RE.search(cols[0]) and _looks_like_pdf_amount_value(cols[-1]):
            acc.add_pair(cols[0], cols[-1], from_structured=True)

        if not collect_borderless_items:
            continue

        detected_hdr = _is_pdf_item_header(cols)
        if detected_hdr is not None:
            borderless_col_map = detected_hdr
            continue

        working = list(cols)
        if len(working) >= 4 and _SERIAL_NO_RE.match(working[0]):
            working = working[1:]

        if borderless_col_map is not None and len(cols) >= 3:
            name_idx = min(borderless_col_map.name_idx, len(cols) - 1)
            raw_name = cols[name_idx]
            amt = parse_inr_amount(cols[-1], allow_bare_number=True)
            qty = 1
            if borderless_col_map.qty_idx is not None and borderless_col_map.qty_idx < len(cols):
                qty = _parse_pdf_qty(cols[borderless_col_map.qty_idx]) or 1
            else:
                qty, raw_name = parse_quantity_and_name(raw_name)
            unit_amt = (
                parse_inr_amount(cols[borderless_col_map.unit_price_idx], allow_bare_number=True)
                if borderless_col_map.unit_price_idx is not None
                and borderless_col_map.unit_price_idx < len(cols)
                else None
            )
            taxable_amt = (
                parse_inr_amount(cols[borderless_col_map.taxable_idx], allow_bare_number=True)
                if borderless_col_map.taxable_idx is not None
                and borderless_col_map.taxable_idx < len(cols)
                else None
            )
            if raw_name and amt is not None and amt >= 0.0 and not _is_non_item_label(raw_name):
                pre_tax = taxable_amt
                if pre_tax is None and unit_amt is not None and unit_amt > 0 and qty * unit_amt + 0.5 < amt:
                    pre_tax = round_currency(qty * unit_amt)
                acc.append_item(raw_name, qty, amt, pre_tax)
                continue

        if len(working) >= 3:
            qty_mid = _parse_pdf_qty(working[1])
            amt = parse_inr_amount(
                working[-1],
                allow_bare_number=(borderless_col_map is not None or has_summary_ctx),
            )
            if (
                qty_mid is not None
                and amt is not None
                and amt >= 0.0
                and not _is_non_item_label(working[0])
            ):
                _, clean_name = parse_quantity_and_name(working[0])
                acc.append_item(clean_name, qty_mid, amt, None)
                continue

        if len(working) == 2 and not _is_non_item_label(working[0]):
            qty_pref, clean_name = parse_quantity_and_name(working[0])
            allow_bare = borderless_col_map is not None or has_summary_ctx
            amt = parse_inr_amount(working[1], allow_bare_number=allow_bare)
            if (
                amt is not None
                and amt >= 0.0
                and (
                    qty_pref > 1
                    or parse_inr_amount(working[1], allow_bare_number=False) is not None
                    or borderless_col_map is not None
                )
            ):
                acc.append_item(clean_name, qty_pref, amt, None)


_TEXT_ITEM_NAME_QTY_AMT_RE = re.compile(
    r"^\s*(?P<name>[A-Za-z][^₹\n]{1,90}?)\s+(?P<qty>\d{1,2})\s+(?P<amt>(?:₹|rs\.?|inr)\s*[\d,]+(?:\.\d{1,2})?(?:\s*/-)?)\s*$",
    re.IGNORECASE,
)


def _extract_plain_text_signals(
    content: ExtractedPDFContent,
    *,
    collect_inline_items: bool,
    has_summary_ctx: bool,
    acc: _SignalAccumulator,
) -> None:
    """Extract fallback colon/currency pairs and inline quantity items from plain PDF text."""
    raw_lines = [clean_text(line) for line in content.raw_text.splitlines()]
    non_empty_lines = [line for line in raw_lines if line]
    for idx, cleaned_line in enumerate(non_empty_lines):
        if len(cleaned_line) > 180:
            continue
        if cleaned_line.lower() in acc.table_row_signatures or cleaned_line.lower() in acc.structured_line_signatures:
            continue

        spaced = _SPACED_CURRENCY_PAIR_RE.match(cleaned_line)
        if spaced:
            acc.add_pair(spaced.group("label"), spaced.group("value"), from_structured=False)
        else:
            had_colon = _extract_colon_segments(
                [cleaned_line],
                lambda l, v: acc.add_pair(l, v, from_structured=False),
            )
            if (
                not had_colon
                and idx + 1 < len(non_empty_lines)
                and len(cleaned_line) <= 80
                and not _DATE_OR_CODE_LINE_RE.match(cleaned_line)
                and _WRAPPED_FINANCIAL_LABEL_RE.search(cleaned_line)
                and not _STANDALONE_INR_AMOUNT_RE.match(cleaned_line)
                and _STANDALONE_INR_AMOUNT_RE.match(non_empty_lines[idx + 1])
            ):
                acc.add_pair(cleaned_line, non_empty_lines[idx + 1], from_structured=False)

        if not collect_inline_items or acc.total_track:
            continue

        qty_match = _TEXT_ITEM_WITH_QTY_RE.match(cleaned_line)
        if qty_match:
            name_part = clean_text(qty_match.group("name"))
            amt = parse_inr_amount(qty_match.group("amt"))
            if amt is not None and amt >= 0.0 and not _is_non_item_label(name_part):
                acc.append_item(name_part, int(qty_match.group("qty")), amt, None)
            continue

        if has_summary_ctx:
            name_qty_match = _TEXT_ITEM_NAME_QTY_AMT_RE.match(cleaned_line)
            if name_qty_match:
                name_part = clean_text(name_qty_match.group("name"))
                amt = parse_inr_amount(name_qty_match.group("amt"))
                if amt is not None and amt >= 0.0 and not _is_non_item_label(name_part):
                    acc.append_item(name_part, int(name_qty_match.group("qty")), amt, None)
                continue
            plain_match = _TEXT_ITEM_PLAIN_RE.match(cleaned_line)
            if plain_match:
                name_part = clean_text(plain_match.group("name"))
                amt = parse_inr_amount(plain_match.group("amt"))
                if amt is not None and amt >= 0.0 and not _is_non_item_label(name_part):
                    qty, clean_name = parse_quantity_and_name(name_part)
                    acc.append_item(clean_name, qty, amt, None)


def _extract_pdf_signals(
    content: ExtractedPDFContent,
    *,
    service: str,
    default_category: str | None,
) -> _ExtractedPDFSignals:
    """Extract key-value pairs and item tracks from PDF tables and spaced layout lines."""
    acc = _SignalAccumulator(default_category=default_category)
    _extract_table_signals(content.tables, acc)

    has_summary_ctx = bool(_SUMMARY_CONTEXT_RE.search(content.raw_text))
    collect_borderless = not acc.total_track
    _extract_layout_signals(
        content,
        service=service,
        collect_borderless_items=collect_borderless,
        has_summary_ctx=has_summary_ctx,
        acc=acc,
    )
    _extract_plain_text_signals(
        content,
        collect_inline_items=collect_borderless,
        has_summary_ctx=has_summary_ctx,
        acc=acc,
    )

    return _ExtractedPDFSignals(
        pairs=acc.pairs,
        total_track_items=acc.total_track,
        taxable_track_items=acc.taxable_track,
    )


def _select_best_reconciled_items(
    signals: _ExtractedPDFSignals,
    *,
    reported_item_total: float | None,
    charges: BillCharges,
    discounts: BillDiscounts,
    total_paid: float,
) -> list[BillItem]:
    """Resolve unit-vs-line pricing and choose pre-tax vs post-tax item track cleanly."""
    total_items = reconcile_item_prices(
        signals.total_track_items,
        reported_item_total=reported_item_total,
    )
    taxable_items = reconcile_item_prices(
        signals.taxable_track_items,
        reported_item_total=reported_item_total,
    )
    if not total_items:
        return []
    if signals.total_track_items == signals.taxable_track_items:
        return total_items

    def _residual(items: list[BillItem]) -> float:
        subtotal = round_currency(sum(item.line_total for item in items))
        expected = round_currency(
            subtotal + charges.total_charges - discounts.upfront_discount
        )
        return abs(expected - total_paid)

    if _residual(taxable_items) + 0.01 < _residual(total_items):
        return taxable_items
    return total_items


def _extract_generic_merchant_name(
    pairs: list[tuple[str, str]],
    lines: list[str],
    filename: str | None,
) -> str:
    """Resolve vendor/merchant name from generic PDF invoice headers or metadata."""
    for label, value in pairs:
        low = label.lower()
        if any(
            k in low
            for k in (
                "sold by",
                "billed by",
                "issued by",
                "invoice from",
                "ordered from",
                "merchant",
                "vendor",
                "seller",
                "restaurant",
                "store name",
                "company",
            )
        ):
            cleaned = clean_text(value)
            if (
                cleaned
                and not _GENERIC_INVOICE_HEADING_RE.match(cleaned)
                and not NON_ITEM_LABEL_RE.search(cleaned)
            ):
                return cleaned[:240]

    for line in lines[:15]:
        vendor_match = _GENERIC_VENDOR_LINE_RE.match(line)
        if vendor_match:
            candidate = clean_text(vendor_match.group("name"))
            if candidate and not _GENERIC_INVOICE_HEADING_RE.match(candidate):
                return candidate[:240]

    for line in lines[:10]:
        cleaned = clean_text(line)
        if (
            cleaned
            and 2 <= len(cleaned) <= 90
            and not _GENERIC_INVOICE_HEADING_RE.match(cleaned)
            and not _DATE_OR_CODE_LINE_RE.match(cleaned)
            and not NON_ITEM_LABEL_RE.search(cleaned)
            and "₹" not in cleaned
            and not re.match(r"^[\d\s\-/.,]+$", cleaned)
            and re.search(r"[A-Za-z]{2,}", cleaned)
        ):
            return cleaned[:240]

    if filename:
        stem = Path(sanitize_pdf_filename(filename)).stem
        readable = clean_text(re.sub(r"[_\-]+", " ", stem)).title()
        if readable and readable.lower() not in {"invoice", "receipt", "bill", "uploaded invoice"}:
            return readable[:240]

    return "PDF Invoice"


def _default_category_for_service(service: str) -> str | None:
    if service == ServiceName.ZOMATO.value:
        return "food"
    if service == ServiceName.BLINKIT.value:
        return "groceries"
    if service == ServiceName.UBER.value:
        return "ride_fare"
    if service == ServiceName.DISTRICT.value:
        return "events"
    return None


def _resolve_split_blinkit_total(
    *,
    content: ExtractedPDFContent,
    signals: _ExtractedPDFSignals,
    items: list[BillItem],
    charges: BillCharges,
    discounts: BillDiscounts,
    current_total: float,
) -> float:
    """Reconcile multi-invoice Blinkit GST PDFs (goods invoice + service fee invoice)."""
    expected = round_currency(
        sum(item.line_total for item in items)
        + charges.total_charges
        - discounts.upfront_discount
    )
    if expected <= 0.0 or abs(expected - current_total) <= DEFAULT_VALIDATION_TOLERANCE:
        return current_total
    if content.page_count < 2:
        return current_total

    has_combined_grand_total = any(
        any(k in label.lower() for k in ("grand total", "total paid", "amount paid", "net payable"))
        for label, _ in signals.pairs
    )
    if has_combined_grand_total:
        return current_total

    page_totals: list[float] = []
    for page_idx, page_text in enumerate(content.pages_text):
        candidates: list[tuple[int, float]] = []

        def _consider_total_pair(raw_label: str, raw_value: str) -> None:
            low = clean_text(raw_label).strip(":-–— ").lower()
            amt = parse_inr_amount(raw_value, allow_bare_number=True)
            if amt is None or amt <= 0:
                return
            if any(k in low for k in ("total invoice value", "invoice total")):
                candidates.append((4, amt))
            elif any(
                k in low
                for k in ("invoice value", "total payable", "amount payable", "bill total", "order total", "total amount")
            ):
                candidates.append((3, amt))
            elif low == "total" or low.startswith("total (") or re.match(r"^total\s+\d+$", low):
                candidates.append((2, amt))

        if page_idx < len(content.pages_tables):
            for table in content.pages_tables[page_idx]:
                for row in table:
                    non_empty = [c for c in row if c]
                    if len(non_empty) >= 2:
                        label_candidates = [c for c in non_empty[:-1] if re.search(r"[A-Za-z]", c)]
                        if label_candidates:
                            _consider_total_pair(label_candidates[0], non_empty[-1])

        for raw_line in page_text.splitlines():
            cleaned_line = clean_text(raw_line)
            if not cleaned_line:
                continue
            spaced = _SPACED_CURRENCY_PAIR_RE.match(cleaned_line)
            colon = _COLON_PAIR_RE.match(cleaned_line) if not spaced else None
            match = spaced or colon
            if match:
                _consider_total_pair(match.group("label"), match.group("value"))

        if candidates:
            best_prio = max(prio for prio, _ in candidates)
            for prio, val in reversed(candidates):
                if prio == best_prio:
                    page_totals.append(val)
                    break

    if len(page_totals) >= 2:
        combined = round_currency(sum(page_totals))
        if abs(expected - combined) <= DEFAULT_VALIDATION_TOLERANCE:
            return combined
    return current_total


class PDFBillParser(BaseEmailParser):
    """PDF invoice and receipt parser routing across Wave 1 services + generic fallback."""

    service_name: str = ServiceName.OTHER.value
    vertical: str = Vertical.OTHER.value
    parser_version: str = "1.2.0"

    async def can_parse(self, sender: str, subject: str) -> bool:
        """Accept PDF payloads generically when invoked directly."""
        return True

    async def parse(
        self,
        html_content: str,
        subject: str,
        received_at: datetime,
    ) -> Bill | None:
        """Parse extracted plain text directly via BaseEmailParser compatibility signature."""
        if not html_content or not html_content.strip():
            return None
        normalized = _normalize_pdf_text(html_content, collapse_spaces=True)
        layout = _normalize_pdf_text(html_content, collapse_spaces=False)
        synthetic_content = ExtractedPDFContent(
            page_count=1,
            pages_text=(normalized,),
            pages_layout_text=(layout,),
            tables=(),
            raw_text=normalized,
            layout_text=layout,
            sha256=hashlib.sha256(html_content.encode("utf-8")).hexdigest(),
            extraction_method="pdfplumber",
        )
        result = self.parse_extracted_content(
            synthetic_content,
            filename=subject or None,
            received_at=received_at,
        )
        return result.bill

    def parse_extracted_content(
        self,
        content: ExtractedPDFContent,
        *,
        filename: str | None = None,
        received_at: datetime | None = None,
        service_hint: str | None = None,
        force_service: bool = False,
        source_email_id: str | None = None,
    ) -> ParsedPDFResult:
        """Parse ExtractedPDFContent into a service-specific or generic Bill + diagnostics."""
        safe_filename = sanitize_pdf_filename(filename) if filename else None
        effective_received_at = ensure_utc(received_at or utc_now())

        if force_service and service_hint:
            detected_service = service_hint.strip().lower()
            detected_vertical = (
                infer_vertical_for_service(detected_service) or Vertical.OTHER.value
            )
        else:
            detected_service, detected_vertical = identify_service_from_pdf(
                content,
                filename=safe_filename,
                service_hint=service_hint,
            )

        lines = [clean_text(line) for line in content.raw_text.splitlines() if clean_text(line)]
        body_text = "\n".join(lines)
        title_hint = safe_filename or ""
        default_category = _default_category_for_service(detected_service)
        signals = _extract_pdf_signals(
            content,
            service=detected_service,
            default_category=default_category,
        )

        bill = self._build_service_bill(
            service=detected_service,
            vertical=detected_vertical,
            content=content,
            lines=lines,
            body_text=body_text,
            signals=signals,
            title_hint=title_hint,
            safe_filename=safe_filename,
            received_at=effective_received_at,
            source_email_id=source_email_id,
        )

        warnings: list[str] = []
        if content.extraction_method == "pypdf2_fallback":
            warnings.append("Extracted text using PyPDF2 fallback; verify column alignment.")
        if bill is not None:
            if bill.detail_level == DetailLevel.PARSED_NEEDS_CHECK:
                warnings.append(
                    "Extracted items and charges do not match total_paid within ₹1.00; please review."
                )
            elif bill.detail_level == DetailLevel.TOTALS_ONLY:
                warnings.append(
                    "Only summary total was detected in PDF; no itemized lines or charges were extracted."
                )
            if not bill.order_ref:
                warnings.append(
                    "No order or invoice ID detected; deduplication falls back to file SHA-256."
                )

        return ParsedPDFResult(
            bill=bill,
            detected_service=detected_service,
            detected_vertical=detected_vertical,
            page_count=content.page_count,
            sha256=content.sha256,
            extraction_method=content.extraction_method,
            warnings=warnings,
        )

    def _build_service_bill(
        self,
        *,
        service: str,
        vertical: str,
        content: ExtractedPDFContent,
        lines: list[str],
        body_text: str,
        signals: _ExtractedPDFSignals,
        title_hint: str,
        safe_filename: str | None,
        received_at: datetime,
        source_email_id: str | None,
    ) -> Bill | None:
        base_pdf_meta: dict[str, Any] = {
            "pdf_filename": safe_filename,
            "pdf_sha256": content.sha256,
            "pdf_page_count": content.page_count,
            "pdf_extraction_method": content.extraction_method,
        }
        empty_soup = build_soup("")
        payment_method = extract_payment_method(body_text, signals.pairs)

        if service == ServiceName.UBER.value:
            vehicle_type = _detect_vehicle_type(body_text, title_hint, lines)
            order_ref = extract_order_ref(body_text, _UBER_TRIP_REF_PATTERNS)
            order_date, has_order_time = extract_datetime_with_precision(
                body_text,
                fallback=received_at,
                label_hints=("trip date", "ride date", "invoice date", "date", "issued on"),
            )
            route = _extract_route_details(signals.pairs, lines, body_text)
            items, charges, discounts, total_paid = extract_uber_financials(
                signals.pairs,
                body_text,
                vehicle_type,
            )
            if total_paid is None:
                return None
            if not items and charges.total_charges == 0.0 and total_paid == 0.0:
                return None
            metadata = {
                **base_pdf_meta,
                "order_date_has_time": has_order_time,
                "trip_id": order_ref,
                "vehicle_type": vehicle_type,
                "pickup": route["pickup"],
                "drop": route["drop"],
                "pickup_time": route["pickup_time"],
                "drop_time": route["drop_time"],
                "distance_km": route["distance_km"],
                "duration_minutes": route["duration_minutes"],
                "license_plate": route["license_plate"],
                "driver_name": route["driver_name"],
                "driver_rating": route["driver_rating"],
            }
            return self._finalize_pdf_bill(
                service=service,
                vertical=vertical,
                merchant_name=vehicle_type,
                order_date=order_date,
                total_paid=total_paid,
                order_ref=order_ref,
                items=items,
                charges=charges,
                discounts=discounts,
                payment_method=payment_method,
                metadata=metadata,
                safe_filename=safe_filename,
                sha256=content.sha256,
                source_email_id=source_email_id,
            )

        financials = extract_retail_financials(signals.pairs, body_text)
        if financials.total_paid is None:
            return None

        items = _select_best_reconciled_items(
            signals,
            reported_item_total=financials.reported_item_total,
            charges=financials.charges,
            discounts=financials.discounts,
            total_paid=financials.total_paid,
        )

        if service == ServiceName.DISTRICT.value:
            details = _extract_event_details(empty_soup, signals.pairs, body_text, title_hint)
            event_type = details["event_type"] or "events"
            if items:
                items = categorize_district_items(items, event_type)
            else:
                items = extract_district_labeled_items(signals.pairs, event_type)
            if not items and financials.total_paid == 0.0:
                return None
            merchant_name = details["event_name"] or details["venue"] or "District Booking"
            district_order_id, booking_id = extract_district_identifiers(
                body_text, title_hint, (safe_filename,)
            )
            order_ref = (
                booking_id
                or extract_order_ref(body_text, _DISTRICT_BOOKING_REF_PATTERNS)
                or district_order_id
            )
            order_date, has_order_time = extract_datetime_with_precision(
                body_text,
                fallback=received_at,
                label_hints=("booked on", "booking date", "invoice date", "order date", "date"),
            )
            ticket_count = sum(
                item.quantity for item in items if item.category != "food_and_beverage"
            )
            is_partial_charges = bool(
                not items
                and (
                    "charges invoice" in safe_filename.lower()
                    or "ticketnew" in safe_filename.lower()
                    or financials.charges.convenience_fee > 0
                )
            )
            metadata = {
                **base_pdf_meta,
                "order_date_has_time": has_order_time,
                "booking_id": booking_id or order_ref,
                "district_order_id": district_order_id,
                "is_partial_charges_invoice": is_partial_charges or None,
                "event_name": details["event_name"],
                "venue": details["venue"],
                "event_type": event_type,
                "event_date": details["event_date"],
                "seats": details["seats"],
                "screen": details["screen"],
                "ticket_count": ticket_count if ticket_count > 0 else None,
                "inclusive_tax_breakup": financials.inclusive_tax_breakup,
            }
        elif service == ServiceName.ZOMATO.value:
            if not items and financials.total_paid == 0.0:
                return None
            merchant_name = _extract_restaurant_name(empty_soup, signals.pairs, lines, title_hint)
            order_ref = extract_order_ref(body_text, _ZOMATO_ORDER_REF_PATTERNS)
            order_date, has_order_time = extract_datetime_with_precision(
                body_text,
                fallback=received_at,
                label_hints=("ordered on", "order time", "order date", "invoice date", "delivered on", "date"),
            )
            restaurant_address: str | None = None
            delivery_address: str | None = None
            for label, value in signals.pairs:
                low = label.lower()
                if "restaurant address" in low or "outlet address" in low:
                    restaurant_address = clean_text(value)[:240]
                elif "delivered to" in low or "delivery address" in low:
                    delivery_address = clean_text(value)[:240]
            metadata = {
                **base_pdf_meta,
                "order_date_has_time": has_order_time,
                "restaurant_address": restaurant_address,
                "delivery_address": delivery_address,
                "item_total_reported": financials.reported_item_total,
                "savings_callout": financials.savings_callout,
                "inclusive_tax_breakup": financials.inclusive_tax_breakup,
            }
        elif service == ServiceName.BLINKIT.value:
            if not items and financials.total_paid == 0.0:
                return None
            total_paid = _resolve_split_blinkit_total(
                content=content,
                signals=signals,
                items=items,
                charges=financials.charges,
                discounts=financials.discounts,
                current_total=financials.total_paid,
            )
            merchant_name = _extract_store_name(signals.pairs)
            order_ref = extract_order_ref(body_text, _BLINKIT_ORDER_REF_PATTERNS)
            order_date, has_order_time = extract_datetime_with_precision(
                body_text,
                fallback=received_at,
                label_hints=("order date", "ordered on", "invoice date", "delivered on", "date"),
            )
            delivery_address = None
            for label, value in signals.pairs:
                low = label.lower()
                if "delivered to" in low or "delivery address" in low:
                    delivery_address = clean_text(value)[:240]
                    break
            metadata = {
                **base_pdf_meta,
                "order_date_has_time": has_order_time,
                "store_name": merchant_name if merchant_name != "Blinkit" else None,
                "delivery_address": delivery_address,
                "item_total_reported": financials.reported_item_total,
                "mrp_savings": financials.savings_callout,
                "inclusive_tax_breakup": financials.inclusive_tax_breakup,
            }
            return self._finalize_pdf_bill(
                service=service,
                vertical=vertical,
                merchant_name=merchant_name,
                order_date=order_date,
                total_paid=total_paid,
                order_ref=order_ref,
                items=items,
                charges=financials.charges,
                discounts=financials.discounts,
                payment_method=payment_method,
                metadata=metadata,
                safe_filename=safe_filename,
                sha256=content.sha256,
                source_email_id=source_email_id,
            )
        else:
            if not items and financials.total_paid == 0.0:
                return None
            merchant_name = _extract_generic_merchant_name(signals.pairs, lines, safe_filename)
            order_ref = extract_order_ref(body_text)
            order_date, has_order_time = extract_datetime_with_precision(
                body_text,
                fallback=received_at,
                label_hints=("invoice date", "order date", "bill date", "date", "issued on"),
            )
            metadata = {
                **base_pdf_meta,
                "order_date_has_time": has_order_time,
                "item_total_reported": financials.reported_item_total,
                "savings_callout": financials.savings_callout,
                "inclusive_tax_breakup": financials.inclusive_tax_breakup,
            }

        return self._finalize_pdf_bill(
            service=service,
            vertical=vertical,
            merchant_name=merchant_name,
            order_date=order_date,
            total_paid=financials.total_paid,
            order_ref=order_ref,
            items=items,
            charges=financials.charges,
            discounts=financials.discounts,
            payment_method=payment_method,
            metadata=metadata,
            safe_filename=safe_filename,
            sha256=content.sha256,
            source_email_id=source_email_id,
        )

    def _finalize_pdf_bill(
        self,
        *,
        service: str,
        vertical: str,
        merchant_name: str,
        order_date: datetime,
        total_paid: float,
        order_ref: str | None,
        items: list[BillItem],
        charges: BillCharges,
        discounts: BillDiscounts,
        payment_method: str | None,
        metadata: dict[str, Any],
        safe_filename: str | None,
        sha256: str,
        source_email_id: str | None,
        tolerance: float = DEFAULT_VALIDATION_TOLERANCE,
    ) -> Bill:
        """Assemble a validated PDF Bill document with canonical source attribution."""
        cleaned_meta = {k: v for k, v in metadata.items() if v is not None}
        bill = Bill(
            source_service=service,
            vertical=vertical,
            order_ref=order_ref[:128] if order_ref else None,
            merchant_name=(clean_text(merchant_name) or "PDF Invoice")[:240],
            order_date=ensure_utc(order_date),
            items=items,
            charges=charges,
            discounts=discounts,
            total_paid=round_currency(total_paid),
            currency="INR",
            payment_method=payment_method[:120] if payment_method else None,
            detail_level=DetailLevel.TOTALS_ONLY,
            source_type=SourceType.PDF,
            source_email_id=source_email_id,
            source_file_path=safe_filename[:512] if safe_filename else None,
            raw_content_ref=f"pdf:sha256:{sha256}",
            metadata=cleaned_meta,
            parser_version=f"pdf:{self.parser_version}",
        )
        bill.detail_level = self.determine_detail_level(bill, tolerance=tolerance)
        return bill


async def parse_pdf_bytes(
    pdf_bytes: bytes,
    *,
    filename: str | None = None,
    received_at: datetime | None = None,
    service_hint: str | None = None,
    force_service: bool = False,
    source_email_id: str | None = None,
    raise_on_empty_bill: bool = False,
) -> ParsedPDFResult:
    """Extract text/tables from raw PDF bytes and return ParsedPDFResult."""
    content = await extract_pdf_content_async(pdf_bytes)
    parser = PDFBillParser()
    result = parser.parse_extracted_content(
        content,
        filename=filename,
        received_at=received_at,
        service_hint=service_hint,
        force_service=force_service,
        source_email_id=source_email_id,
    )
    if result.bill is None and raise_on_empty_bill:
        raise PDFNoBillDataError(
            "Could not detect a payable total or recognizable bill data in the uploaded PDF."
        )
    return result


async def parse_pdf_file(
    file_path: str | Path,
    *,
    received_at: datetime | None = None,
    service_hint: str | None = None,
    force_service: bool = False,
) -> ParsedPDFResult:
    """Read a PDF file from disk and parse it into a Bill + diagnostics."""
    path = Path(file_path)
    data = await asyncio.to_thread(path.read_bytes)
    return await parse_pdf_bytes(
        data,
        filename=path.name,
        received_at=received_at,
        service_hint=service_hint,
        force_service=force_service,
    )
