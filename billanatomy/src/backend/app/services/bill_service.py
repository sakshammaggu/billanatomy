"""Bill and merchant data-access services built on Beanie ODM."""

from __future__ import annotations

import re
from typing import Any, Literal

from beanie import PydanticObjectId, SortDirection

from app.models.bill import Bill
from app.models.common import normalize_merchant_key, normalize_slug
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

    if filters.service:
        query["source_service"] = filters.service
    if filters.vertical:
        query["vertical"] = filters.vertical
    if filters.detail_level is not None:
        query["detail_level"] = filters.detail_level.value
    if filters.is_reviewed is not None:
        query["is_reviewed"] = filters.is_reviewed
    if filters.tag:
        query["user_tags"] = filters.tag.strip().lower()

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
        await cursor.sort((sort_by, direction))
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

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return bill

    for field_name, value in updates.items():
        setattr(bill, field_name, value)
    await bill.save()
    return bill


async def delete_bill(bill_id: str | PydanticObjectId) -> bool:
    """Delete a Bill document by ID, returning False when not found."""
    bill = await get_bill_by_id(bill_id)
    if bill is None:
        return False
    await bill.delete()
    return True
