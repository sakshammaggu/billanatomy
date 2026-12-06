"""Bill MongoDB document model and embedded financial structures."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from beanie import Document, Insert, Replace, Save, before_event
from pydantic import BaseModel, Field, field_validator, model_validator
from pymongo import ASCENDING, DESCENDING, TEXT, IndexModel

from app.models.common import (
    ensure_utc,
    normalize_currency,
    normalize_slug,
    normalize_tags,
    normalize_vertical_slug,
    require_non_blank,
    round_currency,
    strip_optional_str,
    utc_now,
)
from app.models.enums import DetailLevel, SourceType


class BillItem(BaseModel):
    """Single line item purchased within a bill."""

    name: str = Field(..., min_length=1, max_length=240)
    quantity: int = Field(default=1, ge=1, le=1000)
    unit_price: float = Field(..., ge=0.0)
    line_total: float = Field(..., ge=0.0)
    category: str | None = Field(default=None, max_length=120)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        """Ensure item name is non-blank."""
        return require_non_blank(value, "Item name")

    @field_validator("category", mode="before")
    @classmethod
    def clean_category(cls, value: str | None) -> str | None:
        """Collapse blank item category to None."""
        return strip_optional_str(value)

    @field_validator("unit_price", "line_total")
    @classmethod
    def validate_money(cls, value: float) -> float:
        """Round monetary amounts cleanly."""
        return round_currency(value)


class BillCharges(BaseModel):
    """Itemized fees, surcharges, taxes, and tips attached to a bill."""

    delivery_fee: float = Field(default=0.0, ge=0.0)
    platform_fee: float = Field(default=0.0, ge=0.0)
    handling_fee: float = Field(default=0.0, ge=0.0)
    small_cart_fee: float = Field(default=0.0, ge=0.0)
    packaging_fee: float = Field(default=0.0, ge=0.0)
    surge_fee: float = Field(default=0.0, ge=0.0)
    convenience_fee: float = Field(default=0.0, ge=0.0)
    shipping_fee: float = Field(default=0.0, ge=0.0)
    taxes: float = Field(default=0.0, ge=0.0)
    tip: float = Field(default=0.0, ge=0.0)
    other_charges: float = Field(default=0.0, ge=0.0)

    @field_validator(
        "delivery_fee",
        "platform_fee",
        "handling_fee",
        "small_cart_fee",
        "packaging_fee",
        "surge_fee",
        "convenience_fee",
        "shipping_fee",
        "taxes",
        "tip",
        "other_charges",
    )
    @classmethod
    def validate_charge_amount(cls, value: float) -> float:
        """Normalize all charge components to 2 decimal places."""
        return round_currency(value)

    @property
    def hidden_fees_total(self) -> float:
        """Sum non-tax, non-tip platform and service surcharges."""
        return round_currency(
            self.delivery_fee
            + self.platform_fee
            + self.handling_fee
            + self.small_cart_fee
            + self.packaging_fee
            + self.surge_fee
            + self.convenience_fee
            + self.shipping_fee
            + self.other_charges
        )

    @property
    def total_charges(self) -> float:
        """Sum all fees, taxes, and tips."""
        return round_currency(self.hidden_fees_total + self.taxes + self.tip)


class BillDiscounts(BaseModel):
    """Coupons, cashbacks, and promotional discounts applied to a bill."""

    coupon_code: str | None = Field(default=None, max_length=64)
    coupon_discount: float = Field(default=0.0, ge=0.0)
    cashback: float = Field(default=0.0, ge=0.0)
    other_discount: float = Field(default=0.0, ge=0.0)
    total_discount: float = Field(default=0.0, ge=0.0)

    @field_validator("coupon_code", mode="before")
    @classmethod
    def clean_coupon_code(cls, value: str | None) -> str | None:
        """Normalize blank coupon codes to None."""
        return strip_optional_str(value)

    @field_validator("coupon_discount", "cashback", "other_discount", "total_discount")
    @classmethod
    def validate_discount_amount(cls, value: float) -> float:
        """Normalize discount amounts to 2 decimal places."""
        return round_currency(value)

    @model_validator(mode="after")
    def populate_total_discount(self) -> BillDiscounts:
        """Auto-derive total_discount when component discounts are supplied."""
        component_sum = round_currency(
            self.coupon_discount + self.cashback + self.other_discount
        )
        if self.total_discount == 0.0 and component_sum > 0.0:
            self.total_discount = component_sum
        return self

    @property
    def upfront_discount(self) -> float:
        """Discount subtracted at checkout (excluding post-order cashback)."""
        itemized = round_currency(self.coupon_discount + self.other_discount)
        if itemized > 0.0:
            return itemized
        return round_currency(max(0.0, self.total_discount - self.cashback))


class BillSourcePDF(BaseModel):
    """Normalized PDF document metadata and DB reference attached to a Bill."""

    sha256: str = Field(..., min_length=64, max_length=64)
    filename: str = Field(..., min_length=1, max_length=255)
    label: str = Field(default="PDF Invoice", min_length=1, max_length=64)
    original_filename: str | None = Field(default=None, max_length=255)
    size_bytes: int = Field(default=0, ge=0)
    source_kind: Literal["attachment", "email_link", "upload"] = Field(default="attachment")
    source_url: str | None = Field(default=None, max_length=2048)
    is_primary: bool = Field(default=False)

    @field_validator("sha256")
    @classmethod
    def normalize_sha256(cls, value: str) -> str:
        """Normalize hex SHA-256 digest."""
        return value.strip().lower()

    @field_validator("filename", "label")
    @classmethod
    def clean_required_names(cls, value: str) -> str:
        """Ensure PDF filename and label are non-blank."""
        return require_non_blank(value, "PDF field")

    @field_validator("original_filename", "source_url", mode="before")
    @classmethod
    def clean_optional_fields(cls, value: str | None) -> str | None:
        """Collapse blank optional PDF metadata to None."""
        return strip_optional_str(value)


class BillFields(BaseModel):
    """Shared validated fields reused across Bill document and API schemas."""

    source_service: str = Field(..., min_length=1, max_length=64)
    vertical: str = Field(..., min_length=1, max_length=64)
    order_ref: str | None = Field(default=None, max_length=128)
    merchant_name: str = Field(..., min_length=1, max_length=240)
    canonical_merchant: str | None = Field(default=None, max_length=240)

    order_date: datetime
    parsed_at: datetime = Field(default_factory=utc_now)

    items: list[BillItem] = Field(default_factory=list)
    charges: BillCharges = Field(default_factory=BillCharges)
    discounts: BillDiscounts = Field(default_factory=BillDiscounts)

    total_paid: float = Field(..., ge=0.0)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    payment_method: str | None = Field(default=None, max_length=120)

    detail_level: DetailLevel = DetailLevel.TOTALS_ONLY

    source_type: SourceType = SourceType.EMAIL
    source_email_id: str | None = Field(default=None, max_length=128)
    source_file_path: str | None = Field(default=None, max_length=512)
    raw_content_ref: str | None = Field(default=None, max_length=512)
    source_pdfs: list[BillSourcePDF] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    user_rating: int | None = Field(default=None, ge=1, le=5)
    user_notes: str | None = Field(default=None, max_length=2000)
    user_tags: list[str] = Field(default_factory=list)
    is_reviewed: bool = False

    parser_version: str | None = Field(default=None, max_length=64)

    @field_validator("source_service")
    @classmethod
    def validate_service_slug(cls, value: str) -> str:
        """Normalize service slug."""
        return normalize_slug(value)

    @field_validator("vertical")
    @classmethod
    def validate_vertical_slug(cls, value: str) -> str:
        """Normalize vertical slug including hyphenated aliases."""
        return normalize_vertical_slug(value)

    @field_validator("merchant_name")
    @classmethod
    def validate_merchant_name(cls, value: str) -> str:
        """Ensure merchant name is non-blank."""
        return require_non_blank(value, "Merchant name")

    @field_validator(
        "order_ref",
        "canonical_merchant",
        "payment_method",
        "source_email_id",
        "source_file_path",
        "raw_content_ref",
        "user_notes",
        "parser_version",
        mode="before",
    )
    @classmethod
    def clean_optional_fields(cls, value: str | None) -> str | None:
        """Collapse empty strings in optional text fields to None."""
        return strip_optional_str(value)

    @field_validator("order_date", "parsed_at")
    @classmethod
    def validate_utc_datetimes(cls, value: datetime) -> datetime:
        """Normalize timestamps to UTC."""
        return ensure_utc(value)

    @field_validator("total_paid")
    @classmethod
    def validate_total_paid(cls, value: float) -> float:
        """Round total_paid to 2 decimal places."""
        return round_currency(value)

    @field_validator("currency", mode="before")
    @classmethod
    def validate_currency(cls, value: str) -> str:
        """Normalize ISO 4217 currency code to uppercase."""
        return normalize_currency(value)

    @field_validator("user_tags")
    @classmethod
    def validate_user_tags(cls, value: list[str]) -> list[str]:
        """Deduplicate and lowercase tags."""
        return normalize_tags(value)


class Bill(Document, BillFields):
    """Parsed or manually entered receipt stored in the `bills` collection."""

    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @property
    def items_subtotal(self) -> float:
        """Sum all item line totals."""
        return round_currency(sum(item.line_total for item in self.items))

    @property
    def hidden_fees_total(self) -> float:
        """Return total hidden fees from charges."""
        return self.charges.hidden_fees_total

    @field_validator("created_at", "updated_at")
    @classmethod
    def validate_audit_timestamps(cls, value: datetime) -> datetime:
        """Normalize document audit timestamps to UTC."""
        return ensure_utc(value)

    @before_event(Insert, Replace, Save)
    def touch_timestamps(self) -> None:
        """Refresh updated_at before writing to MongoDB."""
        now = utc_now()
        if self.created_at is None:
            self.created_at = now
        self.updated_at = now

    class Settings:
        """Beanie collection name and MongoDB index definitions."""

        name = "bills"
        indexes = [
            IndexModel([("order_date", DESCENDING)], name="idx_order_date_desc"),
            IndexModel(
                [("vertical", ASCENDING), ("order_date", DESCENDING)],
                name="idx_vertical_order_date",
            ),
            IndexModel(
                [("source_service", ASCENDING), ("order_date", DESCENDING)],
                name="idx_service_order_date",
            ),
            IndexModel(
                [
                    ("vertical", ASCENDING),
                    ("source_service", ASCENDING),
                    ("order_date", DESCENDING),
                ],
                name="idx_vertical_service_order_date",
            ),
            IndexModel(
                [("canonical_merchant", ASCENDING), ("order_date", DESCENDING)],
                name="idx_canonical_merchant_order_date",
            ),
            IndexModel(
                [("detail_level", ASCENDING), ("is_reviewed", ASCENDING)],
                name="idx_detail_review_status",
            ),
            IndexModel([("total_paid", DESCENDING)], name="idx_total_paid_desc"),
            IndexModel(
                [("user_tags", ASCENDING), ("order_date", DESCENDING)],
                name="idx_user_tags_order_date",
            ),
            IndexModel([("user_rating", DESCENDING)], name="idx_user_rating_desc"),
            IndexModel([("created_at", DESCENDING)], name="idx_created_at_desc"),
            IndexModel(
                [("source_type", ASCENDING), ("order_date", DESCENDING)],
                name="idx_source_type_order_date",
            ),
            IndexModel(
                [("source_email_id", ASCENDING)],
                name="uniq_source_email_id",
                unique=True,
                partialFilterExpression={"source_email_id": {"$type": "string"}},
            ),
            IndexModel(
                [("source_service", ASCENDING), ("order_ref", ASCENDING)],
                name="uniq_service_order_ref",
                unique=True,
                partialFilterExpression={"order_ref": {"$type": "string"}},
            ),
            IndexModel(
                [
                    ("merchant_name", TEXT),
                    ("canonical_merchant", TEXT),
                    ("user_notes", TEXT),
                ],
                name="idx_bill_text_search",
            ),
        ]
