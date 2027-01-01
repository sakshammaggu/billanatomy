"""Pydantic request, filter, and response schemas for Bills."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.bill import (
    HIDDEN_FEE_FIELDS,
    Bill,
    BillCharges,
    BillDiscounts,
    BillFields,
    BillItem,
    BillSourcePDF,
)
from app.models.catalog import infer_vertical_for_service
from app.models.common import (
    ObjectIdStr,
    ensure_utc,
    normalize_currency,
    normalize_slug,
    normalize_tags,
    normalize_vertical_slug,
    require_non_blank,
    round_currency,
    strip_optional_str,
)
from app.models.enums import DetailLevel, SourceType, Vertical


class BillCreate(BillFields):
    """Input payload for creating a bill via parsing, upload, or manual entry."""

    model_config = ConfigDict(extra="forbid")

    vertical: str = Field(default=Vertical.OTHER.value, min_length=1, max_length=64)

    @model_validator(mode="before")
    @classmethod
    def infer_vertical_when_omitted(cls, data: Any) -> Any:
        """Infer vertical from SERVICE_CATALOG when caller omits vertical."""
        if not isinstance(data, dict):
            return data
        raw_vertical = data.get("vertical")
        if raw_vertical is None or (isinstance(raw_vertical, str) and not raw_vertical.strip()):
            service = str(data.get("source_service") or "").strip()
            inferred = infer_vertical_for_service(service) if service else None
            updated = dict(data)
            updated["vertical"] = inferred or Vertical.OTHER.value
            return updated
        return data


class BillUpdate(BaseModel):
    """Partial update payload for editing a bill or saving user reviews."""

    model_config = ConfigDict(extra="forbid")

    vertical: str | None = Field(default=None, min_length=1, max_length=64)
    order_ref: str | None = Field(default=None, max_length=128)
    merchant_name: str | None = Field(default=None, min_length=1, max_length=240)
    canonical_merchant: str | None = Field(default=None, max_length=240)
    order_date: datetime | None = None
    items: list[BillItem] | None = None
    charges: BillCharges | None = None
    discounts: BillDiscounts | None = None
    total_paid: float | None = Field(default=None, ge=0.0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    payment_method: str | None = Field(default=None, max_length=120)
    detail_level: DetailLevel | None = None
    metadata: dict[str, Any] | None = None
    user_rating: int | None = Field(default=None, ge=1, le=5)
    user_notes: str | None = Field(default=None, max_length=2000)
    user_tags: list[str] | None = None
    is_reviewed: bool | None = None

    @field_validator("vertical")
    @classmethod
    def validate_vertical(cls, value: str | None) -> str | None:
        """Normalize vertical slug when provided."""
        return normalize_vertical_slug(value) if value is not None else None

    @field_validator("merchant_name")
    @classmethod
    def validate_merchant_name(cls, value: str | None) -> str | None:
        """Ensure merchant_name is non-blank when provided."""
        return require_non_blank(value, "Merchant name") if value is not None else None

    @field_validator(
        "order_ref",
        "canonical_merchant",
        "payment_method",
        "user_notes",
        mode="before",
    )
    @classmethod
    def clean_optional_fields(cls, value: str | None) -> str | None:
        """Collapse empty strings to None."""
        return strip_optional_str(value)

    @field_validator("order_date")
    @classmethod
    def validate_order_date(cls, value: datetime | None) -> datetime | None:
        """Normalize order_date to UTC when provided."""
        return ensure_utc(value) if value is not None else None

    @field_validator("total_paid")
    @classmethod
    def validate_total_paid(cls, value: float | None) -> float | None:
        """Round total_paid cleanly when provided."""
        return round_currency(value) if value is not None else None

    @field_validator("currency", mode="before")
    @classmethod
    def validate_currency(cls, value: str | None) -> str | None:
        """Normalize ISO 4217 currency code when provided."""
        return normalize_currency(value) if value is not None else None

    @field_validator("user_tags")
    @classmethod
    def validate_tags(cls, value: list[str] | None) -> list[str] | None:
        """Deduplicate and lowercase tags when provided."""
        return normalize_tags(value) if value is not None else None

    @model_validator(mode="after")
    def reject_explicit_null_for_required_fields(self) -> BillUpdate:
        """Reject explicit null values for non-nullable Bill fields."""
        non_nullable = (
            "vertical",
            "merchant_name",
            "order_date",
            "items",
            "charges",
            "discounts",
            "total_paid",
            "currency",
            "detail_level",
            "metadata",
            "user_tags",
            "is_reviewed",
        )
        for field_name in non_nullable:
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class BillFilters(BaseModel):
    """Query criteria for listing and filtering bills."""

    model_config = ConfigDict(extra="forbid")

    service: str | None = None
    services: list[str] | None = None
    vertical: str | None = None
    verticals: list[str] | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None
    merchant: str | None = None
    min_amount: float | None = Field(default=None, ge=0.0)
    max_amount: float | None = Field(default=None, ge=0.0)
    detail_level: DetailLevel | None = None
    detail_levels: list[DetailLevel] | None = None
    is_reviewed: bool | None = None
    tag: str | None = None
    tags: list[str] | None = None
    min_rating: int | None = Field(default=None, ge=1, le=5)
    source_type: SourceType | None = None
    vehicle_type: str | None = None
    pickup: str | None = None
    drop: str | None = None
    has_surge: bool | None = None
    has_small_cart: bool | None = None
    fee_type: str | None = None
    event_type: str | None = None
    venue: str | None = None
    search: str | None = None

    @field_validator("fee_type", mode="before")
    @classmethod
    def validate_fee_type_filter(cls, value: str | None) -> str | None:
        """Normalize and validate optional hidden fee type filter."""
        cleaned = strip_optional_str(value)
        if cleaned is None:
            return None
        normalized = cleaned.lower().replace("-", "_")
        allowed = {"any", *HIDDEN_FEE_FIELDS}
        if normalized not in allowed:
            raise ValueError(
                f"Unsupported fee_type '{cleaned}'. Expected 'any' or one of: "
                + ", ".join(HIDDEN_FEE_FIELDS)
            )
        return normalized

    @field_validator("service")
    @classmethod
    def normalize_service_slug(cls, value: str | None) -> str | None:
        """Normalize service slug when supplied."""
        cleaned = strip_optional_str(value)
        return normalize_slug(cleaned) if cleaned is not None else None

    @field_validator("vertical")
    @classmethod
    def normalize_vertical_filter(cls, value: str | None) -> str | None:
        """Normalize vertical slug when supplied."""
        cleaned = strip_optional_str(value)
        return normalize_vertical_slug(cleaned) if cleaned is not None else None

    @field_validator("services")
    @classmethod
    def normalize_service_list(cls, value: list[str] | None) -> list[str] | None:
        """Normalize and deduplicate service list filter."""
        if value is None:
            return None
        seen: set[str] = set()
        result: list[str] = []
        for item in value:
            cleaned = strip_optional_str(item)
            if cleaned is None:
                continue
            slug = normalize_slug(cleaned)
            if slug not in seen:
                seen.add(slug)
                result.append(slug)
        return result or None

    @field_validator("verticals")
    @classmethod
    def normalize_vertical_list(cls, value: list[str] | None) -> list[str] | None:
        """Normalize and deduplicate vertical list filter."""
        if value is None:
            return None
        seen: set[str] = set()
        result: list[str] = []
        for item in value:
            cleaned = strip_optional_str(item)
            if cleaned is None:
                continue
            slug = normalize_vertical_slug(cleaned)
            if slug not in seen:
                seen.add(slug)
                result.append(slug)
        return result or None

    @field_validator("detail_levels")
    @classmethod
    def normalize_detail_level_list(
        cls, value: list[DetailLevel] | None
    ) -> list[DetailLevel] | None:
        """Deduplicate detail_level filter list while preserving order."""
        if value is None:
            return None
        seen: set[DetailLevel] = set()
        result: list[DetailLevel] = []
        for item in value:
            if item not in seen:
                seen.add(item)
                result.append(item)
        return result or None

    @field_validator("tags")
    @classmethod
    def normalize_tag_list(cls, value: list[str] | None) -> list[str] | None:
        """Normalize and deduplicate tag list filter."""
        if value is None:
            return None
        normalized = normalize_tags(value)
        return normalized or None

    @field_validator(
        "merchant",
        "tag",
        "search",
        "vehicle_type",
        "pickup",
        "drop",
        "event_type",
        "venue",
        mode="before",
    )
    @classmethod
    def clean_text_filters(cls, value: str | None) -> str | None:
        """Strip whitespace from text filters."""
        return strip_optional_str(value)

    @field_validator("date_from", "date_to")
    @classmethod
    def normalize_dates(cls, value: datetime | None) -> datetime | None:
        """Normalize filter dates to UTC."""
        return ensure_utc(value) if value is not None else None

    @model_validator(mode="after")
    def validate_ranges(self) -> BillFilters:
        """Ensure date and amount bounds are coherent."""
        if (
            self.date_from is not None
            and self.date_to is not None
            and self.date_from > self.date_to
        ):
            raise ValueError("date_from cannot be after date_to")
        if (
            self.min_amount is not None
            and self.max_amount is not None
            and self.min_amount > self.max_amount
        ):
            raise ValueError("min_amount cannot exceed max_amount")
        return self


_SUMMARY_METADATA_KEYS: tuple[str, ...] = (
    "vehicle_type",
    "pickup",
    "drop",
    "pickup_time",
    "drop_time",
    "distance_km",
    "duration_minutes",
    "license_plate",
    "driver_name",
    "driver_rating",
    "pickup_lat",
    "pickup_lng",
    "drop_lat",
    "drop_lng",
    "venue",
    "event_name",
    "event_type",
    "event_date",
    "seats",
    "screen",
    "ticket_count",
    "booking_id",
    "district_order_id",
    "district_bundle_emails",
    "district_bundle_pdfs",
    "store_name",
    "restaurant_address",
    "mrp_savings",
    "invoice_source",
)


class BillSummary(BaseModel):
    """Compact bill card representation used in list and dashboard responses."""

    model_config = ConfigDict(from_attributes=True)

    id: ObjectIdStr
    source_service: str
    vertical: str
    order_ref: str | None = None
    merchant_name: str
    canonical_merchant: str | None = None
    order_date: datetime
    order_date_has_time: bool = True
    total_paid: float
    currency: str = "INR"
    hidden_fees_total: float = 0.0
    small_cart_fee: float = 0.0
    handling_fee: float = 0.0
    convenience_fee: float = 0.0
    taxes: float = 0.0
    total_discount: float = 0.0
    items_count: int = 0
    items_preview: list[str] = Field(default_factory=list)
    detail_level: DetailLevel
    source_type: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    user_rating: int | None = None
    user_tags: list[str] = Field(default_factory=list)
    is_reviewed: bool = False

    @classmethod
    def from_bill(cls, bill: Bill) -> BillSummary:
        """Build a compact summary DTO from a Bill document."""
        raw_meta = bill.metadata if isinstance(bill.metadata, dict) else {}
        compact_meta = {
            key: raw_meta[key]
            for key in _SUMMARY_METADATA_KEYS
            if key in raw_meta and raw_meta[key] is not None and raw_meta[key] != ""
        }
        return cls(
            id=str(bill.id),
            source_service=bill.source_service,
            vertical=bill.vertical,
            order_ref=bill.order_ref,
            merchant_name=bill.merchant_name,
            canonical_merchant=bill.canonical_merchant,
            order_date=bill.order_date,
            order_date_has_time=bool(raw_meta.get("order_date_has_time", True)),
            total_paid=bill.total_paid,
            currency=bill.currency,
            hidden_fees_total=bill.hidden_fees_total,
            small_cart_fee=bill.charges.small_cart_fee,
            handling_fee=bill.charges.handling_fee,
            convenience_fee=bill.charges.convenience_fee,
            taxes=bill.charges.taxes,
            total_discount=bill.discounts.total_discount,
            items_count=len(bill.items),
            items_preview=[item.name for item in bill.items[:3] if item.name],
            detail_level=bill.detail_level,
            source_type=bill.source_type,
            metadata=compact_meta,
            user_rating=bill.user_rating,
            user_tags=bill.user_tags,
            is_reviewed=bill.is_reviewed,
        )


class BillResponse(BillFields):
    """Full bill detail schema returned by single-bill and mutation endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: ObjectIdStr
    items_subtotal: float = 0.0
    hidden_fees_total: float = 0.0
    order_date_has_time: bool = True
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_bill(cls, bill: Bill) -> BillResponse:
        """Convert a Beanie Bill document into a serialized response DTO."""
        resp = cls.model_validate(bill, from_attributes=True)
        resp.order_date_has_time = bool(bill.metadata.get("order_date_has_time", True))
        return resp


class BillListResponse(BaseModel):
    """Paginated bill list response."""

    items: list[BillSummary]
    total: int = Field(..., ge=0)
    page: int = Field(..., ge=1)
    limit: int = Field(..., ge=1)
    has_more: bool


class BillDeleteResponse(BaseModel):
    """Confirmation payload returned after deleting a Bill document."""

    deleted: bool
    id: ObjectIdStr
    message: str


class PDFUploadResponse(BaseModel):
    """Response returned by POST /api/bills/upload-pdf after PDF extraction and parsing."""

    model_config = ConfigDict(extra="forbid")

    saved: bool
    deduplicated: bool = False
    upgraded: bool = False
    detected_service: str
    vertical: str
    filename: str
    sha256: str
    page_count: int = Field(..., ge=1)
    extraction_method: str
    warnings: list[str] = Field(default_factory=list)
    message: str
    bill: BillResponse | None = None
    preview: BillFields | None = None
