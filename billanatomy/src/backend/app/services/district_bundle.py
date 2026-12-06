"""Multi-email booking correlation & PDF aggregation for District (Events) orders."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
from typing import Any

from googleapiclient.discovery import Resource

from app.config import Settings
from app.models.bill import Bill
from app.models.common import ensure_utc, round_currency
from app.models.enums import DetailLevel, ProcessedEmailStatus, ServiceName, SourceType
from app.models.processed_email import ProcessedEmail
from app.models.stored_pdf import StoredPDF
from app.parsers.base import BaseEmailParser, DEFAULT_VALIDATION_TOLERANCE
from app.parsers.district import DistrictEmailParser, extract_district_identifiers
from app.parsers.pdf_parser import PDFBillParser, PDFParserError, parse_pdf_bytes
from app.services.bill_service import parse_object_id
from app.services.gmail import ExtractedAttachment, fetch_gmail_attachment_bytes

logger = logging.getLogger(__name__)

_BUNDLE_TIME_WINDOW_SECONDS = 300  # +-5 minutes around District booking timestamp


def _extract_email_ids_hint(doc: ProcessedEmail) -> tuple[str | None, str | None]:
    """Extract (district_order_id, booking_id) from a ProcessedEmail record."""
    body = doc.raw_text or doc.raw_html or ""
    fnames = [att.filename for att in doc.attachments if att.filename]
    return extract_district_identifiers(body, doc.subject, fnames)


async def find_district_bundle_siblings(
    *,
    gmail_message_id: str,
    received_at: datetime,
    district_order_id: str | None,
    booking_id: str | None,
) -> list[ProcessedEmail]:
    """Find companion District emails from the same booking via order/booking ID or +-5m timestamp window."""
    anchor_dt = ensure_utc(received_at)
    district_docs = await ProcessedEmail.find(
        {"service_detected": ServiceName.DISTRICT.value}
    ).to_list()

    siblings: list[ProcessedEmail] = []
    for doc in district_docs:
        if doc.gmail_message_id == gmail_message_id:
            continue
        dt_diff = abs((ensure_utc(doc.received_at) - anchor_dt).total_seconds())
        if dt_diff <= _BUNDLE_TIME_WINDOW_SECONDS:
            siblings.append(doc)
            continue

        sib_order_id, sib_booking_id = _extract_email_ids_hint(doc)
        if district_order_id and sib_order_id and sib_order_id == district_order_id:
            siblings.append(doc)
            continue
        if booking_id and sib_booking_id and sib_booking_id.upper() == booking_id.upper():
            siblings.append(doc)

    siblings.sort(key=lambda d: (ensure_utc(d.received_at), d.gmail_message_id))
    return siblings


async def gather_district_bundle_pdfs(
    siblings: list[ProcessedEmail],
    current_attachments: list[ExtractedAttachment],
    *,
    gmail_client: Resource | None,
    settings: Settings | None,
    download_pdfs: bool,
) -> list[ExtractedAttachment]:
    """Collect PDF binary attachments across all District bundle emails (cache + Gmail fallback)."""
    by_sha: dict[str, ExtractedAttachment] = {}
    ordered: list[ExtractedAttachment] = []

    for att in current_attachments:
        if not att.is_pdf or not att.data:
            continue
        key = (att.sha256 or "").strip().lower() or att.filename
        if key not in by_sha:
            by_sha[key] = att
            ordered.append(att)

    for sib in siblings:
        for meta in sib.attachments:
            if not meta.is_pdf:
                continue
            sha = (meta.sha256 or "").strip().lower()
            if sha and sha in by_sha:
                continue

            pdf_bytes: bytes | None = None
            if sha:
                stored = await StoredPDF.find_one(StoredPDF.sha256 == sha)
                if stored is not None and stored.content:
                    pdf_bytes = bytes(stored.content)

            if pdf_bytes is None and download_pdfs and gmail_client is not None and meta.attachment_id:
                try:
                    pdf_bytes = await fetch_gmail_attachment_bytes(
                        sib.gmail_message_id,
                        meta.attachment_id,
                        service=gmail_client,
                        settings=settings,
                    )
                except Exception as exc:
                    logger.warning(
                        "Failed fetching sibling District PDF '%s' from %s: %s",
                        meta.filename,
                        sib.gmail_message_id,
                        exc,
                    )

            if not pdf_bytes:
                continue

            ext_att = ExtractedAttachment(
                attachment_id=meta.attachment_id,
                filename=meta.filename,
                mime_type=meta.mime_type,
                size_bytes=len(pdf_bytes),
                is_pdf=True,
                data=pdf_bytes,
                sha256=sha or None,
            )
            key = sha or f"{sib.gmail_message_id}:{meta.filename}"
            if key not in by_sha:
                by_sha[key] = ext_att
                ordered.append(ext_att)

    return ordered


def _rank_district_bill_candidate(bill: Bill) -> tuple[int, int, int, int, float]:
    """Prefer full itemized booking bills (non-partial) over partial Charges Invoices."""
    is_partial = 1 if bill.metadata.get("is_partial_charges_invoice") else 0
    is_html_ticket = 1 if bill.source_type == SourceType.EMAIL else 0
    detail_rank = {
        DetailLevel.TOTALS_ONLY: 1,
        DetailLevel.PARSED_NEEDS_CHECK: 2,
        DetailLevel.FULL: 3,
    }.get(bill.detail_level, 0)
    return (
        0 if is_partial else 1,
        1 if bill.items else 0,
        detail_rank,
        is_html_ticket,
        round_currency(bill.total_paid),
    )


async def build_merged_district_bill(
    *,
    gmail_message_id: str,
    sender: str,
    subject: str,
    received_at: datetime,
    html_content: str | None,
    text_content: str | None,
    siblings: list[ProcessedEmail],
    bundle_pdfs: list[ExtractedAttachment],
) -> tuple[Bill | None, str | None, str | None]:
    """Parse & merge District ticket confirmation, bill summary PDF, and charges invoice PDF.

    Returns ``(merged_bill, canonical_gmail_message_id, parse_error)``.
    """
    html_parser = DistrictEmailParser()
    html_candidates: list[tuple[str, Bill]] = []

    email_sources: list[tuple[str, str, str, datetime, str | None, str | None]] = [
        (gmail_message_id, sender, subject, received_at, html_content, text_content)
    ]
    for sib in siblings:
        if sib.raw_html or sib.raw_text:
            email_sources.append(
                (sib.gmail_message_id, sib.sender, sib.subject, sib.received_at, sib.raw_html, sib.raw_text)
            )

    for src_msg_id, src_sender, src_subject, src_dt, src_html, src_text in email_sources:
        body = src_html or src_text
        if not body:
            continue
        if not await html_parser.can_parse(src_sender, src_subject):
            continue
        parsed_html = await html_parser.parse(body, src_subject, src_dt)
        if parsed_html is not None:
            parsed_html.source_email_id = src_msg_id
            html_candidates.append((src_msg_id, parsed_html))

    pdf_candidates: list[Bill] = []
    pdf_error: str | None = None
    for att in bundle_pdfs:
        if not att.data:
            continue
        try:
            parsed_pdf = await parse_pdf_bytes(
                att.data,
                filename=att.filename,
                received_at=received_at,
                service_hint=ServiceName.DISTRICT.value,
                force_service=True,
                source_email_id=gmail_message_id,
                raise_on_empty_bill=False,
            )
            if parsed_pdf.bill is not None:
                pdf_candidates.append(parsed_pdf.bill)
        except PDFParserError as exc:
            pdf_error = f"PDF attachment '{att.filename}': {exc}"
            logger.warning("District bundle PDF parse error (%s): %s", att.filename, exc)

    all_bills: list[Bill] = [b for _, b in html_candidates] + pdf_candidates
    if not all_bills:
        return None, None, pdf_error

    best = max(all_bills, key=_rank_district_bill_candidate)
    canonical_msg_id = best.source_email_id or gmail_message_id
    if html_candidates:
        best_html_msg_id, _ = max(html_candidates, key=lambda pair: _rank_district_bill_candidate(pair[1]))
        if best.source_type == SourceType.EMAIL or not best.metadata.get("is_partial_charges_invoice"):
            canonical_msg_id = best_html_msg_id

    merged = best.model_copy(deep=True)
    merged.source_email_id = canonical_msg_id

    # Enrich missing booking metadata & payment details from companion emails/PDFs
    merged_meta = dict(merged.metadata)
    for donor in all_bills:
        if not merged.payment_method and donor.payment_method:
            merged.payment_method = donor.payment_method
        if not merged.order_ref and donor.order_ref:
            merged.order_ref = donor.order_ref
        for key in (
            "booking_id",
            "district_order_id",
            "event_name",
            "venue",
            "event_type",
            "event_date",
            "seats",
            "screen",
        ):
            if not merged_meta.get(key) and donor.metadata.get(key):
                merged_meta[key] = donor.metadata[key]

    # Prefer short readable alphanumeric booking code (e.g. TUAUDVV) as order_ref when present
    if merged_meta.get("booking_id"):
        merged.order_ref = str(merged_meta["booking_id"])[:128]
    elif merged_meta.get("district_order_id") and not merged.order_ref:
        merged.order_ref = str(merged_meta["district_order_id"])[:128]

    if merged_meta.get("event_name"):
        merged.merchant_name = str(merged_meta["event_name"])[:240]

    # Refine combined "Taxes & Fees" / "Booking Fee" using itemized Charges Invoice PDF when consistent
    partial_charges = next(
        (b for b in pdf_candidates if b.metadata.get("is_partial_charges_invoice")),
        None,
    )
    if partial_charges is not None and not merged.metadata.get("is_partial_charges_invoice"):
        p_conv = round_currency(partial_charges.charges.convenience_fee)
        p_tax = round_currency(partial_charges.charges.taxes)
        if p_conv > 0.0 and p_tax > 0.0:
            existing_fee_bucket = round_currency(
                merged.charges.taxes + merged.charges.convenience_fee
            )
            if abs(existing_fee_bucket - round_currency(p_conv + p_tax)) <= DEFAULT_VALIDATION_TOLERANCE:
                merged.charges = merged.charges.model_copy(
                    update={"convenience_fee": p_conv, "taxes": p_tax}
                )

    if merged.items:
        merged_meta.pop("is_partial_charges_invoice", None)
    if len(bundle_pdfs) > 0:
        merged_meta["district_bundle_pdfs"] = len(bundle_pdfs)
    if len(siblings) > 0:
        merged_meta["district_bundle_emails"] = 1 + len(siblings)

    merged.metadata = merged_meta
    if bundle_pdfs and not pdf_candidates:
        merged.source_type = merged.source_type
    elif pdf_candidates and merged.source_type != SourceType.EMAIL:
        merged.source_type = SourceType.PDF

    expected = round_currency(
        merged.items_subtotal
        + merged.charges.total_charges
        - merged.discounts.upfront_discount
    )
    if not merged.items and merged.charges.total_charges == 0.0:
        merged.detail_level = DetailLevel.TOTALS_ONLY
    elif abs(expected - merged.total_paid) <= DEFAULT_VALIDATION_TOLERANCE:
        merged.detail_level = DetailLevel.FULL
    else:
        merged.detail_level = DetailLevel.PARSED_NEEDS_CHECK

    # Preserve canonical parser version matching source_type
    if merged.source_type == SourceType.PDF:
        merged.parser_version = f"pdf:{PDFBillParser.parser_version}"
    else:
        merged.parser_version = html_parser.parser_version

    return merged, canonical_msg_id, None


async def find_existing_district_bundle_bill(
    *,
    current_msg_id: str,
    siblings: list[ProcessedEmail],
    master_bill: Bill,
) -> Bill | None:
    """Locate any existing MongoDB Bill already representing this District booking bundle."""
    msg_ids = [current_msg_id, *(sib.gmail_message_id for sib in siblings)]
    for sib in siblings:
        if sib.bill_id:
            oid = parse_object_id(sib.bill_id)
            if oid is not None:
                found = await Bill.get(oid)
                if found is not None:
                    return found

    for mid in msg_ids:
        found = await Bill.find_one(Bill.source_email_id == mid)
        if found is not None:
            return found

    if master_bill.order_ref:
        found = await Bill.find_one(
            {"source_service": ServiceName.DISTRICT.value, "order_ref": master_bill.order_ref}
        )
        if found is not None:
            return found

    dist_order_id = str(master_bill.metadata.get("district_order_id") or "").strip()
    if dist_order_id:
        district_bills = await Bill.find(
            {"source_service": ServiceName.DISTRICT.value}
        ).to_list()
        for cand in district_bills:
            if str(cand.metadata.get("district_order_id") or "").strip() == dist_order_id:
                return cand
            if cand.order_ref == dist_order_id:
                return cand

    return None


async def link_district_siblings_to_bill(
    siblings: list[ProcessedEmail],
    *,
    bill_id: str,
) -> None:
    """Update companion District ProcessedEmail docs to point cleanly to the unified Bill."""
    for sib in siblings:
        changed = False
        if sib.status != ProcessedEmailStatus.PROCESSED:
            sib.status = ProcessedEmailStatus.PROCESSED
            changed = True
        if sib.bill_id != bill_id:
            sib.bill_id = bill_id
            changed = True
        if sib.error is not None:
            sib.error = None
            changed = True
        if changed:
            await sib.save()
