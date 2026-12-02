"""Domain enumerations shared across models, schemas, parsers, and services."""

from __future__ import annotations

from enum import StrEnum


class Vertical(StrEnum):
    """Spending categories supported by BillAnatomy."""

    FOOD = "food"
    QUICK_COMMERCE = "quick_commerce"
    RIDES = "rides"
    SHOPPING = "shopping"
    EVENTS = "events"
    TRAVEL = "travel"
    SUBSCRIPTIONS = "subscriptions"
    OTHER = "other"


class ServiceName(StrEnum):
    """Canonical platform/service identifiers."""

    ZOMATO = "zomato"
    SWIGGY = "swiggy"
    BLINKIT = "blinkit"
    UBER = "uber"
    RAPIDO = "rapido"
    DISTRICT = "district"
    BOOKMYSHOW = "bookmyshow"
    OTHER = "other"


class ServiceStatus(StrEnum):
    """Rollout availability of a service subsection."""

    ACTIVE = "active"
    COMING_SOON = "coming_soon"


class DetailLevel(StrEnum):
    """Parsing completeness level for an extracted bill."""

    TOTALS_ONLY = "totals_only"
    PARSED_NEEDS_CHECK = "parsed_needs_check"
    FULL = "full"


class SourceType(StrEnum):
    """Origin channel from which a bill was captured."""

    EMAIL = "email"
    PDF = "pdf"
    MANUAL = "manual"


class SyncStatus(StrEnum):
    """Operational state of an ingestion source sync."""

    IDLE = "idle"
    SYNCING = "syncing"
    ERROR = "error"


class ProcessedEmailStatus(StrEnum):
    """Processing status for an ingested Gmail message."""

    PROCESSED = "processed"
    FAILED = "failed"
    SKIPPED = "skipped"
    PENDING = "pending"
