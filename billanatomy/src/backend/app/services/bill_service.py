"""Bill and merchant data-access services built on Beanie ODM."""

from __future__ import annotations

import re
from typing import Any, Literal

from beanie import PydanticObjectId, SortDirection
from pymongo.errors import DuplicateKeyError

from app.models.bill import HIDDEN_FEE_FIELDS, Bill
from app.models.common import normalize_merchant_key, normalize_slug, normalize_tags, round_currency
from app.models.enums import DetailLevel, SourceType
from app.models.merchant import Merchant
from app.schemas.bill import BillCreate, BillFilters, BillUpdate
from app.schemas.merchant import MerchantCreate

BillSortField = Literal["order_date", "total_paid", "created_at", "user_rating"]


def parse_object_id(document_id: str | PydanticObjectId) -> PydanticObjectId | None:
    """Safely coerce a string into a PydanticObjectId, returning None if malformed."""
    if isinstance(document_id, PydanticObjectId):
        return document_id
    try:
        return PydanticObjectId(document_id.strip())
    except Exception:
        return None


def build_bill_query(filters: BillFilters | None) -> dict[str, Any]:
    """Translate validated BillFilters into a MongoDB filter dictionary."""
    if filters is None:
        return {}

    query: dict[str, Any] = {}
    and_clauses: list[dict[str, Any]] = []

    if filters.services:
        if len(filters.services) == 1:
            query["source_service"] = filters.services[0]
        else:
            query["source_service"] = {"$in": filters.services}
    elif filters.service:
        query["source_service"] = filters.service

    if filters.verticals:
        if len(filters.verticals) == 1:
            query["vertical"] = filters.verticals[0]
        else:
            query["vertical"] = {"$in": filters.verticals}
    elif filters.vertical:
        query["vertical"] = filters.vertical

    if filters.detail_levels:
        if len(filters.detail_levels) == 1:
            query["detail_level"] = filters.detail_levels[0].value
        else:
            query["detail_level"] = {"$in": [level.value for level in filters.detail_levels]}
    elif filters.detail_level is not None:
        query["detail_level"] = filters.detail_level.value
    if filters.is_reviewed is not None:
        query["is_reviewed"] = filters.is_reviewed
    if filters.source_type is not None:
        query["source_type"] = filters.source_type.value
    if filters.has_surge is True:
        query["charges.surge_fee"] = {"$gt": 0.0}
    elif filters.has_surge is False:
        query["charges.surge_fee"] = {"$lte": 0.0}
    if filters.has_small_cart is True:
        query["charges.small_cart_fee"] = {"$gt": 0.0}
    elif filters.has_small_cart is False:
        query["charges.small_cart_fee"] = {"$lte": 0.0}
    if filters.fee_type == "any":
        and_clauses.append(
            {
                "$or": [
                    {f"charges.{field_name}": {"$gt": 0.0}}
                    for field_name in HIDDEN_FEE_FIELDS
                ]
            }
        )
    elif filters.fee_type is not None:
        query[f"charges.{filters.fee_type}"] = {"$gt": 0.0}
    if filters.min_rating is not None:
        query["user_rating"] = {"$gte": filters.min_rating}

    combined_tags: list[str] = []
    if filters.tag:
        combined_tags.extend(normalize_tags([filters.tag]))
    if filters.tags:
        for tag in filters.tags:
            if tag not in combined_tags:
                combined_tags.append(tag)
    if len(combined_tags) == 1:
        query["user_tags"] = combined_tags[0]
    elif len(combined_tags) > 1:
        query["user_tags"] = {"$in": combined_tags}

    if filters.date_from is not None or filters.date_to is not None:
        date_bounds: dict[str, Any] = {}
        if filters.date_from is not None:
            date_bounds["$gte"] = filters.date_from
        if filters.date_to is not None:
            date_bounds["$lte"] = filters.date_to
        query["order_date"] = date_bounds

    if filters.min_amount is not None or filters.max_amount is not None:
        amount_bounds: dict[str, Any] = {}
        if filters.min_amount is not None:
            amount_bounds["$gte"] = filters.min_amount
        if filters.max_amount is not None:
            amount_bounds["$lte"] = filters.max_amount
        query["total_paid"] = amount_bounds

    if filters.merchant:
        pattern = re.escape(filters.merchant)
        and_clauses.append(
            {
                "$or": [
                    {"merchant_name": {"$regex": pattern, "$options": "i"}},
                    {"canonical_merchant": {"$regex": pattern, "$options": "i"}},
                ]
            }
        )

    if filters.vehicle_type:
        vehicle_pattern = rf"^\s*{re.escape(filters.vehicle_type)}\s*$"
        and_clauses.append(
            {
                "$or": [
                    {"metadata.vehicle_type": {"$regex": vehicle_pattern, "$options": "i"}},
                    {"merchant_name": {"$regex": vehicle_pattern, "$options": "i"}},
                ]
            }
        )

    if filters.pickup:
        pickup_pattern = rf"^\s*{re.escape(filters.pickup)}\s*$"
        and_clauses.append(
            {"metadata.pickup": {"$regex": pickup_pattern, "$options": "i"}}
        )

    if filters.drop:
        drop_pattern = rf"^\s*{re.escape(filters.drop)}\s*$"
        and_clauses.append(
            {"metadata.drop": {"$regex": drop_pattern, "$options": "i"}}
        )

    if filters.event_type:
        event_type_pattern = rf"^\s*{re.escape(filters.event_type)}\s*$"
        and_clauses.append(
            {"metadata.event_type": {"$regex": event_type_pattern, "$options": "i"}}
        )

    if filters.venue:
        venue_pattern = rf"^\s*{re.escape(filters.venue)}\s*$"
        and_clauses.append(
            {"metadata.venue": {"$regex": venue_pattern, "$options": "i"}}
        )

    if filters.search:
        pattern = re.escape(filters.search)
        and_clauses.append(
            {
                "$or": [
                    {"merchant_name": {"$regex": pattern, "$options": "i"}},
                    {"canonical_merchant": {"$regex": pattern, "$options": "i"}},
                    {"order_ref": {"$regex": pattern, "$options": "i"}},
                    {"user_notes": {"$regex": pattern, "$options": "i"}},
                    {"items.name": {"$regex": pattern, "$options": "i"}},
                    {"metadata.pickup": {"$regex": pattern, "$options": "i"}},
                    {"metadata.drop": {"$regex": pattern, "$options": "i"}},
                    {"metadata.vehicle_type": {"$regex": pattern, "$options": "i"}},
                    {"metadata.license_plate": {"$regex": pattern, "$options": "i"}},
                    {"metadata.driver_name": {"$regex": pattern, "$options": "i"}},
                    {"metadata.event_name": {"$regex": pattern, "$options": "i"}},
                    {"metadata.venue": {"$regex": pattern, "$options": "i"}},
                    {"metadata.event_type": {"$regex": pattern, "$options": "i"}},
                    {"metadata.seats": {"$regex": pattern, "$options": "i"}},
                    {"metadata.screen": {"$regex": pattern, "$options": "i"}},
                    {"metadata.booking_id": {"$regex": pattern, "$options": "i"}},
                    {"metadata.district_order_id": {"$regex": pattern, "$options": "i"}},
                ]
            }
        )

    if and_clauses:
        query["$and"] = and_clauses

    return query


async def resolve_canonical_merchant(service: str, raw_name: str) -> str | None:
    """Look up a canonical merchant name for a service + raw merchant string."""
    normalized_service = normalize_slug(service)
    normalized_key = normalize_merchant_key(raw_name)
    mapping = await Merchant.find_one(
        {
            "service": normalized_service,
            "raw_name_normalized": normalized_key,
        }
    )
    return mapping.canonical_name if mapping is not None else None


async def upsert_merchant(payload: MerchantCreate) -> Merchant:
    """Create or update a canonical merchant normalization mapping."""
    normalized_key = normalize_merchant_key(payload.raw_name)
    existing = await Merchant.find_one(
        {
            "service": payload.service,
            "raw_name_normalized": normalized_key,
        }
    )
    vertical = payload.resolved_vertical()
    if existing is not None:
        existing.raw_name = payload.raw_name
        existing.canonical_name = payload.canonical_name
        existing.vertical = vertical
        existing.category = payload.category
        existing.location = payload.location
        await existing.save()
        return existing

    merchant = Merchant(
        raw_name=payload.raw_name,
        raw_name_normalized=normalized_key,
        canonical_name=payload.canonical_name,
        service=payload.service,
        vertical=vertical,
        category=payload.category,
        location=payload.location,
    )
    await merchant.insert()
    return merchant


async def create_bill(payload: BillCreate) -> Bill:
    """Persist a new Bill document, resolving canonical_merchant if mapped."""
    bill_data = payload.model_dump()
    if bill_data.get("canonical_merchant") is None:
        bill_data["canonical_merchant"] = await resolve_canonical_merchant(
            payload.source_service,
            payload.merchant_name,
        )
    bill = Bill(**bill_data)
    await bill.insert()
    return bill


async def get_bill_by_id(bill_id: str | PydanticObjectId) -> Bill | None:
    """Fetch a single Bill by ObjectId, returning None if invalid or absent."""
    oid = parse_object_id(bill_id)
    if oid is None:
        return None
    return await Bill.get(oid)


async def list_bills(
    filters: BillFilters | None = None,
    *,
    page: int = 1,
    limit: int = 20,
    sort_by: BillSortField = "order_date",
    sort_desc: bool = True,
) -> tuple[list[Bill], int]:
    """Query paginated bills matching filters and return (bills, total_count)."""
    if page < 1:
        raise ValueError("page must be >= 1")
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    query = build_bill_query(filters)
    direction = SortDirection.DESCENDING if sort_desc else SortDirection.ASCENDING
    cursor = Bill.find(query)
    total = await cursor.count()
    items = (
        await cursor.sort([(sort_by, direction), ("_id", direction)])
        .skip((page - 1) * limit)
        .limit(limit)
        .to_list()
    )
    return items, total


async def update_bill(
    bill_id: str | PydanticObjectId,
    payload: BillUpdate,
) -> Bill | None:
    """Apply partial updates to an existing Bill document and save."""
    bill = await get_bill_by_id(bill_id)
    if bill is None:
        return None

    if not payload.model_fields_set:
        return bill

    merchant_changed = False
    for field_name in payload.model_fields_set:
        value = getattr(payload, field_name)
        if field_name == "merchant_name" and value != bill.merchant_name:
            merchant_changed = True
        setattr(bill, field_name, value)

    if merchant_changed and "canonical_merchant" not in payload.model_fields_set:
        resolved = await resolve_canonical_merchant(bill.source_service, bill.merchant_name)
        if resolved is not None:
            bill.canonical_merchant = resolved

    await bill.save()
    return bill


async def delete_bill(bill_id: str | PydanticObjectId) -> bool:
    """Delete a Bill document by ID, returning False when not found."""
    bill = await get_bill_by_id(bill_id)
    if bill is None:
        return False
    await bill.delete()
    return True


_DETAIL_RANK: dict[DetailLevel, int] = {
    DetailLevel.TOTALS_ONLY: 1,
    DetailLevel.PARSED_NEEDS_CHECK: 2,
    DetailLevel.FULL: 3,
}


def _pdf_source_signature(bill: Bill) -> str:
    """Return normalized lower-case original/source PDF filename hint for priority checks."""
    return (
        bill.source_file_path
        or str(bill.metadata.get("pdf_original_filename") or "")
    ).strip().lower()


def _is_order_summary_pdf(bill: Bill) -> bool:
    """Return True if a bill was parsed from an Order_ID master summary receipt."""
    sig = _pdf_source_signature(bill)
    return "order_id" in sig or "order_summary" in sig


def _is_partial_invoice_pdf(bill: Bill) -> bool:
    """Return True if a bill was parsed from a partial tax or platform-fee invoice."""
    sig = _pdf_source_signature(bill)
    return "order_invoice" in sig or "restaurant_invoice" in sig or "user_charge" in sig


def should_upgrade_existing_bill(existing: Bill, candidate: Bill) -> bool:
    """Return True when a newly parsed bill offers richer detail, item coverage, or PDF source."""
    if existing.is_reviewed:
        return False
    if candidate.metadata.get("is_partial_charges_invoice") and existing.items:
        return False
    if not existing.items and candidate.items:
        return True
    if _is_partial_invoice_pdf(existing) and _is_order_summary_pdf(candidate) and (
        candidate.items or not existing.items
    ):
        return True

    existing_rank = _DETAIL_RANK.get(existing.detail_level, 0)
    candidate_rank = _DETAIL_RANK.get(candidate.detail_level, 0)
    if candidate_rank > existing_rank and (
        len(candidate.items) >= len(existing.items)
        or not existing.items
        or (candidate_rank == _DETAIL_RANK[DetailLevel.FULL] and bool(candidate.items))
    ):
        return True
    if candidate_rank == existing_rank and len(candidate.items) > len(existing.items):
        return True
    if existing.source_type == SourceType.EMAIL and candidate.source_type == SourceType.PDF:
        if (
            candidate_rank >= existing_rank
            and len(candidate.items) >= len(existing.items)
        ):
            return True
        if (
            existing.detail_level == DetailLevel.TOTALS_ONLY
            and candidate.detail_level != DetailLevel.TOTALS_ONLY
        ):
            return True

    has_comparable_or_full = (
        len(candidate.items) >= len(existing.items)
        or (candidate_rank == _DETAIL_RANK[DetailLevel.FULL] and bool(candidate.items))
    )
    has_charge_refinement = (
        candidate.charges.convenience_fee > 0
        and existing.charges.convenience_fee == 0
        and round_currency(candidate.charges.convenience_fee + candidate.charges.taxes)
        == round_currency(existing.charges.taxes)
    )
    has_new_uber_link = bool(
        candidate.metadata.get("receipt_pdf_url")
        and not existing.metadata.get("receipt_pdf_url")
    )
    has_more_pdfs = len(candidate.source_pdfs) > len(existing.source_pdfs)
    if (
        candidate_rank >= existing_rank
        and has_comparable_or_full
        and (
            (candidate.source_pdfs and not existing.source_pdfs)
            or has_more_pdfs
            or has_charge_refinement
            or has_new_uber_link
            or candidate.parser_version != existing.parser_version
        )
    ):
        return True
    return False


def apply_bill_upgrade(target: Bill, source: Bill) -> None:
    """Copy richer extracted fields and PDF source metadata onto an existing Bill."""
    was_partial = bool(target.metadata.get("is_partial_charges_invoice"))
    target.merchant_name = source.merchant_name
    if source.canonical_merchant is not None:
        target.canonical_merchant = source.canonical_merchant
    if source.order_ref is not None and (target.order_ref is None or was_partial):
        target.order_ref = source.order_ref
    target.order_date = source.order_date
    target.items = source.items
    target.charges = source.charges
    target.discounts = source.discounts
    target.total_paid = source.total_paid
    if source.payment_method is not None:
        target.payment_method = source.payment_method
    target.detail_level = source.detail_level
    target.source_type = source.source_type
    if source.source_email_id is not None and (target.source_email_id is None or was_partial):
        target.source_email_id = source.source_email_id
    if source.source_file_path is not None:
        target.source_file_path = source.source_file_path
    if source.source_pdfs:
        by_sha = {pdf.sha256.lower(): pdf for pdf in source.source_pdfs}
        if len(by_sha) >= len(target.source_pdfs):
            target.source_pdfs = list(source.source_pdfs)
        else:
            merged = list(target.source_pdfs)
            existing_shas = {pdf.sha256.lower() for pdf in merged}
            for pdf in source.source_pdfs:
                if pdf.sha256.lower() not in existing_shas:
                    merged.append(pdf)
            target.source_pdfs = merged
    if source.raw_content_ref is not None:
        target.raw_content_ref = source.raw_content_ref
    merged_meta = {**target.metadata, **source.metadata}
    if source.items and not source.metadata.get("is_partial_charges_invoice"):
        merged_meta.pop("is_partial_charges_invoice", None)
    target.metadata = merged_meta
    target.parser_version = source.parser_version
    target.parsed_at = source.parsed_at


async def _find_existing_bill_match(
    bill: Bill,
    *,
    gmail_message_id: str | None = None,
) -> Bill | None:
    """Find an existing Bill matching by source_email_id, (source_service, order_ref), or raw_content_ref."""
    if gmail_message_id:
        existing_by_email = await Bill.find_one(Bill.source_email_id == gmail_message_id)
        if existing_by_email is not None:
            return existing_by_email

    if bill.order_ref:
        existing_by_order = await Bill.find_one(
            {
                "source_service": bill.source_service,
                "order_ref": bill.order_ref,
            }
        )
        if existing_by_order is not None:
            return existing_by_order

    if bill.raw_content_ref:
        existing_by_ref = await Bill.find_one(Bill.raw_content_ref == bill.raw_content_ref)
        if existing_by_ref is not None:
            return existing_by_ref

    return None


async def persist_parsed_bill(
    bill: Bill,
    *,
    gmail_message_id: str | None = None,
) -> tuple[Bill, bool, bool]:
    """Attach canonical metadata and insert or upgrade a parsed Bill idempotently.

    Returns ``(saved_bill, created, upgraded)``.
    """
    if gmail_message_id is not None:
        bill.source_email_id = gmail_message_id
    if bill.source_type != SourceType.PDF and gmail_message_id is not None:
        bill.source_type = SourceType.EMAIL
    if bill.canonical_merchant is None:
        bill.canonical_merchant = await resolve_canonical_merchant(
            bill.source_service,
            bill.merchant_name,
        )

    existing = await _find_existing_bill_match(bill, gmail_message_id=gmail_message_id)
    if existing is not None:
        if should_upgrade_existing_bill(existing, bill):
            apply_bill_upgrade(existing, bill)
            await existing.save()
            return existing, False, True
        return existing, False, False

    try:
        await bill.insert()
        return bill, True, False
    except DuplicateKeyError:
        concurrent = await _find_existing_bill_match(bill, gmail_message_id=gmail_message_id)
        if concurrent is None:
            raise
        if should_upgrade_existing_bill(concurrent, bill):
            apply_bill_upgrade(concurrent, bill)
            await concurrent.save()
            return concurrent, False, True
        return concurrent, False, False
