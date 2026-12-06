"""PDF naming, deduplicated MongoDB persistence, and multi-PDF link resolution."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import re
from typing import Literal

from pymongo.errors import DuplicateKeyError

from app.models.bill import Bill, BillSourcePDF
from app.models.processed_email import EmailAttachmentMeta, ProcessedEmail
from app.models.stored_pdf import StoredPDF

_TOKEN_CLEAN_RE = re.compile(r"[^A-Za-z0-9]+")
_PDF_REF_SHA_RE = re.compile(r"^pdf:sha256:([a-fA-F0-9]{64})$")


@dataclass(frozen=True, slots=True)
class PDFStorageCandidate:
    """Single PDF blob/metadata entry attached to a parsed Bill."""

    original_filename: str | None
    pdf_bytes: bytes | None
    sha256: str
    size_bytes: int
    source_kind: Literal["attachment", "email_link", "upload"] = "attachment"
    source_url: str | None = None
    is_primary: bool = False


def _slug_part(raw: str | None, *, max_len: int = 40) -> str:
    """Convert display text into safe Title_Underscore filename segments."""
    if not raw:
        return ""
    tokens = [tok for tok in _TOKEN_CLEAN_RE.split(raw.strip()) if tok]
    if not tokens:
        return ""
    joined = "_".join(tokens)
    return joined[:max_len].strip("_")


def classify_pdf_role(
    original_filename: str | None,
    *,
    service: str,
    source_kind: Literal["attachment", "email_link", "upload"] = "attachment",
) -> tuple[str, str]:
    """Return ``(human_label, filename_role_slug)`` for a PDF document."""
    low = (original_filename or "").strip().lower()
    svc = (service or "other").strip().lower()

    if svc == "zomato":
        if "order_id" in low or ("summary" in low and "invoice" not in low):
            return "Order Summary Receipt", "Order_Summary"
        if "user_charge" in low:
            return "Platform Fee Invoice", "Platform_Fee_Invoice"
        if "order_invoice" in low or "tax" in low or "invoice" in low:
            return "Restaurant Tax Invoice", "Restaurant_Invoice"
        return "Zomato Receipt", "Receipt"

    if svc == "blinkit":
        if source_kind == "email_link" or "merged" in low or "retailforwardorder" in low:
            return "Order Tax Invoice", "Tax_Invoice"
        return "Blinkit Invoice", "Invoice"

    if svc == "uber":
        return "Trip Receipt PDF", "Trip_Receipt"

    if svc == "district":
        if (
            "bill-summary" in low
            or "bill_summary" in low
            or "order summary" in low
            or ("summary" in low and "invoice" not in low)
        ):
            return "Booking Bill Summary", "Bill_Summary"
        if "charges" in low or "ticketnew" in low or "invoice" in low:
            return "Booking Charges Invoice", "Charges_Invoice"
        return "Booking Invoice PDF", "Booking_Invoice"

    return "PDF Invoice", "Invoice"


def format_proper_pdf_filename(
    *,
    original_filename: str | None,
    service: str,
    merchant_name: str | None,
    order_ref: str | None,
    sha256: str,
    source_kind: Literal["attachment", "email_link", "upload"] = "attachment",
) -> tuple[str, str]:
    """Build ``(proper_filename, human_label)`` for storing and downloading a Bill's PDF."""
    label, role_slug = classify_pdf_role(
        original_filename,
        service=service,
        source_kind=source_kind,
    )
    svc_part = _slug_part(service.replace("_", " ").title(), max_len=24) or "Bill"
    merch_slug = _slug_part(merchant_name, max_len=36)
    if merch_slug.lower() in {
        svc_part.lower(),
        f"{svc_part.lower()}_order",
        "zomato_order",
        "pdf_invoice",
        "tax_invoice",
        "uber_trip",
    }:
        merch_slug = ""
    elif merch_slug.lower().startswith(f"{svc_part.lower()}_"):
        merch_slug = merch_slug[len(svc_part) + 1 :].strip("_")

    ref_slug = _slug_part(order_ref, max_len=32)
    if not ref_slug and sha256:
        ref_slug = sha256[:8]

    parts = [svc_part]
    if merch_slug:
        parts.append(merch_slug)
    parts.append(role_slug)
    if ref_slug:
        parts.append(ref_slug)

    stem = "_".join(part for part in parts if part)[:128].strip("_") or "invoice"
    return f"{stem}.pdf", label


async def store_pdf_blob(
    *,
    pdf_bytes: bytes,
    sha256: str | None = None,
    filename: str,
    original_filename: str | None = None,
    source_service: str | None = None,
    source_url: str | None = None,
) -> StoredPDF:
    """Persist PDF binary bytes in MongoDB deduplicated by SHA-256."""
    digest = (sha256 or hashlib.sha256(pdf_bytes).hexdigest()).strip().lower()
    existing = await StoredPDF.find_one(StoredPDF.sha256 == digest)
    if existing is not None:
        changed = False
        if filename and existing.filename != filename:
            existing.filename = filename[:255]
            changed = True
        if original_filename and not existing.original_filename:
            existing.original_filename = original_filename[:255]
            changed = True
        if source_url and not existing.source_url:
            existing.source_url = source_url[:2048]
            changed = True
        if source_service and not existing.source_service:
            existing.source_service = source_service[:64]
            changed = True
        if changed:
            await existing.save()
        return existing

    doc = StoredPDF(
        sha256=digest,
        filename=filename[:255],
        original_filename=original_filename[:255] if original_filename else None,
        mime_type="application/pdf",
        size_bytes=len(pdf_bytes),
        content=pdf_bytes,
        source_service=source_service[:64] if source_service else None,
        source_url=source_url[:2048] if source_url else None,
    )
    try:
        await doc.insert()
        return doc
    except DuplicateKeyError:
        concurrent = await StoredPDF.find_one(StoredPDF.sha256 == digest)
        if concurrent is not None:
            return concurrent
        raise


def _pdf_sort_key(item: BillSourcePDF) -> tuple[int, int, str]:
    """Order primary receipt first, followed by summary/tax/fee invoices."""
    role_priority = 2
    low_label = item.label.lower()
    if "summary" in low_label or item.source_kind == "email_link":
        role_priority = 0
    elif "restaurant" in low_label or "tax" in low_label or "trip" in low_label:
        role_priority = 1
    elif "platform" in low_label:
        role_priority = 3
    return (0 if item.is_primary else 1, role_priority, item.filename.lower())


async def persist_bill_source_pdfs(
    bill: Bill,
    candidates: list[PDFStorageCandidate],
) -> None:
    """Store binary PDFs cleanly in MongoDB and attach normalized `source_pdfs` to the Bill."""
    if not candidates:
        return

    built: list[BillSourcePDF] = []
    by_sha: dict[str, BillSourcePDF] = {}
    for cand in candidates:
        proper_name, label = format_proper_pdf_filename(
            original_filename=cand.original_filename,
            service=bill.source_service,
            merchant_name=bill.merchant_name,
            order_ref=bill.order_ref,
            sha256=cand.sha256,
            source_kind=cand.source_kind,
        )
        size_val = cand.size_bytes or (len(cand.pdf_bytes) if cand.pdf_bytes else 0)
        if cand.pdf_bytes:
            await store_pdf_blob(
                pdf_bytes=cand.pdf_bytes,
                sha256=cand.sha256,
                filename=proper_name,
                original_filename=cand.original_filename,
                source_service=bill.source_service,
                source_url=cand.source_url,
            )

        entry = BillSourcePDF(
            sha256=cand.sha256.lower(),
            filename=proper_name,
            label=label,
            original_filename=cand.original_filename[:255] if cand.original_filename else None,
            size_bytes=max(0, size_val),
            source_kind=cand.source_kind,
            source_url=cand.source_url[:2048] if cand.source_url else None,
            is_primary=cand.is_primary,
        )
        prev = by_sha.get(entry.sha256)
        if prev is None or (entry.is_primary and not prev.is_primary):
            by_sha[entry.sha256] = entry

    built = sorted(by_sha.values(), key=_pdf_sort_key)
    bill.source_pdfs = built

    primary = next((item for item in built if item.is_primary), built[0])
    if not bill.source_file_path:
        bill.source_file_path = (primary.original_filename or primary.filename)[:512]
    bill.metadata["pdf_filename"] = primary.filename[:255]
    if primary.original_filename:
        bill.metadata["pdf_original_filename"] = primary.original_filename[:255]


def extract_sha256_from_raw_ref(raw_content_ref: str | None) -> str | None:
    """Return 64-char SHA-256 hex if raw_content_ref uses the `pdf:sha256:` scheme."""
    if not raw_content_ref:
        return None
    match = _PDF_REF_SHA_RE.match(raw_content_ref.strip())
    return match.group(1).lower() if match else None


async def build_legacy_source_pdfs(bill: Bill) -> list[BillSourcePDF]:
    """Synthesize proper BillSourcePDF metadata for bills synced before multi-PDF DB storage."""
    if bill.source_pdfs:
        return list(bill.source_pdfs)

    primary_sha = extract_sha256_from_raw_ref(bill.raw_content_ref) or (
        str(bill.metadata.get("pdf_sha256") or "").strip().lower() or None
    )
    entries_by_sha: dict[str, BillSourcePDF] = {}

    if bill.source_email_id:
        pe = await ProcessedEmail.find_one(ProcessedEmail.gmail_message_id == bill.source_email_id)
        if pe is not None:
            pdf_atts: list[EmailAttachmentMeta] = [
                att for att in pe.attachments if att.is_pdf and att.sha256
            ]
            for att in pdf_atts:
                sha = (att.sha256 or "").lower()
                is_primary = bool(primary_sha and sha == primary_sha)
                proper_name, label = format_proper_pdf_filename(
                    original_filename=att.filename,
                    service=bill.source_service,
                    merchant_name=bill.merchant_name,
                    order_ref=bill.order_ref,
                    sha256=sha,
                    source_kind="attachment",
                )
                entries_by_sha[sha] = BillSourcePDF(
                    sha256=sha,
                    filename=proper_name,
                    label=label,
                    original_filename=att.filename,
                    size_bytes=att.size_bytes,
                    source_kind="attachment",
                    is_primary=is_primary,
                )

            if pe.fetched_pdf_sha256 and pe.fetched_pdf_sha256.lower() not in entries_by_sha:
                sha = pe.fetched_pdf_sha256.lower()
                stored = await StoredPDF.find_one(StoredPDF.sha256 == sha)
                if stored is not None:
                    proper_name, label = format_proper_pdf_filename(
                        original_filename=bill.source_file_path or stored.filename,
                        service=bill.source_service,
                        merchant_name=bill.merchant_name,
                        order_ref=bill.order_ref,
                        sha256=sha,
                        source_kind="email_link",
                    )
                    entries_by_sha[sha] = BillSourcePDF(
                        sha256=sha,
                        filename=proper_name,
                        label=label,
                        original_filename=stored.original_filename or bill.source_file_path,
                        size_bytes=stored.size_bytes,
                        source_kind="email_link",
                        source_url=pe.invoice_link_url,
                        is_primary=bool(primary_sha and sha == primary_sha),
                    )

    if primary_sha and primary_sha not in entries_by_sha:
        stored = await StoredPDF.find_one(StoredPDF.sha256 == primary_sha)
        if stored is not None:
            link_url = (
                str(bill.metadata.get("invoice_link_url"))
                if bill.metadata.get("invoice_link_url")
                else None
            )
            kind: Literal["attachment", "email_link", "upload"] = (
                "email_link"
                if bill.metadata.get("invoice_source") == "email_link"
                else ("upload" if not bill.source_email_id else "attachment")
            )
            proper_name, label = format_proper_pdf_filename(
                original_filename=bill.source_file_path or stored.original_filename or stored.filename,
                service=bill.source_service,
                merchant_name=bill.merchant_name,
                order_ref=bill.order_ref,
                sha256=primary_sha,
                source_kind=kind,
            )
            entries_by_sha[primary_sha] = BillSourcePDF(
                sha256=primary_sha,
                filename=proper_name,
                label=label,
                original_filename=bill.source_file_path or stored.original_filename,
                size_bytes=stored.size_bytes,
                source_kind=kind,
                source_url=link_url,
                is_primary=True,
            )

    return sorted(entries_by_sha.values(), key=_pdf_sort_key)
