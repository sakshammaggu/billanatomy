"""Pydantic aggregation and service catalog schemas."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.models.catalog import ServiceDefinition
from app.models.enums import ServiceStatus, Vertical


class VerticalSpendBucket(BaseModel):
    """Aggregated spend and fee totals for a spending vertical."""

    vertical: str
    total_spend: float = Field(default=0.0, ge=0.0)
    total_fees: float = Field(default=0.0, ge=0.0)
    bill_count: int = Field(default=0, ge=0)
    share_pct: float = Field(default=0.0, ge=0.0, le=100.0)


class ServiceSpendBucket(BaseModel):
    """Aggregated spend and fee totals for an individual service subsection."""

    service: str
    vertical: str
    total_spend: float = Field(default=0.0, ge=0.0)
    total_fees: float = Field(default=0.0, ge=0.0)
    total_discounts: float = Field(default=0.0, ge=0.0)
    bill_count: int = Field(default=0, ge=0)


class FeeBreakdownItem(BaseModel):
    """Aggregated amount for a specific hidden fee category."""

    fee_type: str
    label: str
    amount: float = Field(default=0.0, ge=0.0)
    share_pct: float = Field(default=0.0, ge=0.0, le=100.0)


class DetailCoverageSummary(BaseModel):
    """Coverage breakdown across full, totals-only, and needs-check bills."""

    full_count: int = Field(default=0, ge=0)
    totals_only_count: int = Field(default=0, ge=0)
    needs_check_count: int = Field(default=0, ge=0)
    total_count: int = Field(default=0, ge=0)
    full_coverage_pct: float = Field(default=0.0, ge=0.0, le=100.0)


class AggregationResponse(BaseModel):
    """Cross-vertical spending and hidden-fee aggregation summary."""

    total_spend: float = Field(default=0.0, ge=0.0)
    total_hidden_fees: float = Field(default=0.0, ge=0.0)
    total_taxes: float = Field(default=0.0, ge=0.0)
    total_discounts: float = Field(default=0.0, ge=0.0)
    net_fee_impact: float = 0.0
    bill_count: int = Field(default=0, ge=0)
    avg_order_value: float = Field(default=0.0, ge=0.0)
    detail_coverage: DetailCoverageSummary = Field(default_factory=DetailCoverageSummary)
    by_vertical: list[VerticalSpendBucket] = Field(default_factory=list)
    by_service: list[ServiceSpendBucket] = Field(default_factory=list)
    by_fee_type: list[FeeBreakdownItem] = Field(default_factory=list)


class ServiceCatalogItem(BaseModel):
    """Serialized metadata for a vertical's service subsection."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    label: str
    vertical: Vertical
    color: str
    status: ServiceStatus
    rollout_wave: int
    href: str
    is_active: bool

    @classmethod
    def from_definition(cls, definition: ServiceDefinition) -> ServiceCatalogItem:
        """Build DTO from a ServiceDefinition catalog entry."""
        return cls(
            id=definition.id.value,
            label=definition.label,
            vertical=definition.vertical,
            color=definition.color,
            status=definition.status,
            rollout_wave=definition.rollout_wave,
            href=definition.href,
            is_active=definition.is_active,
        )


class VerticalCatalogResponse(BaseModel):
    """Vertical metadata bundled with its ordered service subsections."""

    vertical: Vertical
    services: list[ServiceCatalogItem]
