"""Pydantic request and response schemas for merchant canonicalization."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.catalog import infer_vertical_for_service
from app.models.common import (
    ObjectIdStr,
    normalize_slug,
    require_non_blank,
    strip_optional_str,
)
from app.models.enums import Vertical
from app.models.merchant import Merchant


class MerchantCreate(BaseModel):
    """Input payload for registering a raw-to-canonical merchant mapping."""

    model_config = ConfigDict(extra="forbid")

    raw_name: str = Field(..., min_length=1, max_length=240)
    canonical_name: str = Field(..., min_length=1, max_length=240)
    service: str = Field(..., min_length=1, max_length=64)
    vertical: str | None = Field(default=None, min_length=1, max_length=64)
    category: str | None = Field(default=None, max_length=120)
    location: str | None = Field(default=None, max_length=240)

    @field_validator("raw_name", "canonical_name")
    @classmethod
    def validate_names(cls, value: str) -> str:
        """Ensure merchant names are non-blank."""
        return require_non_blank(value, "Merchant name")

    @field_validator("service")
    @classmethod
    def validate_service(cls, value: str) -> str:
        """Normalize service slug."""
        return normalize_slug(value)

    @field_validator("vertical")
    @classmethod
    def validate_vertical(cls, value: str | None) -> str | None:
        """Normalize vertical slug when provided."""
        return normalize_slug(value) if value is not None else None

    @field_validator("category", "location", mode="before")
    @classmethod
    def clean_optional_fields(cls, value: str | None) -> str | None:
        """Collapse blank optional strings to None."""
        return strip_optional_str(value)

    def resolved_vertical(self) -> str:
        """Return explicit vertical or infer from catalog for the service."""
        if self.vertical is not None:
            return self.vertical
        return infer_vertical_for_service(self.service) or Vertical.OTHER.value


class MerchantResponse(BaseModel):
    """Serialized merchant mapping DTO."""

    model_config = ConfigDict(from_attributes=True)

    id: ObjectIdStr
    raw_name: str
    raw_name_normalized: str
    canonical_name: str
    service: str
    vertical: str
    category: str | None = None
    location: str | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_merchant(cls, merchant: Merchant) -> MerchantResponse:
        """Convert a Merchant document into a serialized response DTO."""
        return cls.model_validate(merchant, from_attributes=True)
