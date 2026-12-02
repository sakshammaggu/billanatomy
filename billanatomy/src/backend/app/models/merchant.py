"""Merchant normalization document model."""

from __future__ import annotations

from datetime import datetime

from beanie import Document, Insert, Replace, Save, before_event
from pydantic import BaseModel, Field, field_validator, model_validator
from pymongo import ASCENDING, IndexModel

from app.models.common import (
    ensure_utc,
    normalize_merchant_key,
    normalize_slug,
    require_non_blank,
    strip_optional_str,
    utc_now,
)


class MerchantFields(BaseModel):
    """Shared fields for merchant canonicalization mappings."""

    raw_name: str = Field(..., min_length=1, max_length=240)
    raw_name_normalized: str = Field(default="", max_length=240)
    canonical_name: str = Field(..., min_length=1, max_length=240)
    service: str = Field(..., min_length=1, max_length=64)
    vertical: str = Field(..., min_length=1, max_length=64)
    category: str | None = Field(default=None, max_length=120)
    location: str | None = Field(default=None, max_length=240)

    @field_validator("raw_name", "canonical_name")
    @classmethod
    def validate_names(cls, value: str) -> str:
        """Ensure merchant names are non-blank."""
        return require_non_blank(value, "Merchant name")

    @field_validator("service", "vertical")
    @classmethod
    def validate_slugs(cls, value: str) -> str:
        """Normalize service and vertical slugs."""
        return normalize_slug(value)

    @field_validator("category", "location", mode="before")
    @classmethod
    def clean_optional_fields(cls, value: str | None) -> str | None:
        """Collapse empty strings to None."""
        return strip_optional_str(value)

    @model_validator(mode="after")
    def derive_normalized_key(self) -> MerchantFields:
        """Always synchronize raw_name_normalized from raw_name."""
        self.raw_name_normalized = normalize_merchant_key(self.raw_name)
        return self


class Merchant(Document, MerchantFields):
    """Raw-to-canonical merchant mapping stored in `merchants`."""

    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("created_at", "updated_at")
    @classmethod
    def validate_audit_timestamps(cls, value: datetime) -> datetime:
        """Normalize audit timestamps to UTC."""
        return ensure_utc(value)

    @before_event(Insert, Replace, Save)
    def sync_before_save(self) -> None:
        """Keep normalized lookup key and updated_at current before persistence."""
        self.raw_name_normalized = normalize_merchant_key(self.raw_name)
        now = utc_now()
        if self.created_at is None:
            self.created_at = now
        self.updated_at = now

    class Settings:
        """Beanie collection name and MongoDB index definitions."""

        name = "merchants"
        indexes = [
            IndexModel(
                [("service", ASCENDING), ("raw_name_normalized", ASCENDING)],
                name="uniq_service_raw_merchant",
                unique=True,
            ),
            IndexModel(
                [("vertical", ASCENDING), ("canonical_name", ASCENDING)],
                name="idx_vertical_canonical_merchant",
            ),
        ]
