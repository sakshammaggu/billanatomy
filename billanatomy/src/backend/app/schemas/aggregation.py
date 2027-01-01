"""Pydantic aggregation and service catalog schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.catalog import ServiceDefinition
from app.models.common import ObjectIdStr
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
    bill_count: int = Field(default=0, ge=0)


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
    total_tips: float = Field(default=0.0, ge=0.0)
    total_discounts: float = Field(default=0.0, ge=0.0)
    net_fee_impact: float = Field(
        default=0.0,
        description="total_discounts - total_hidden_fees (positive = net savings after fees).",
    )
    bill_count: int = Field(default=0, ge=0)
    avg_order_value: float = Field(default=0.0, ge=0.0)
    detail_coverage: DetailCoverageSummary = Field(default_factory=DetailCoverageSummary)
    by_vertical: list[VerticalSpendBucket] = Field(default_factory=list)
    by_service: list[ServiceSpendBucket] = Field(default_factory=list)
    by_fee_type: list[FeeBreakdownItem] = Field(default_factory=list)


class DiscountRealitySummary(BaseModel):
    """Comparison between discounts/cashback received and hidden fees paid."""

    total_discounts: float = Field(default=0.0, ge=0.0)
    coupon_discounts: float = Field(default=0.0, ge=0.0)
    cashback: float = Field(default=0.0, ge=0.0)
    other_discounts: float = Field(default=0.0, ge=0.0)
    total_hidden_fees: float = Field(default=0.0, ge=0.0)
    net_impact: float = Field(
        default=0.0,
        description="total_discounts - total_hidden_fees (negative means fees exceeded discounts).",
    )
    fees_exceeded_discounts: bool = False


class ServiceFeeBreakdown(BaseModel):
    """Hidden-fee and discount summary scoped to a single service."""

    service: str
    vertical: str
    total_spend: float = Field(default=0.0, ge=0.0)
    total_fees: float = Field(default=0.0, ge=0.0)
    fee_pct_of_spend: float = Field(default=0.0, ge=0.0, le=100.0)
    total_discounts: float = Field(default=0.0, ge=0.0)
    net_impact: float = 0.0
    bill_count: int = Field(default=0, ge=0)
    avg_fee_per_order: float = Field(default=0.0, ge=0.0)


class FeeOffenderBill(BaseModel):
    """Individual order whose hidden fees make up a disproportionate share of total spend."""

    bill_id: ObjectIdStr
    source_service: str
    vertical: str
    merchant_name: str
    canonical_merchant: str | None = None
    order_date: datetime
    order_date_has_time: bool = True
    total_paid: float = Field(default=0.0, ge=0.0)
    hidden_fees_total: float = Field(default=0.0, ge=0.0)
    fee_pct: float = Field(default=0.0, ge=0.0)
    top_fee_type: str | None = None
    top_fee_amount: float = Field(default=0.0, ge=0.0)


class FeeTrendPoint(BaseModel):
    """Monthly hidden-fee vs discount trend bucket."""

    period: str
    total_spend: float = Field(default=0.0, ge=0.0)
    total_hidden_fees: float = Field(default=0.0, ge=0.0)
    total_discounts: float = Field(default=0.0, ge=0.0)
    net_impact: float = 0.0
    fee_pct_of_spend: float = Field(default=0.0, ge=0.0)
    bill_count: int = Field(default=0, ge=0)


class FeeStatsResponse(BaseModel):
    """Comprehensive cross-app hidden-fee analysis for Hidden Costs analytics."""

    total_spend: float = Field(default=0.0, ge=0.0)
    total_hidden_fees: float = Field(default=0.0, ge=0.0)
    total_taxes: float = Field(default=0.0, ge=0.0)
    total_tips: float = Field(default=0.0, ge=0.0)
    hidden_fees_pct_of_spend: float = Field(default=0.0, ge=0.0)
    bill_count: int = Field(default=0, ge=0)
    bills_with_fees_count: int = Field(default=0, ge=0)
    offender_threshold_pct: float = Field(default=25.0, ge=0.0)
    offenders_total_count: int = Field(default=0, ge=0)
    by_fee_type: list[FeeBreakdownItem] = Field(default_factory=list)
    by_service: list[ServiceFeeBreakdown] = Field(default_factory=list)
    discount_reality: DiscountRealitySummary = Field(default_factory=DiscountRealitySummary)
    biggest_offenders: list[FeeOffenderBill] = Field(default_factory=list)
    monthly_trend: list[FeeTrendPoint] = Field(default_factory=list)


class MerchantStatItem(BaseModel):
    """Aggregated spend, order frequency, and rating summary for a merchant."""

    merchant: str
    raw_names: list[str] = Field(default_factory=list)
    services: list[str] = Field(default_factory=list)
    verticals: list[str] = Field(default_factory=list)
    order_count: int = Field(default=0, ge=0)
    total_spend: float = Field(default=0.0, ge=0.0)
    total_hidden_fees: float = Field(default=0.0, ge=0.0)
    total_discounts: float = Field(default=0.0, ge=0.0)
    avg_order_value: float = Field(default=0.0, ge=0.0)
    avg_rating: float | None = Field(default=None, ge=1.0, le=5.0)
    rated_count: int = Field(default=0, ge=0)
    last_order_date: datetime
    first_order_date: datetime


class MerchantStatsResponse(BaseModel):
    """Top merchants leaderboard and roll-up totals."""

    merchants: list[MerchantStatItem] = Field(default_factory=list)
    total_merchants: int = Field(default=0, ge=0)
    total_spend: float = Field(default=0.0, ge=0.0)
    total_orders: int = Field(default=0, ge=0)


class TimelineBucket(BaseModel):
    """Spend and fee totals for a single day, ISO week, or calendar month."""

    period: str
    period_start: datetime
    total_spend: float = Field(default=0.0, ge=0.0)
    total_hidden_fees: float = Field(default=0.0, ge=0.0)
    total_taxes: float = Field(default=0.0, ge=0.0)
    total_discounts: float = Field(default=0.0, ge=0.0)
    bill_count: int = Field(default=0, ge=0)
    avg_order_value: float = Field(default=0.0, ge=0.0)
    by_vertical: dict[str, float] = Field(default_factory=dict)
    by_service: dict[str, float] = Field(default_factory=dict)


class TimelineStatsResponse(BaseModel):
    """Chronological spending timeline response."""

    granularity: Literal["day", "week", "month"]
    points: list[TimelineBucket] = Field(default_factory=list)
    total_spend: float = Field(default=0.0, ge=0.0)
    total_hidden_fees: float = Field(default=0.0, ge=0.0)
    total_bills: int = Field(default=0, ge=0)


class RatingBucket(BaseModel):
    """Count of bills for a specific 1-5 star rating."""

    rating: int = Field(..., ge=1, le=5)
    count: int = Field(default=0, ge=0)
    share_pct: float = Field(default=0.0, ge=0.0, le=100.0)


class TagStatItem(BaseModel):
    """Spend and rating summary per user tag."""

    tag: str
    count: int = Field(default=0, ge=0)
    total_spend: float = Field(default=0.0, ge=0.0)
    avg_rating: float | None = Field(default=None, ge=1.0, le=5.0)


class MerchantRatingItem(BaseModel):
    """Aggregated rating leaderboard entry for a merchant."""

    merchant: str
    avg_rating: float = Field(..., ge=1.0, le=5.0)
    rated_count: int = Field(default=0, ge=0)
    order_count: int = Field(default=0, ge=0)
    total_spend: float = Field(default=0.0, ge=0.0)


class RatingsStatsResponse(BaseModel):
    """Aggregated user reviews, star ratings, and tag analytics."""

    total_bills: int = Field(default=0, ge=0)
    reviewed_count: int = Field(default=0, ge=0)
    rated_count: int = Field(default=0, ge=0)
    avg_rating: float | None = Field(default=None, ge=1.0, le=5.0)
    rating_distribution: list[RatingBucket] = Field(default_factory=list)
    top_tags: list[TagStatItem] = Field(default_factory=list)
    top_rated_merchants: list[MerchantRatingItem] = Field(default_factory=list)
    lowest_rated_merchants: list[MerchantRatingItem] = Field(default_factory=list)


class CostSplitItem(BaseModel):
    """Single segment in a vertical's 'where your money went' cost stack."""

    component: str
    label: str
    amount: float = Field(default=0.0, ge=0.0)
    share_pct: float = Field(default=0.0, ge=0.0, le=100.0)


class TopItemStat(BaseModel):
    """Aggregated purchase frequency and spend for a bill line item."""

    name: str
    total_quantity: int = Field(default=0, ge=0)
    order_count: int = Field(default=0, ge=0)
    total_spend: float = Field(default=0.0, ge=0.0)
    avg_unit_price: float = Field(default=0.0, ge=0.0)


class FoodVerticalMetrics(BaseModel):
    """Food-vertical specific analytics (Zomato / Swiggy)."""

    top_restaurants: list[MerchantStatItem] = Field(default_factory=list)
    top_dishes: list[TopItemStat] = Field(default_factory=list)
    coupon_usage_count: int = Field(default=0, ge=0)
    coupon_usage_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    avg_delivery_fee: float = Field(default=0.0, ge=0.0)
    avg_fee_per_order: float = Field(default=0.0, ge=0.0)


class HourlyRideStat(BaseModel):
    """Time-of-day ride spend and cost-per-km aggregation."""

    hour: int = Field(..., ge=0, le=23)
    ride_count: int = Field(default=0, ge=0)
    total_spend: float = Field(default=0.0, ge=0.0)
    total_distance_km: float = Field(default=0.0, ge=0.0)
    avg_cost_per_km: float | None = Field(default=None, ge=0.0)
    avg_fare: float = Field(default=0.0, ge=0.0)
    surge_total: float = Field(default=0.0, ge=0.0)


class FrequentRouteStat(BaseModel):
    """Frequent pickup-to-drop corridor summary."""

    pickup: str
    drop: str
    route_label: str
    ride_count: int = Field(default=0, ge=0)
    total_spend: float = Field(default=0.0, ge=0.0)
    avg_fare: float = Field(default=0.0, ge=0.0)
    avg_distance_km: float | None = Field(default=None, ge=0.0)
    surge_total: float = Field(default=0.0, ge=0.0)
    pickup_lat: float | None = None
    pickup_lng: float | None = None
    drop_lat: float | None = None
    drop_lng: float | None = None


class VehicleTypeStat(BaseModel):
    """Breakdown of rides by cab/auto/moto product."""

    vehicle_type: str
    ride_count: int = Field(default=0, ge=0)
    total_spend: float = Field(default=0.0, ge=0.0)
    avg_fare: float = Field(default=0.0, ge=0.0)
    total_distance_km: float = Field(default=0.0, ge=0.0)


class RidesVerticalMetrics(BaseModel):
    """Rides-vertical specific analytics (Uber / Rapido)."""

    total_distance_km: float = Field(default=0.0, ge=0.0)
    rides_with_distance_count: int = Field(default=0, ge=0)
    total_duration_minutes: int = Field(default=0, ge=0)
    avg_cost_per_km: float | None = Field(default=None, ge=0.0)
    avg_distance_km: float | None = Field(default=None, ge=0.0)
    total_surge_fee: float = Field(default=0.0, ge=0.0)
    surge_rides_count: int = Field(default=0, ge=0)
    surge_rides_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    cost_per_km_by_hour: list[HourlyRideStat] = Field(default_factory=list)
    frequent_routes: list[FrequentRouteStat] = Field(default_factory=list)
    vehicle_breakdown: list[VehicleTypeStat] = Field(default_factory=list)


class BasketHistogramBucket(BaseModel):
    """Order value distribution bin for quick commerce orders."""

    label: str
    min_amount: float = Field(..., ge=0.0)
    max_amount: float | None = Field(default=None, ge=0.0)
    order_count: int = Field(default=0, ge=0)
    total_spend: float = Field(default=0.0, ge=0.0)


class QuickCommerceVerticalMetrics(BaseModel):
    """Quick-commerce vertical analytics (Blinkit)."""

    orders_per_week: float = Field(default=0.0, ge=0.0)
    avg_basket_size: float = Field(default=0.0, ge=0.0)
    avg_items_per_order: float = Field(default=0.0, ge=0.0)
    small_cart_orders_count: int = Field(default=0, ge=0)
    small_cart_orders_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    total_small_cart_fees: float = Field(default=0.0, ge=0.0)
    avg_small_cart_fee: float = Field(default=0.0, ge=0.0)
    small_cart_avg_basket: float = Field(default=0.0, ge=0.0)
    total_handling_fees: float = Field(default=0.0, ge=0.0)
    total_delivery_fees: float = Field(default=0.0, ge=0.0)
    total_surge_fees: float = Field(default=0.0, ge=0.0)
    avg_fee_per_order: float = Field(default=0.0, ge=0.0)
    total_mrp_savings: float = Field(default=0.0, ge=0.0)
    most_bought_items: list[TopItemStat] = Field(default_factory=list)
    basket_histogram: list[BasketHistogramBucket] = Field(default_factory=list)


class EventTypeStat(BaseModel):
    """Spend and ticket count grouped by event category."""

    event_type: str
    booking_count: int = Field(default=0, ge=0)
    ticket_count: int = Field(default=0, ge=0)
    total_spend: float = Field(default=0.0, ge=0.0)
    convenience_fees: float = Field(default=0.0, ge=0.0)
    share_pct: float = Field(default=0.0, ge=0.0, le=100.0)


class VenueStat(BaseModel):
    """Spend and booking count grouped by venue/cinema."""

    venue: str
    booking_count: int = Field(default=0, ge=0)
    ticket_count: int = Field(default=0, ge=0)
    total_spend: float = Field(default=0.0, ge=0.0)
    convenience_fees: float = Field(default=0.0, ge=0.0)


class EventBookingFeeItem(BaseModel):
    """Per-booking convenience fee and tax breakdown for Events analytics."""

    bill_id: ObjectIdStr
    merchant_name: str
    event_type: str
    venue: str | None = None
    order_date: datetime
    order_date_has_time: bool = True
    ticket_count: int = Field(default=0, ge=0)
    total_paid: float = Field(default=0.0, ge=0.0)
    convenience_fee: float = Field(default=0.0, ge=0.0)
    taxes: float = Field(default=0.0, ge=0.0)
    fee_pct: float = Field(default=0.0, ge=0.0, le=100.0)


class EventsVerticalMetrics(BaseModel):
    """Events & entertainment vertical analytics (District / BookMyShow)."""

    total_bookings: int = Field(default=0, ge=0)
    total_tickets: int = Field(default=0, ge=0)
    total_convenience_fees: float = Field(default=0.0, ge=0.0)
    avg_convenience_fee: float = Field(default=0.0, ge=0.0)
    convenience_fee_pct_of_spend: float = Field(default=0.0, ge=0.0, le=100.0)
    bookings_with_conv_fee_count: int = Field(default=0, ge=0)
    max_convenience_fee: float = Field(default=0.0, ge=0.0)
    total_fnb_spend: float = Field(default=0.0, ge=0.0)
    bookings_with_fnb_count: int = Field(default=0, ge=0)
    spend_by_type: list[EventTypeStat] = Field(default_factory=list)
    top_venues: list[VenueStat] = Field(default_factory=list)
    booking_fee_breakdown: list[EventBookingFeeItem] = Field(default_factory=list)


class VerticalStatsResponse(BaseModel):
    """Vertical-specific KPI, cost-split, merchant, item, and domain metrics."""

    vertical: str
    vertical_label: str
    service_scope: str | None = None
    total_spend: float = Field(default=0.0, ge=0.0)
    total_hidden_fees: float = Field(default=0.0, ge=0.0)
    total_taxes: float = Field(default=0.0, ge=0.0)
    total_tips: float = Field(default=0.0, ge=0.0)
    total_discounts: float = Field(default=0.0, ge=0.0)
    net_fee_impact: float = 0.0
    bill_count: int = Field(default=0, ge=0)
    avg_order_value: float = Field(default=0.0, ge=0.0)
    fees_pct_of_spend: float = Field(default=0.0, ge=0.0)
    detail_coverage: DetailCoverageSummary = Field(default_factory=DetailCoverageSummary)
    by_service: list[ServiceSpendBucket] = Field(default_factory=list)
    cost_split: list[CostSplitItem] = Field(default_factory=list)
    top_merchants: list[MerchantStatItem] = Field(default_factory=list)
    top_items: list[TopItemStat] = Field(default_factory=list)
    food_insights: FoodVerticalMetrics | None = None
    rides_insights: RidesVerticalMetrics | None = None
    quick_commerce_insights: QuickCommerceVerticalMetrics | None = None
    events_insights: EventsVerticalMetrics | None = None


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
