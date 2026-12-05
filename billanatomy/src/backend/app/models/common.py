"""Shared model validation, timestamp, and normalization helpers."""

from __future__ import annotations

import math
import re
from datetime import date, datetime, timezone
from typing import Annotated, Any

from pydantic import BeforeValidator, TypeAdapter

_WHITESPACE_RE = re.compile(r"\s+")
_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATETIME_ADAPTER = TypeAdapter(datetime)
_VERTICAL_ALIASES: dict[str, str] = {
    "quick-commerce": "quick_commerce",
}


def utc_now() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


def ensure_utc(value: datetime) -> datetime:
    """Normalize a naive or timezone-aware datetime to UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def round_currency(value: float) -> float:
    """Validate finiteness and round monetary values to 2 decimal places."""
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError("Monetary amount must be finite")
    rounded = round(numeric, 2)
    return 0.0 if rounded == 0.0 else rounded


def normalize_slug(value: str) -> str:
    """Normalize and validate lowercase identifier slugs (e.g. 'zomato', 'quick_commerce')."""
    cleaned = value.strip().lower().replace(" ", "_")
    if not cleaned or not _SLUG_RE.match(cleaned):
        raise ValueError(
            f"Invalid identifier '{value}'. Expected lowercase alphanumeric slug with '_' or '-'."
        )
    return cleaned


def normalize_vertical_slug(value: str) -> str:
    """Normalize vertical slugs, mapping hyphenated aliases like 'quick-commerce'."""
    slug = normalize_slug(value)
    return _VERTICAL_ALIASES.get(slug, slug)


def parse_filter_datetime(
    raw_value: str | datetime,
    *,
    end_of_day_if_date_only: bool = False,
) -> datetime:
    """Parse an ISO date or datetime query parameter into a UTC datetime.

    Pure ``YYYY-MM-DD`` dates expand to start-of-day (``00:00:00Z``) or inclusive
    end-of-day (``23:59:59.999999Z``) when ``end_of_day_if_date_only`` is True.
    """
    if isinstance(raw_value, datetime):
        return ensure_utc(raw_value)
    cleaned = raw_value.strip()
    if not cleaned:
        raise ValueError("Datetime filter value cannot be blank")
    if _DATE_ONLY_RE.match(cleaned):
        parsed_date = date.fromisoformat(cleaned)
        if end_of_day_if_date_only:
            return datetime(
                parsed_date.year,
                parsed_date.month,
                parsed_date.day,
                23,
                59,
                59,
                999999,
                tzinfo=timezone.utc,
            )
        return datetime(
            parsed_date.year,
            parsed_date.month,
            parsed_date.day,
            0,
            0,
            0,
            0,
            tzinfo=timezone.utc,
        )
    parsed_dt = _DATETIME_ADAPTER.validate_python(cleaned)
    return ensure_utc(parsed_dt)


def strip_optional_str(value: str | None) -> str | None:
    """Strip optional string values and collapse blank strings to None."""
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def require_non_blank(value: str, field_label: str = "Field") -> str:
    """Strip a required string and reject blank values."""
    if not isinstance(value, str):
        raise ValueError(f"{field_label} must be a string")
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_label} cannot be blank")
    return cleaned


def normalize_currency(value: str) -> str:
    """Validate and normalize an ISO 4217 3-letter currency code to uppercase."""
    if not isinstance(value, str):
        raise ValueError("Currency must be a string")
    cleaned = value.strip().upper()
    if len(cleaned) != 3 or not cleaned.isalpha():
        raise ValueError("Currency must be a 3-letter ISO code (e.g. INR)")
    return cleaned


def normalize_merchant_key(value: str) -> str:
    """Collapse whitespace and lowercase a merchant name for normalized lookup."""
    cleaned = _WHITESPACE_RE.sub(" ", value.strip()).lower()
    if not cleaned:
        raise ValueError("Merchant name cannot be blank")
    return cleaned


def normalize_tags(values: list[str]) -> list[str]:
    """Strip, lowercase, and deduplicate user tags while preserving order."""
    seen: set[str] = set()
    result: list[str] = []
    for raw in values:
        tag = raw.strip().lower()
        if tag and tag not in seen:
            seen.add(tag)
            result.append(tag)
    return result


def coerce_object_id_str(value: Any) -> str:
    """Convert a MongoDB ObjectId or PydanticObjectId to a plain string."""
    if value is None:
        raise ValueError("Document id cannot be None")
    return str(value)


ObjectIdStr = Annotated[str, BeforeValidator(coerce_object_id_str)]
