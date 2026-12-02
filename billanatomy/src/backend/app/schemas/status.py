"""Pydantic schemas for dynamic live system, vertical, service, and feature status."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import DetailLevel, ServiceStatus


class InfrastructureComponentStatus(BaseModel):
    """Live runtime status for a core infrastructure or security subsystem."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    status: Literal["operational", "partial", "degraded", "unavailable", "unconfigured"]
    summary: str
    details: dict[str, Any] = Field(default_factory=dict)


class DatabaseCollectionStats(BaseModel):
    """Live MongoDB document counts across registered BillAnatomy collections."""

    model_config = ConfigDict(extra="forbid")

    bills: int | None = None
    reviewed_bills: int | None = None
    processed_emails: int | None = None
    merchants: int | None = None
    sync_states: int | None = None
    oauth_credentials: int | None = None
    oauth_states: int | None = None


class DetailLevelStatus(BaseModel):
    """Live bill coverage counts grouped by parsing detail level."""

    model_config = ConfigDict(extra="forbid")

    id: DetailLevel
    label: str
    bill_count: int | None = None


class ServiceLiveStatus(BaseModel):
    """Live catalog, parser, sync readiness, and DB telemetry for a provider service."""

    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    vertical: str
    vertical_label: str
    color: str
    href: str
    rollout_wave: int
    rollout_status: ServiceStatus
    parser_ready: bool
    sync_ready: bool
    known_senders_count: int = Field(default=0, ge=0)
    bill_count: int | None = None
    total_spend: float | None = None
    processed_email_count: int | None = None
    last_bill_at: datetime | None = None
    operational_status: Literal[
        "operational",
        "awaiting_sync",
        "awaiting_parser",
        "coming_soon",
        "degraded",
    ]
    status_reason: str


class VerticalLiveStatus(BaseModel):
    """Live status and spending aggregates for a spending vertical."""

    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    color: str
    href: str
    target_pr: str
    operational_status: Literal["operational", "catalog_ready", "planned", "degraded"]
    status_reason: str
    active_services: list[str] = Field(default_factory=list)
    upcoming_services: list[str] = Field(default_factory=list)
    parsers_ready: int = Field(default=0, ge=0)
    total_catalog_services: int = Field(default=0, ge=0)
    api_ready: bool = False
    bill_count: int | None = None
    total_spend: float | None = None
    last_bill_at: datetime | None = None


class FeatureLiveStatus(BaseModel):
    """Dynamically introspected status of a platform feature or roadmap capability."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    category: Literal["core", "ingestion", "verticals", "analytics", "experience"]
    status: Literal["live", "partial", "planned", "degraded"]
    target_pr: str
    summary: str
    checks: list[str] = Field(default_factory=list)
    href: str | None = None


class StatusSummaryCounts(BaseModel):
    """High-level rollups computed from live vertical, service, and feature states."""

    model_config = ConfigDict(extra="forbid")

    verticals_total: int = Field(default=0, ge=0)
    verticals_with_active_catalog: int = Field(default=0, ge=0)
    verticals_with_data: int = Field(default=0, ge=0)
    services_total: int = Field(default=0, ge=0)
    services_active_wave: int = Field(default=0, ge=0)
    services_coming_soon: int = Field(default=0, ge=0)
    services_parsers_ready: int = Field(default=0, ge=0)
    features_total: int = Field(default=0, ge=0)
    features_live: int = Field(default=0, ge=0)
    features_partial: int = Field(default=0, ge=0)
    features_planned: int = Field(default=0, ge=0)


class SystemStatusResponse(BaseModel):
    """Comprehensive live status payload covering infra, verticals, services, and features."""

    model_config = ConfigDict(extra="forbid")

    overall_status: Literal["healthy", "degraded"]
    checked_at: datetime
    app_name: str
    version: str
    environment: str
    uptime_seconds: float = Field(default=0.0, ge=0.0)
    summary: StatusSummaryCounts
    infrastructure: list[InfrastructureComponentStatus] = Field(default_factory=list)
    database_collections: DatabaseCollectionStats = Field(
        default_factory=DatabaseCollectionStats
    )
    detail_levels: list[DetailLevelStatus] = Field(default_factory=list)
    verticals: list[VerticalLiveStatus] = Field(default_factory=list)
    services: list[ServiceLiveStatus] = Field(default_factory=list)
    features: list[FeatureLiveStatus] = Field(default_factory=list)
