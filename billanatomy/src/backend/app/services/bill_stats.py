"""Bill spending, hidden-fee, merchant, timeline, rating, and vertical analytics."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from app.models.bill import HIDDEN_FEE_FIELDS, Bill
from app.models.catalog import get_vertical_definition
from app.models.common import ensure_utc, normalize_vertical_slug, round_currency
from app.models.enums import DetailLevel, Vertical
from app.schemas.aggregation import (
    AggregationResponse,
    BasketHistogramBucket,
    CostSplitItem,
    DetailCoverageSummary,
    DiscountRealitySummary,
    EventBookingFeeItem,
    EventsVerticalMetrics,
    EventTypeStat,
    FeeBreakdownItem,
    FeeOffenderBill,
    FeeStatsResponse,
    FeeTrendPoint,
    FoodVerticalMetrics,
    FrequentRouteStat,
    HourlyRideStat,
    MerchantRatingItem,
    MerchantStatItem,
    MerchantStatsResponse,
    QuickCommerceVerticalMetrics,
    RatingBucket,
    RatingsStatsResponse,
    RidesVerticalMetrics,
    ServiceFeeBreakdown,
    ServiceSpendBucket,
    TagStatItem,
    TimelineBucket,
    TimelineStatsResponse,
    TopItemStat,
    VehicleTypeStat,
    VenueStat,
    VerticalSpendBucket,
    VerticalStatsResponse,
)
from app.schemas.bill import BillFilters
from app.services.bill_service import build_bill_query

MerchantSortField = Literal[
    "total_spend",
    "order_count",
    "avg_order_value",
    "last_order_date",
    "avg_rating",
]
TimelineGranularity = Literal["day", "week", "month"]

_HIDDEN_FEE_LABEL_MAP: dict[str, str] = {
    "delivery_fee": "Delivery Fee",
    "platform_fee": "Platform Fee",
    "handling_fee": "Handling Fee",
    "small_cart_fee": "Small Cart Fee",
    "packaging_fee": "Packaging Fee",
    "surge_fee": "Surge Fee",
    "convenience_fee": "Convenience Fee",
    "shipping_fee": "Shipping Fee",
    "other_charges": "Other Charges",
}
_HIDDEN_FEE_DEFS: tuple[tuple[str, str], ...] = tuple(
    (field_name, _HIDDEN_FEE_LABEL_MAP[field_name]) for field_name in HIDDEN_FEE_FIELDS
)
_HIDDEN_FEE_LABELS: dict[str, str] = dict(_HIDDEN_FEE_DEFS)

_COST_SPLIT_LABELS: dict[str, str] = {
    "base_items": "Items / Base Fare",
    **dict(_HIDDEN_FEE_DEFS),
    "taxes": "Taxes & GST",
    "tip": "Tips",
}

_BASKET_HISTOGRAM_BINS: tuple[tuple[str, float, float | None], ...] = (
    ("₹0–₹199", 0.0, 200.0),
    ("₹200–₹499", 200.0, 500.0),
    ("₹500–₹999", 500.0, 1000.0),
    ("₹1,000–₹1,999", 1000.0, 2000.0),
    ("₹2,000+", 2000.0, None),
)


def _clamp_pct(value: float) -> float:
    """Round a percentage to 2 decimals clamped cleanly to [0.0, 100.0]."""
    return min(100.0, max(0.0, round(value, 2)))


def _extract_doc_charges(doc: dict[str, Any]) -> tuple[dict[str, float], float, float, float]:
    """Extract normalized hidden-fee breakdown, total hidden fees, taxes, and tip."""
    raw_charges = doc.get("charges")
    charges = raw_charges if isinstance(raw_charges, dict) else {}
    fee_map: dict[str, float] = {}
    hidden_total = 0.0
    for key, _label in _HIDDEN_FEE_DEFS:
        amt = round_currency(float(charges.get(key) or 0.0))
        fee_map[key] = amt
        hidden_total += amt
    taxes = round_currency(float(charges.get("taxes") or 0.0))
    tip = round_currency(float(charges.get("tip") or 0.0))
    return fee_map, round_currency(hidden_total), taxes, tip


def _extract_doc_discounts(doc: dict[str, Any]) -> tuple[float, float, float, float]:
    """Return (total_discount, coupon_discount, cashback, other_discount) from a raw bill doc."""
    raw_discounts = doc.get("discounts")
    discounts = raw_discounts if isinstance(raw_discounts, dict) else {}
    coupon = round_currency(float(discounts.get("coupon_discount") or 0.0))
    cashback = round_currency(float(discounts.get("cashback") or 0.0))
    other = round_currency(float(discounts.get("other_discount") or 0.0))
    total = round_currency(float(discounts.get("total_discount") or 0.0))
    if total == 0.0 and (coupon + cashback + other) > 0.0:
        total = round_currency(coupon + cashback + other)
    return total, coupon, cashback, other


async def _aggregate_summary_rows(query: dict[str, Any]) -> list[dict[str, Any]]:
    """Run an indexed $match + $group pipeline aggregating spend, fees, discounts, and detail."""
    bills_col = Bill.get_pymongo_collection()
    pipeline: list[dict[str, Any]] = []
    if query:
        pipeline.append({"$match": query})
    pipeline.append(
        {
            "$group": {
                "_id": {
                    "service": "$source_service",
                    "vertical": "$vertical",
                    "detail_level": "$detail_level",
                },
                "bill_count": {"$sum": 1},
                "total_spend": {"$sum": "$total_paid"},
                "delivery_fee": {"$sum": "$charges.delivery_fee"},
                "platform_fee": {"$sum": "$charges.platform_fee"},
                "handling_fee": {"$sum": "$charges.handling_fee"},
                "small_cart_fee": {"$sum": "$charges.small_cart_fee"},
                "packaging_fee": {"$sum": "$charges.packaging_fee"},
                "surge_fee": {"$sum": "$charges.surge_fee"},
                "convenience_fee": {"$sum": "$charges.convenience_fee"},
                "shipping_fee": {"$sum": "$charges.shipping_fee"},
                "other_charges": {"$sum": "$charges.other_charges"},
                "taxes": {"$sum": "$charges.taxes"},
                "tip": {"$sum": "$charges.tip"},
                "total_discount": {"$sum": "$discounts.total_discount"},
                "coupon_discount": {"$sum": "$discounts.coupon_discount"},
                "cashback": {"$sum": "$discounts.cashback"},
                "other_discount": {"$sum": "$discounts.other_discount"},
            }
        }
    )
    cursor = await bills_col.aggregate(pipeline)
    return await cursor.to_list(length=None)


async def _fetch_projected_bills(
    query: dict[str, Any],
    projection: dict[str, int],
) -> list[dict[str, Any]]:
    """Fetch projected raw MongoDB bill documents matching an indexed filter query."""
    bills_col = Bill.get_pymongo_collection()
    return await bills_col.find(query, projection=projection).to_list(length=None)


def _summarize_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Fold grouped MongoDB summary rows into totals, detail coverage, vertical/service buckets, and fee totals."""
    total_spend = 0.0
    total_hidden_fees = 0.0
    total_taxes = 0.0
    total_tips = 0.0
    total_discounts = 0.0
    coupon_discounts = 0.0
    cashback_total = 0.0
    other_discounts = 0.0
    bill_count = 0

    full_count = 0
    totals_only_count = 0
    needs_check_count = 0

    fee_totals: dict[str, float] = {key: 0.0 for key, _ in _HIDDEN_FEE_DEFS}
    vertical_acc: dict[str, dict[str, Any]] = {}
    service_acc: dict[tuple[str, str], dict[str, Any]] = {}

    for row in rows:
        gid = row.get("_id") or {}
        service = str(gid.get("service") or "other").strip().lower()
        vertical = str(gid.get("vertical") or "other").strip().lower()
        detail = str(gid.get("detail_level") or "").strip().lower()

        count = int(row.get("bill_count") or 0)
        spend = round_currency(float(row.get("total_spend") or 0.0))
        taxes = round_currency(float(row.get("taxes") or 0.0))
        tip = round_currency(float(row.get("tip") or 0.0))
        discounts = round_currency(float(row.get("total_discount") or 0.0))
        coupon = round_currency(float(row.get("coupon_discount") or 0.0))
        cashback = round_currency(float(row.get("cashback") or 0.0))
        other_disc = round_currency(float(row.get("other_discount") or 0.0))

        row_hidden = 0.0
        for key, _label in _HIDDEN_FEE_DEFS:
            amt = round_currency(float(row.get(key) or 0.0))
            fee_totals[key] = round_currency(fee_totals[key] + amt)
            row_hidden += amt
        row_hidden = round_currency(row_hidden)

        bill_count += count
        total_spend = round_currency(total_spend + spend)
        total_hidden_fees = round_currency(total_hidden_fees + row_hidden)
        total_taxes = round_currency(total_taxes + taxes)
        total_tips = round_currency(total_tips + tip)
        total_discounts = round_currency(total_discounts + discounts)
        coupon_discounts = round_currency(coupon_discounts + coupon)
        cashback_total = round_currency(cashback_total + cashback)
        other_discounts = round_currency(other_discounts + other_disc)

        if detail == DetailLevel.FULL.value:
            full_count += count
        elif detail == DetailLevel.TOTALS_ONLY.value:
            totals_only_count += count
        elif detail == DetailLevel.PARSED_NEEDS_CHECK.value:
            needs_check_count += count

        v_bucket = vertical_acc.setdefault(
            vertical,
            {"vertical": vertical, "total_spend": 0.0, "total_fees": 0.0, "bill_count": 0},
        )
        v_bucket["total_spend"] = round_currency(v_bucket["total_spend"] + spend)
        v_bucket["total_fees"] = round_currency(v_bucket["total_fees"] + row_hidden)
        v_bucket["bill_count"] += count

        s_bucket = service_acc.setdefault(
            (service, vertical),
            {
                "service": service,
                "vertical": vertical,
                "total_spend": 0.0,
                "total_fees": 0.0,
                "total_discounts": 0.0,
                "bill_count": 0,
            },
        )
        s_bucket["total_spend"] = round_currency(s_bucket["total_spend"] + spend)
        s_bucket["total_fees"] = round_currency(s_bucket["total_fees"] + row_hidden)
        s_bucket["total_discounts"] = round_currency(s_bucket["total_discounts"] + discounts)
        s_bucket["bill_count"] += count

    by_vertical = sorted(
        (
            VerticalSpendBucket(
                vertical=item["vertical"],
                total_spend=item["total_spend"],
                total_fees=item["total_fees"],
                bill_count=item["bill_count"],
                share_pct=_clamp_pct((item["total_spend"] / total_spend) * 100.0)
                if total_spend > 0
                else 0.0,
            )
            for item in vertical_acc.values()
        ),
        key=lambda b: (-b.total_spend, -b.bill_count, b.vertical),
    )

    by_service = sorted(
        (
            ServiceSpendBucket(**item)
            for item in service_acc.values()
        ),
        key=lambda b: (-b.total_spend, -b.bill_count, b.service),
    )

    by_fee_type = sorted(
        (
            FeeBreakdownItem(
                fee_type=key,
                label=_HIDDEN_FEE_LABELS[key],
                amount=amt,
                share_pct=_clamp_pct((amt / total_hidden_fees) * 100.0)
                if total_hidden_fees > 0
                else 0.0,
            )
            for key, amt in fee_totals.items()
            if amt > 0.0
        ),
        key=lambda item: (-item.amount, item.fee_type),
    )

    detail_coverage = DetailCoverageSummary(
        full_count=full_count,
        totals_only_count=totals_only_count,
        needs_check_count=needs_check_count,
        total_count=bill_count,
        full_coverage_pct=_clamp_pct((full_count / bill_count) * 100.0)
        if bill_count > 0
        else 0.0,
    )

    return {
        "total_spend": total_spend,
        "total_hidden_fees": total_hidden_fees,
        "total_taxes": total_taxes,
        "total_tips": total_tips,
        "total_discounts": total_discounts,
        "coupon_discounts": coupon_discounts,
        "cashback": cashback_total,
        "other_discounts": other_discounts,
        "net_fee_impact": round_currency(total_discounts - total_hidden_fees),
        "bill_count": bill_count,
        "avg_order_value": round_currency(total_spend / bill_count) if bill_count > 0 else 0.0,
        "detail_coverage": detail_coverage,
        "by_vertical": by_vertical,
        "by_service": by_service,
        "by_fee_type": by_fee_type,
        "fee_totals": fee_totals,
    }


def _aggregate_merchants_from_docs(docs: list[dict[str, Any]]) -> list[MerchantStatItem]:
    """Group bill docs by normalized canonical or raw merchant name."""
    groups: dict[str, dict[str, Any]] = {}
    for doc in docs:
        canonical = str(doc.get("canonical_merchant") or "").strip()
        raw_name = str(doc.get("merchant_name") or "").strip()
        display = canonical or raw_name or "Unknown Merchant"
        key = display.lower()

        order_date = ensure_utc(doc["order_date"])
        total_paid = round_currency(float(doc.get("total_paid") or 0.0))
        _fee_map, hidden_fees, _taxes, _tip = _extract_doc_charges(doc)
        total_discount, _c, _cb, _od = _extract_doc_discounts(doc)
        rating = doc.get("user_rating")

        bucket = groups.get(key)
        if bucket is None:
            bucket = {
                "merchant": display,
                "canonical_preferred": bool(canonical),
                "raw_names": set(),
                "services": set(),
                "verticals": set(),
                "order_count": 0,
                "total_spend": 0.0,
                "total_hidden_fees": 0.0,
                "total_discounts": 0.0,
                "rating_sum": 0,
                "rated_count": 0,
                "first_order_date": order_date,
                "last_order_date": order_date,
            }
            groups[key] = bucket
        elif canonical and not bucket["canonical_preferred"]:
            bucket["merchant"] = canonical
            bucket["canonical_preferred"] = True

        if raw_name:
            bucket["raw_names"].add(raw_name)
        service = str(doc.get("source_service") or "").strip().lower()
        vertical = str(doc.get("vertical") or "").strip().lower()
        if service:
            bucket["services"].add(service)
        if vertical:
            bucket["verticals"].add(vertical)

        bucket["order_count"] += 1
        bucket["total_spend"] = round_currency(bucket["total_spend"] + total_paid)
        bucket["total_hidden_fees"] = round_currency(bucket["total_hidden_fees"] + hidden_fees)
        bucket["total_discounts"] = round_currency(bucket["total_discounts"] + total_discount)
        if isinstance(rating, (int, float)) and 1 <= int(rating) <= 5:
            bucket["rating_sum"] += int(rating)
            bucket["rated_count"] += 1
        if order_date < bucket["first_order_date"]:
            bucket["first_order_date"] = order_date
        if order_date > bucket["last_order_date"]:
            bucket["last_order_date"] = order_date

    results: list[MerchantStatItem] = []
    for bucket in groups.values():
        count = bucket["order_count"]
        rated = bucket["rated_count"]
        results.append(
            MerchantStatItem(
                merchant=bucket["merchant"],
                raw_names=sorted(bucket["raw_names"]),
                services=sorted(bucket["services"]),
                verticals=sorted(bucket["verticals"]),
                order_count=count,
                total_spend=bucket["total_spend"],
                total_hidden_fees=bucket["total_hidden_fees"],
                total_discounts=bucket["total_discounts"],
                avg_order_value=round_currency(bucket["total_spend"] / count) if count else 0.0,
                avg_rating=round(bucket["rating_sum"] / rated, 2) if rated > 0 else None,
                rated_count=rated,
                last_order_date=bucket["last_order_date"],
                first_order_date=bucket["first_order_date"],
            )
        )
    return results


def _aggregate_top_items_from_docs(
    docs: list[dict[str, Any]],
    *,
    limit: int = 15,
) -> list[TopItemStat]:
    """Aggregate line items across bills by normalized item name."""
    item_acc: dict[str, dict[str, Any]] = {}
    for doc in docs:
        items = doc.get("items") or []
        seen_in_order: set[str] = set()
        for item in items:
            if not isinstance(item, dict):
                continue
            raw_name = str(item.get("name") or "").strip()
            if not raw_name:
                continue
            key = raw_name.lower()
            qty = max(1, int(item.get("quantity") or 1))
            line_total = round_currency(float(item.get("line_total") or 0.0))

            entry = item_acc.setdefault(
                key,
                {
                    "name": raw_name,
                    "total_quantity": 0,
                    "order_count": 0,
                    "total_spend": 0.0,
                },
            )
            entry["total_quantity"] += qty
            entry["total_spend"] = round_currency(entry["total_spend"] + line_total)
            if key not in seen_in_order:
                entry["order_count"] += 1
                seen_in_order.add(key)

    ranked = sorted(
        (
            TopItemStat(
                name=val["name"],
                total_quantity=val["total_quantity"],
                order_count=val["order_count"],
                total_spend=val["total_spend"],
                avg_unit_price=round_currency(val["total_spend"] / val["total_quantity"])
                if val["total_quantity"] > 0
                else 0.0,
            )
            for val in item_acc.values()
        ),
        key=lambda item: (-item.total_quantity, -item.total_spend, item.name.lower()),
    )
    return ranked[:limit]


async def get_overview_stats(filters: BillFilters | None = None) -> AggregationResponse:
    """Compute cross-vertical KPI, detail coverage, vertical/service share, and fee totals."""
    query = build_bill_query(filters)
    rows = await _aggregate_summary_rows(query)
    summary = _summarize_rows(rows)
    return AggregationResponse(
        total_spend=summary["total_spend"],
        total_hidden_fees=summary["total_hidden_fees"],
        total_taxes=summary["total_taxes"],
        total_tips=summary["total_tips"],
        total_discounts=summary["total_discounts"],
        net_fee_impact=summary["net_fee_impact"],
        bill_count=summary["bill_count"],
        avg_order_value=summary["avg_order_value"],
        detail_coverage=summary["detail_coverage"],
        by_vertical=summary["by_vertical"],
        by_service=summary["by_service"],
        by_fee_type=summary["by_fee_type"],
    )


async def get_fee_stats(
    filters: BillFilters | None = None,
    *,
    offender_threshold_pct: float = 25.0,
    offenders_limit: int = 10,
    tz_offset_minutes: int = 0,
) -> FeeStatsResponse:
    """Compute Hidden Costs fee breakdowns, discount reality check, offenders, and monthly trend."""
    query = build_bill_query(filters)
    rows = await _aggregate_summary_rows(query)
    summary = _summarize_rows(rows)

    docs = await _fetch_projected_bills(
        query,
        {
            "source_service": 1,
            "vertical": 1,
            "merchant_name": 1,
            "canonical_merchant": 1,
            "order_date": 1,
            "total_paid": 1,
            "charges": 1,
            "discounts": 1,
            "metadata.order_date_has_time": 1,
        },
    )

    bills_with_fees_count = 0
    fee_bill_counts: dict[str, int] = {key: 0 for key, _ in _HIDDEN_FEE_DEFS}
    service_discounts: dict[tuple[str, str], float] = defaultdict(float)
    total_discounts_acc = 0.0
    coupon_discounts_acc = 0.0
    cashback_acc = 0.0
    other_discounts_acc = 0.0
    offenders: list[FeeOffenderBill] = []
    trend_acc: dict[str, dict[str, Any]] = {}
    offset_delta = timedelta(minutes=tz_offset_minutes)

    for doc in docs:
        service_key = str(doc.get("source_service") or "other").strip().lower()
        vertical_key = str(doc.get("vertical") or "other").strip().lower()
        total_paid = round_currency(float(doc.get("total_paid") or 0.0))
        fee_map, hidden_fees, _taxes, _tip = _extract_doc_charges(doc)
        total_discount, coupon_disc, cashback_disc, other_disc = _extract_doc_discounts(doc)
        order_date = ensure_utc(doc["order_date"])
        meta = doc.get("metadata")
        metadata = meta if isinstance(meta, dict) else {}
        has_time = bool(metadata.get("order_date_has_time", True))

        total_discounts_acc = round_currency(total_discounts_acc + total_discount)
        coupon_discounts_acc = round_currency(coupon_discounts_acc + coupon_disc)
        cashback_acc = round_currency(cashback_acc + cashback_disc)
        other_discounts_acc = round_currency(other_discounts_acc + other_disc)
        service_discounts[(service_key, vertical_key)] = round_currency(
            service_discounts[(service_key, vertical_key)] + total_discount
        )

        if hidden_fees > 0.0:
            bills_with_fees_count += 1
        for key, amt in fee_map.items():
            if amt > 0.0:
                fee_bill_counts[key] += 1

        if total_paid > 0.0 and hidden_fees > 0.0:
            fee_pct = round((hidden_fees / total_paid) * 100.0, 2)
            if fee_pct >= offender_threshold_pct:
                top_key, top_amt = max(fee_map.items(), key=lambda kv: kv[1])
                offenders.append(
                    FeeOffenderBill(
                        bill_id=str(doc["_id"]),
                        source_service=service_key,
                        vertical=vertical_key,
                        merchant_name=str(doc.get("merchant_name") or "Unknown"),
                        canonical_merchant=doc.get("canonical_merchant"),
                        order_date=order_date,
                        order_date_has_time=has_time,
                        total_paid=total_paid,
                        hidden_fees_total=hidden_fees,
                        fee_pct=fee_pct,
                        top_fee_type=top_key if top_amt > 0 else None,
                        top_fee_amount=top_amt,
                    )
                )

        local_dt = order_date + offset_delta
        period = local_dt.strftime("%Y-%m")
        t_bucket = trend_acc.setdefault(
            period,
            {
                "period": period,
                "total_spend": 0.0,
                "total_hidden_fees": 0.0,
                "total_discounts": 0.0,
                "bill_count": 0,
            },
        )
        t_bucket["total_spend"] = round_currency(t_bucket["total_spend"] + total_paid)
        t_bucket["total_hidden_fees"] = round_currency(t_bucket["total_hidden_fees"] + hidden_fees)
        t_bucket["total_discounts"] = round_currency(t_bucket["total_discounts"] + total_discount)
        t_bucket["bill_count"] += 1

    offenders.sort(key=lambda item: (-item.fee_pct, -item.hidden_fees_total, item.bill_id))
    offenders_total_count = len(offenders)
    offenders = offenders[:offenders_limit]

    monthly_trend = [
        FeeTrendPoint(
            period=item["period"],
            total_spend=item["total_spend"],
            total_hidden_fees=item["total_hidden_fees"],
            total_discounts=item["total_discounts"],
            net_impact=round_currency(item["total_discounts"] - item["total_hidden_fees"]),
            fee_pct_of_spend=round((item["total_hidden_fees"] / item["total_spend"]) * 100.0, 2)
            if item["total_spend"] > 0
            else 0.0,
            bill_count=item["bill_count"],
        )
        for item in sorted(trend_acc.values(), key=lambda x: x["period"])
    ]

    by_fee_type = [
        item.model_copy(update={"bill_count": fee_bill_counts.get(item.fee_type, 0)})
        for item in summary["by_fee_type"]
    ]

    by_service = [
        ServiceFeeBreakdown(
            service=bucket.service,
            vertical=bucket.vertical,
            total_spend=bucket.total_spend,
            total_fees=bucket.total_fees,
            fee_pct_of_spend=_clamp_pct((bucket.total_fees / bucket.total_spend) * 100.0)
            if bucket.total_spend > 0
            else 0.0,
            total_discounts=service_discounts.get(
                (bucket.service, bucket.vertical), bucket.total_discounts
            ),
            net_impact=round_currency(
                service_discounts.get((bucket.service, bucket.vertical), bucket.total_discounts)
                - bucket.total_fees
            ),
            bill_count=bucket.bill_count,
            avg_fee_per_order=round_currency(bucket.total_fees / bucket.bill_count)
            if bucket.bill_count > 0
            else 0.0,
        )
        for bucket in sorted(
            summary["by_service"],
            key=lambda b: (-b.total_fees, -b.total_spend, b.service),
        )
    ]

    total_spend = summary["total_spend"]
    total_hidden_fees = summary["total_hidden_fees"]
    discount_reality = DiscountRealitySummary(
        total_discounts=total_discounts_acc,
        coupon_discounts=coupon_discounts_acc,
        cashback=cashback_acc,
        other_discounts=other_discounts_acc,
        total_hidden_fees=total_hidden_fees,
        net_impact=round_currency(total_discounts_acc - total_hidden_fees),
        fees_exceeded_discounts=total_hidden_fees > total_discounts_acc,
    )

    return FeeStatsResponse(
        total_spend=total_spend,
        total_hidden_fees=total_hidden_fees,
        total_taxes=summary["total_taxes"],
        total_tips=summary["total_tips"],
        hidden_fees_pct_of_spend=round((total_hidden_fees / total_spend) * 100.0, 2)
        if total_spend > 0
        else 0.0,
        bill_count=summary["bill_count"],
        bills_with_fees_count=bills_with_fees_count,
        offender_threshold_pct=offender_threshold_pct,
        offenders_total_count=offenders_total_count,
        by_fee_type=by_fee_type,
        by_service=by_service,
        discount_reality=discount_reality,
        biggest_offenders=offenders,
        monthly_trend=monthly_trend,
    )


async def get_merchant_stats(
    filters: BillFilters | None = None,
    *,
    limit: int = 20,
    sort_by: MerchantSortField = "total_spend",
) -> MerchantStatsResponse:
    """Aggregate spending, order counts, fees, and ratings per canonical merchant."""
    query = build_bill_query(filters)
    docs = await _fetch_projected_bills(
        query,
        {
            "merchant_name": 1,
            "canonical_merchant": 1,
            "source_service": 1,
            "vertical": 1,
            "total_paid": 1,
            "charges": 1,
            "discounts": 1,
            "user_rating": 1,
            "order_date": 1,
        },
    )
    all_merchants = _aggregate_merchants_from_docs(docs)

    def _sort_key(item: MerchantStatItem) -> tuple[Any, ...]:
        if sort_by == "order_count":
            return (-item.order_count, -item.total_spend, item.merchant.lower())
        if sort_by == "avg_order_value":
            return (-item.avg_order_value, -item.total_spend, item.merchant.lower())
        if sort_by == "last_order_date":
            return (-item.last_order_date.timestamp(), -item.total_spend, item.merchant.lower())
        if sort_by == "avg_rating":
            has_rating = 0 if item.avg_rating is not None else 1
            rating_val = -(item.avg_rating or 0.0)
            return (has_rating, rating_val, -item.order_count, item.merchant.lower())
        return (-item.total_spend, -item.order_count, item.merchant.lower())

    all_merchants.sort(key=_sort_key)
    total_spend = round_currency(sum(m.total_spend for m in all_merchants))
    total_orders = sum(m.order_count for m in all_merchants)

    return MerchantStatsResponse(
        merchants=all_merchants[:limit],
        total_merchants=len(all_merchants),
        total_spend=total_spend,
        total_orders=total_orders,
    )


def _bucket_period_info(
    order_date: datetime,
    granularity: TimelineGranularity,
    tz_offset_minutes: int,
) -> tuple[str, datetime]:
    """Compute period key and UTC start timestamp for day, ISO week, or month bucketing."""
    offset = timedelta(minutes=tz_offset_minutes)
    local_dt = order_date + offset
    if granularity == "day":
        local_start = datetime(local_dt.year, local_dt.month, local_dt.day, tzinfo=timezone.utc)
        key = local_start.strftime("%Y-%m-%d")
    elif granularity == "week":
        iso_year, iso_week, _iso_day = local_dt.isocalendar()
        local_monday = datetime.fromisocalendar(iso_year, iso_week, 1).replace(tzinfo=timezone.utc)
        local_start = local_monday
        key = f"{iso_year}-W{iso_week:02d}"
    else:
        local_start = datetime(local_dt.year, local_dt.month, 1, tzinfo=timezone.utc)
        key = local_start.strftime("%Y-%m")
    return key, local_start - offset


async def get_timeline_stats(
    filters: BillFilters | None = None,
    *,
    granularity: TimelineGranularity = "month",
    tz_offset_minutes: int = 0,
) -> TimelineStatsResponse:
    """Aggregate spending, fees, taxes, discounts, and vertical/service splits over time."""
    query = build_bill_query(filters)
    docs = await _fetch_projected_bills(
        query,
        {
            "order_date": 1,
            "total_paid": 1,
            "charges": 1,
            "discounts": 1,
            "source_service": 1,
            "vertical": 1,
        },
    )

    buckets: dict[str, dict[str, Any]] = {}
    total_spend = 0.0
    total_hidden_fees = 0.0

    for doc in docs:
        order_date = ensure_utc(doc["order_date"])
        period, period_start = _bucket_period_info(order_date, granularity, tz_offset_minutes)
        spend = round_currency(float(doc.get("total_paid") or 0.0))
        _fee_map, hidden_fees, taxes, _tip = _extract_doc_charges(doc)
        total_discount, _c, _cb, _od = _extract_doc_discounts(doc)
        service = str(doc.get("source_service") or "other").strip().lower()
        vertical = str(doc.get("vertical") or "other").strip().lower()

        bucket = buckets.setdefault(
            period,
            {
                "period": period,
                "period_start": period_start,
                "total_spend": 0.0,
                "total_hidden_fees": 0.0,
                "total_taxes": 0.0,
                "total_discounts": 0.0,
                "bill_count": 0,
                "by_vertical": defaultdict(float),
                "by_service": defaultdict(float),
            },
        )
        bucket["total_spend"] = round_currency(bucket["total_spend"] + spend)
        bucket["total_hidden_fees"] = round_currency(bucket["total_hidden_fees"] + hidden_fees)
        bucket["total_taxes"] = round_currency(bucket["total_taxes"] + taxes)
        bucket["total_discounts"] = round_currency(bucket["total_discounts"] + total_discount)
        bucket["bill_count"] += 1
        bucket["by_vertical"][vertical] = round_currency(bucket["by_vertical"][vertical] + spend)
        bucket["by_service"][service] = round_currency(bucket["by_service"][service] + spend)

        total_spend = round_currency(total_spend + spend)
        total_hidden_fees = round_currency(total_hidden_fees + hidden_fees)

    points = [
        TimelineBucket(
            period=val["period"],
            period_start=val["period_start"],
            total_spend=val["total_spend"],
            total_hidden_fees=val["total_hidden_fees"],
            total_taxes=val["total_taxes"],
            total_discounts=val["total_discounts"],
            bill_count=val["bill_count"],
            avg_order_value=round_currency(val["total_spend"] / val["bill_count"])
            if val["bill_count"] > 0
            else 0.0,
            by_vertical=dict(sorted(val["by_vertical"].items())),
            by_service=dict(sorted(val["by_service"].items())),
        )
        for val in sorted(buckets.values(), key=lambda b: b["period_start"])
    ]

    return TimelineStatsResponse(
        granularity=granularity,
        points=points,
        total_spend=total_spend,
        total_hidden_fees=total_hidden_fees,
        total_bills=len(docs),
    )


async def get_ratings_stats(
    filters: BillFilters | None = None,
    *,
    limit: int = 10,
) -> RatingsStatsResponse:
    """Aggregate user ratings, review completion, tag counts, and top/worst rated merchants."""
    query = build_bill_query(filters)
    docs = await _fetch_projected_bills(
        query,
        {
            "merchant_name": 1,
            "canonical_merchant": 1,
            "source_service": 1,
            "vertical": 1,
            "total_paid": 1,
            "charges": 1,
            "discounts": 1,
            "order_date": 1,
            "user_rating": 1,
            "user_tags": 1,
            "is_reviewed": 1,
        },
    )

    reviewed_count = 0
    rating_counts = {star: 0 for star in range(1, 6)}
    rating_sum = 0
    rated_count = 0
    tag_acc: dict[str, dict[str, Any]] = {}

    for doc in docs:
        if doc.get("is_reviewed"):
            reviewed_count += 1
        spend = round_currency(float(doc.get("total_paid") or 0.0))
        raw_rating = doc.get("user_rating")
        rating: int | None = (
            int(raw_rating)
            if isinstance(raw_rating, (int, float)) and 1 <= int(raw_rating) <= 5
            else None
        )
        if rating is not None:
            rating_counts[rating] += 1
            rating_sum += rating
            rated_count += 1

        for raw_tag in doc.get("user_tags") or []:
            tag = str(raw_tag).strip().lower()
            if not tag:
                continue
            entry = tag_acc.setdefault(
                tag,
                {"tag": tag, "count": 0, "total_spend": 0.0, "rating_sum": 0, "rated_count": 0},
            )
            entry["count"] += 1
            entry["total_spend"] = round_currency(entry["total_spend"] + spend)
            if rating is not None:
                entry["rating_sum"] += rating
                entry["rated_count"] += 1

    rating_distribution = [
        RatingBucket(
            rating=star,
            count=rating_counts[star],
            share_pct=_clamp_pct((rating_counts[star] / rated_count) * 100.0)
            if rated_count > 0
            else 0.0,
        )
        for star in range(5, 0, -1)
    ]

    top_tags = sorted(
        (
            TagStatItem(
                tag=val["tag"],
                count=val["count"],
                total_spend=val["total_spend"],
                avg_rating=round(val["rating_sum"] / val["rated_count"], 2)
                if val["rated_count"] > 0
                else None,
            )
            for val in tag_acc.values()
        ),
        key=lambda t: (-t.count, -t.total_spend, t.tag),
    )[:limit]

    merchant_stats = _aggregate_merchants_from_docs(docs)
    rated_merchants = [
        MerchantRatingItem(
            merchant=m.merchant,
            avg_rating=m.avg_rating,
            rated_count=m.rated_count,
            order_count=m.order_count,
            total_spend=m.total_spend,
        )
        for m in merchant_stats
        if m.avg_rating is not None
    ]
    top_rated = sorted(
        rated_merchants,
        key=lambda m: (-m.avg_rating, -m.rated_count, -m.total_spend, m.merchant.lower()),
    )[:limit]
    lowest_rated = sorted(
        rated_merchants,
        key=lambda m: (m.avg_rating, -m.rated_count, -m.total_spend, m.merchant.lower()),
    )[:limit]

    return RatingsStatsResponse(
        total_bills=len(docs),
        reviewed_count=reviewed_count,
        rated_count=rated_count,
        avg_rating=round(rating_sum / rated_count, 2) if rated_count > 0 else None,
        rating_distribution=rating_distribution,
        top_tags=top_tags,
        top_rated_merchants=top_rated,
        lowest_rated_merchants=lowest_rated,
    )


def _build_cost_split(
    docs: list[dict[str, Any]],
    summary: dict[str, Any],
) -> list[CostSplitItem]:
    """Build 'where your money went' gross stack across base items/fare, fees, taxes, and tips."""
    base_items_total = 0.0
    for doc in docs:
        items = doc.get("items") or []
        _fee_map, hidden_fees, taxes, tip = _extract_doc_charges(doc)
        if items:
            doc_items_sum = sum(
                float(it.get("line_total") or 0.0)
                for it in items
                if isinstance(it, dict)
            )
            base_items_total = round_currency(base_items_total + doc_items_sum)
        else:
            total_paid = float(doc.get("total_paid") or 0.0)
            total_discount, coupon_discount, cashback, other_discount = _extract_doc_discounts(doc)
            upfront_discount = (
                round_currency(coupon_discount + other_discount)
                if (coupon_discount + other_discount) > 0.0
                else round_currency(max(0.0, total_discount - cashback))
            )
            inferred_base = max(0.0, total_paid + upfront_discount - hidden_fees - taxes - tip)
            base_items_total = round_currency(base_items_total + inferred_base)

    components: list[tuple[str, float]] = [("base_items", base_items_total)]
    fee_totals: dict[str, float] = summary["fee_totals"]
    charge_pairs = [
        (key, fee_totals[key])
        for key, _label in _HIDDEN_FEE_DEFS
        if fee_totals[key] > 0.0
    ]
    charge_pairs.sort(key=lambda kv: (-kv[1], kv[0]))
    components.extend(charge_pairs)
    if summary["total_taxes"] > 0.0:
        components.append(("taxes", summary["total_taxes"]))
    if summary["total_tips"] > 0.0:
        components.append(("tip", summary["total_tips"]))

    gross_total = round_currency(sum(amt for _key, amt in components))
    return [
        CostSplitItem(
            component=key,
            label=_COST_SPLIT_LABELS[key],
            amount=amt,
            share_pct=_clamp_pct((amt / gross_total) * 100.0) if gross_total > 0 else 0.0,
        )
        for key, amt in components
        if amt > 0.0
    ]


def _build_food_insights(
    docs: list[dict[str, Any]],
    summary: dict[str, Any],
    top_merchants: list[MerchantStatItem],
    top_items: list[TopItemStat],
) -> FoodVerticalMetrics:
    coupon_orders = 0
    for doc in docs:
        total_discount, coupon_discount, _cb, _od = _extract_doc_discounts(doc)
        raw_discounts = doc.get("discounts")
        has_code = isinstance(raw_discounts, dict) and bool(raw_discounts.get("coupon_code"))
        if total_discount > 0.0 or coupon_discount > 0.0 or has_code:
            coupon_orders += 1

    bill_count = summary["bill_count"]
    delivery_total = summary["fee_totals"].get("delivery_fee", 0.0)
    return FoodVerticalMetrics(
        top_restaurants=top_merchants,
        top_dishes=top_items,
        coupon_usage_count=coupon_orders,
        coupon_usage_pct=_clamp_pct((coupon_orders / bill_count) * 100.0) if bill_count > 0 else 0.0,
        avg_delivery_fee=round_currency(delivery_total / bill_count) if bill_count > 0 else 0.0,
        avg_fee_per_order=round_currency(summary["total_hidden_fees"] / bill_count)
        if bill_count > 0
        else 0.0,
    )


def _parse_positive_float(raw_value: Any) -> float | None:
    """Parse a positive float from numeric or string metadata while ignoring booleans."""
    if raw_value is None or isinstance(raw_value, bool):
        return None
    try:
        parsed = float(raw_value)
    except (TypeError, ValueError):
        return None
    if parsed <= 0.0:
        return None
    return parsed


def _parse_coord(raw_value: Any) -> float | None:
    """Parse a finite latitude/longitude value safely while ignoring booleans."""
    if raw_value is None or isinstance(raw_value, bool):
        return None
    try:
        parsed = float(raw_value)
    except (TypeError, ValueError):
        return None
    return round(parsed, 6)


def _build_rides_insights(
    docs: list[dict[str, Any]],
    *,
    tz_offset_minutes: int,
) -> RidesVerticalMetrics:
    total_distance = 0.0
    spend_with_distance = 0.0
    rides_with_distance = 0
    total_duration = 0
    total_surge = 0.0
    surge_rides = 0

    hourly_acc: dict[int, dict[str, Any]] = {}
    route_acc: dict[tuple[str, str], dict[str, Any]] = {}
    vehicle_acc: dict[str, dict[str, Any]] = {}
    offset_delta = timedelta(minutes=tz_offset_minutes)

    for doc in docs:
        spend = round_currency(float(doc.get("total_paid") or 0.0))
        fee_map, _hidden, _taxes, _tip = _extract_doc_charges(doc)
        surge = fee_map.get("surge_fee", 0.0)
        total_surge = round_currency(total_surge + surge)
        if surge > 0.0:
            surge_rides += 1

        meta = doc.get("metadata")
        metadata = meta if isinstance(meta, dict) else {}

        parsed_dist = _parse_positive_float(metadata.get("distance_km"))
        distance: float | None = None
        if parsed_dist is not None:
            distance = round(parsed_dist, 2)
            total_distance = round(total_distance + distance, 2)
            spend_with_distance = round_currency(spend_with_distance + spend)
            rides_with_distance += 1

        parsed_dur = _parse_positive_float(metadata.get("duration_minutes"))
        if parsed_dur is not None and int(round(parsed_dur)) > 0:
            total_duration += int(round(parsed_dur))

        order_date = ensure_utc(doc["order_date"])
        local_hour = (order_date + offset_delta).hour
        h_bucket = hourly_acc.setdefault(
            local_hour,
            {
                "hour": local_hour,
                "ride_count": 0,
                "total_spend": 0.0,
                "total_distance_km": 0.0,
                "spend_with_distance": 0.0,
                "surge_total": 0.0,
            },
        )
        h_bucket["ride_count"] += 1
        h_bucket["total_spend"] = round_currency(h_bucket["total_spend"] + spend)
        h_bucket["surge_total"] = round_currency(h_bucket["surge_total"] + surge)
        if distance is not None:
            h_bucket["total_distance_km"] = round(h_bucket["total_distance_km"] + distance, 2)
            h_bucket["spend_with_distance"] = round_currency(
                h_bucket["spend_with_distance"] + spend
            )

        pickup = str(metadata.get("pickup") or "").strip()
        drop = str(metadata.get("drop") or "").strip()
        if pickup and drop:
            r_key = (pickup.lower(), drop.lower())
            r_bucket = route_acc.setdefault(
                r_key,
                {
                    "pickup": pickup,
                    "drop": drop,
                    "ride_count": 0,
                    "total_spend": 0.0,
                    "dist_sum": 0.0,
                    "dist_count": 0,
                    "surge_total": 0.0,
                    "pickup_lat": None,
                    "pickup_lng": None,
                    "drop_lat": None,
                    "drop_lng": None,
                },
            )
            r_bucket["ride_count"] += 1
            r_bucket["total_spend"] = round_currency(r_bucket["total_spend"] + spend)
            r_bucket["surge_total"] = round_currency(r_bucket["surge_total"] + surge)
            if distance is not None:
                r_bucket["dist_sum"] = round(r_bucket["dist_sum"] + distance, 2)
                r_bucket["dist_count"] += 1
            if r_bucket["pickup_lat"] is None:
                p_lat = _parse_coord(metadata.get("pickup_lat"))
                p_lng = _parse_coord(metadata.get("pickup_lng"))
                if p_lat is not None and p_lng is not None:
                    r_bucket["pickup_lat"] = p_lat
                    r_bucket["pickup_lng"] = p_lng
            if r_bucket["drop_lat"] is None:
                d_lat = _parse_coord(metadata.get("drop_lat"))
                d_lng = _parse_coord(metadata.get("drop_lng"))
                if d_lat is not None and d_lng is not None:
                    r_bucket["drop_lat"] = d_lat
                    r_bucket["drop_lng"] = d_lng

        vehicle = (
            str(metadata.get("vehicle_type") or doc.get("merchant_name") or "").strip()
            or "Unknown"
        )
        v_bucket = vehicle_acc.setdefault(
            vehicle.lower(),
            {
                "vehicle_type": vehicle,
                "ride_count": 0,
                "total_spend": 0.0,
                "total_distance_km": 0.0,
            },
        )
        v_bucket["ride_count"] += 1
        v_bucket["total_spend"] = round_currency(v_bucket["total_spend"] + spend)
        if distance is not None:
            v_bucket["total_distance_km"] = round(v_bucket["total_distance_km"] + distance, 2)

    total_rides = len(docs)
    cost_per_km_by_hour = [
        HourlyRideStat(
            hour=val["hour"],
            ride_count=val["ride_count"],
            total_spend=val["total_spend"],
            total_distance_km=val["total_distance_km"],
            avg_cost_per_km=round_currency(val["spend_with_distance"] / val["total_distance_km"])
            if val["total_distance_km"] > 0
            else None,
            avg_fare=round_currency(val["total_spend"] / val["ride_count"]),
            surge_total=val["surge_total"],
        )
        for val in sorted(hourly_acc.values(), key=lambda x: x["hour"])
    ]

    frequent_routes = sorted(
        (
            FrequentRouteStat(
                pickup=val["pickup"],
                drop=val["drop"],
                route_label=f"{val['pickup']} → {val['drop']}",
                ride_count=val["ride_count"],
                total_spend=val["total_spend"],
                avg_fare=round_currency(val["total_spend"] / val["ride_count"]),
                avg_distance_km=round(val["dist_sum"] / val["dist_count"], 2)
                if val["dist_count"] > 0
                else None,
                surge_total=val["surge_total"],
                pickup_lat=val["pickup_lat"],
                pickup_lng=val["pickup_lng"],
                drop_lat=val["drop_lat"],
                drop_lng=val["drop_lng"],
            )
            for val in route_acc.values()
        ),
        key=lambda r: (-r.ride_count, -r.total_spend, r.route_label.lower()),
    )[:10]

    vehicle_breakdown = sorted(
        (
            VehicleTypeStat(
                vehicle_type=val["vehicle_type"],
                ride_count=val["ride_count"],
                total_spend=val["total_spend"],
                avg_fare=round_currency(val["total_spend"] / val["ride_count"]),
                total_distance_km=val["total_distance_km"],
            )
            for val in vehicle_acc.values()
        ),
        key=lambda v: (-v.ride_count, -v.total_spend, v.vehicle_type.lower()),
    )

    return RidesVerticalMetrics(
        total_distance_km=total_distance,
        rides_with_distance_count=rides_with_distance,
        total_duration_minutes=total_duration,
        avg_cost_per_km=round_currency(spend_with_distance / total_distance)
        if total_distance > 0
        else None,
        avg_distance_km=round(total_distance / rides_with_distance, 2)
        if rides_with_distance > 0
        else None,
        total_surge_fee=total_surge,
        surge_rides_count=surge_rides,
        surge_rides_pct=_clamp_pct((surge_rides / total_rides) * 100.0) if total_rides > 0 else 0.0,
        cost_per_km_by_hour=cost_per_km_by_hour,
        frequent_routes=frequent_routes,
        vehicle_breakdown=vehicle_breakdown,
    )


def _build_quick_commerce_insights(
    docs: list[dict[str, Any]],
    summary: dict[str, Any],
    top_items: list[TopItemStat],
    filters: BillFilters | None,
) -> QuickCommerceVerticalMetrics:
    bill_count = len(docs)
    small_cart_orders = 0
    small_cart_spend = 0.0
    total_items_qty = 0
    orders_with_items = 0
    total_mrp_savings = 0.0

    bin_acc = [
        {"label": label, "min_amount": lo, "max_amount": hi, "order_count": 0, "total_spend": 0.0}
        for label, lo, hi in _BASKET_HISTOGRAM_BINS
    ]

    min_date: datetime | None = None
    max_date: datetime | None = None

    for doc in docs:
        spend = round_currency(float(doc.get("total_paid") or 0.0))
        fee_map, _hidden, _taxes, _tip = _extract_doc_charges(doc)
        if fee_map.get("small_cart_fee", 0.0) > 0.0:
            small_cart_orders += 1
            small_cart_spend = round_currency(small_cart_spend + spend)

        meta = doc.get("metadata")
        metadata = meta if isinstance(meta, dict) else {}
        mrp_saved = _parse_positive_float(metadata.get("mrp_savings"))
        if mrp_saved is not None:
            total_mrp_savings = round_currency(total_mrp_savings + mrp_saved)

        items = doc.get("items") or []
        if items:
            orders_with_items += 1
            total_items_qty += sum(
                max(1, int(it.get("quantity") or 1))
                for it in items
                if isinstance(it, dict)
            )

        for bucket in bin_acc:
            lo = bucket["min_amount"]
            hi = bucket["max_amount"]
            if spend >= lo and (hi is None or spend < hi):
                bucket["order_count"] += 1
                bucket["total_spend"] = round_currency(bucket["total_spend"] + spend)
                break

        order_date = ensure_utc(doc["order_date"])
        if min_date is None or order_date < min_date:
            min_date = order_date
        if max_date is None or order_date > max_date:
            max_date = order_date

    orders_per_week = 0.0
    if bill_count > 0:
        if filters and filters.date_from is not None and filters.date_to is not None:
            span_seconds = (filters.date_to - filters.date_from).total_seconds()
        elif min_date is not None and max_date is not None:
            span_seconds = (max_date - min_date).total_seconds()
        else:
            span_seconds = 0.0
        weeks = max(1.0, span_seconds / (7.0 * 86400.0))
        orders_per_week = round(bill_count / weeks, 2)

    total_small_cart_fees = summary["fee_totals"].get("small_cart_fee", 0.0)
    return QuickCommerceVerticalMetrics(
        orders_per_week=orders_per_week,
        avg_basket_size=summary["avg_order_value"],
        avg_items_per_order=round(total_items_qty / orders_with_items, 2)
        if orders_with_items > 0
        else 0.0,
        small_cart_orders_count=small_cart_orders,
        small_cart_orders_pct=_clamp_pct((small_cart_orders / bill_count) * 100.0)
        if bill_count > 0
        else 0.0,
        total_small_cart_fees=total_small_cart_fees,
        avg_small_cart_fee=round_currency(total_small_cart_fees / small_cart_orders)
        if small_cart_orders > 0
        else 0.0,
        small_cart_avg_basket=round_currency(small_cart_spend / small_cart_orders)
        if small_cart_orders > 0
        else 0.0,
        total_handling_fees=summary["fee_totals"].get("handling_fee", 0.0),
        total_delivery_fees=summary["fee_totals"].get("delivery_fee", 0.0),
        total_surge_fees=summary["fee_totals"].get("surge_fee", 0.0),
        avg_fee_per_order=round_currency(summary["total_hidden_fees"] / bill_count)
        if bill_count > 0
        else 0.0,
        total_mrp_savings=total_mrp_savings,
        most_bought_items=top_items,
        basket_histogram=[BasketHistogramBucket(**b) for b in bin_acc],
    )


def _build_events_insights(
    docs: list[dict[str, Any]],
    summary: dict[str, Any],
) -> EventsVerticalMetrics:
    total_bookings = len(docs)
    total_tickets = 0
    total_conv_fee = summary["fee_totals"].get("convenience_fee", 0.0)
    total_spend = summary["total_spend"]
    bookings_with_conv_fee = 0
    max_conv_fee = 0.0
    total_fnb_spend = 0.0
    bookings_with_fnb = 0

    type_acc: dict[str, dict[str, Any]] = {}
    venue_acc: dict[str, dict[str, Any]] = {}
    booking_fees: list[EventBookingFeeItem] = []

    for doc in docs:
        spend = round_currency(float(doc.get("total_paid") or 0.0))
        fee_map, _hidden, taxes, _tip = _extract_doc_charges(doc)
        conv_fee = fee_map.get("convenience_fee", 0.0)
        if conv_fee > 0.0:
            bookings_with_conv_fee += 1
            if conv_fee > max_conv_fee:
                max_conv_fee = conv_fee

        meta = doc.get("metadata")
        metadata = meta if isinstance(meta, dict) else {}

        event_type = str(metadata.get("event_type") or "events").strip().lower() or "events"
        items = doc.get("items") or []
        fnb_for_doc = round_currency(
            sum(
                float(it.get("line_total") or 0.0)
                for it in items
                if isinstance(it, dict)
                and str(it.get("category") or "").lower() == "food_and_beverage"
            )
        )
        if fnb_for_doc > 0.0:
            total_fnb_spend = round_currency(total_fnb_spend + fnb_for_doc)
            bookings_with_fnb += 1

        raw_tickets = metadata.get("ticket_count")
        if isinstance(raw_tickets, (int, float)) and int(raw_tickets) > 0:
            tickets = int(raw_tickets)
        else:
            tickets = sum(
                max(1, int(it.get("quantity") or 1))
                for it in items
                if isinstance(it, dict) and str(it.get("category") or "").lower() != "food_and_beverage"
            )
        total_tickets += tickets

        t_bucket = type_acc.setdefault(
            event_type,
            {
                "event_type": event_type,
                "booking_count": 0,
                "ticket_count": 0,
                "total_spend": 0.0,
                "convenience_fees": 0.0,
            },
        )
        t_bucket["booking_count"] += 1
        t_bucket["ticket_count"] += tickets
        t_bucket["total_spend"] = round_currency(t_bucket["total_spend"] + spend)
        t_bucket["convenience_fees"] = round_currency(t_bucket["convenience_fees"] + conv_fee)

        venue = str(metadata.get("venue") or "").strip()
        if venue:
            v_bucket = venue_acc.setdefault(
                venue.lower(),
                {
                    "venue": venue,
                    "booking_count": 0,
                    "ticket_count": 0,
                    "total_spend": 0.0,
                    "convenience_fees": 0.0,
                },
            )
            v_bucket["booking_count"] += 1
            v_bucket["ticket_count"] += tickets
            v_bucket["total_spend"] = round_currency(v_bucket["total_spend"] + spend)
            v_bucket["convenience_fees"] = round_currency(v_bucket["convenience_fees"] + conv_fee)

        display_name = str(
            metadata.get("event_name")
            or doc.get("canonical_merchant")
            or doc.get("merchant_name")
            or "Event Booking"
        ).strip()
        fee_pct = _clamp_pct((conv_fee / spend) * 100.0) if spend > 0 and conv_fee > 0 else 0.0
        booking_fees.append(
            EventBookingFeeItem(
                bill_id=str(doc["_id"]),
                merchant_name=display_name,
                event_type=event_type,
                venue=venue or None,
                order_date=ensure_utc(doc["order_date"]),
                order_date_has_time=bool(metadata.get("order_date_has_time", True)),
                ticket_count=tickets,
                total_paid=spend,
                convenience_fee=conv_fee,
                taxes=taxes,
                fee_pct=fee_pct,
            )
        )

    spend_by_type = sorted(
        (
            EventTypeStat(
                event_type=val["event_type"],
                booking_count=val["booking_count"],
                ticket_count=val["ticket_count"],
                total_spend=val["total_spend"],
                convenience_fees=val["convenience_fees"],
                share_pct=_clamp_pct((val["total_spend"] / total_spend) * 100.0)
                if total_spend > 0
                else 0.0,
            )
            for val in type_acc.values()
        ),
        key=lambda e: (-e.total_spend, -e.booking_count, e.event_type),
    )

    top_venues = sorted(
        (VenueStat(**val) for val in venue_acc.values()),
        key=lambda v: (-v.total_spend, -v.booking_count, v.venue.lower()),
    )[:10]

    booking_fees.sort(
        key=lambda item: (-item.convenience_fee, -item.fee_pct, -item.order_date.timestamp(), item.bill_id)
    )

    return EventsVerticalMetrics(
        total_bookings=total_bookings,
        total_tickets=total_tickets,
        total_convenience_fees=total_conv_fee,
        avg_convenience_fee=round_currency(total_conv_fee / total_bookings)
        if total_bookings > 0
        else 0.0,
        convenience_fee_pct_of_spend=_clamp_pct((total_conv_fee / total_spend) * 100.0)
        if total_spend > 0
        else 0.0,
        bookings_with_conv_fee_count=bookings_with_conv_fee,
        max_convenience_fee=round_currency(max_conv_fee),
        total_fnb_spend=total_fnb_spend,
        bookings_with_fnb_count=bookings_with_fnb,
        spend_by_type=spend_by_type,
        top_venues=top_venues,
        booking_fee_breakdown=booking_fees[:20],
    )


async def get_vertical_stats(
    vertical: str,
    filters: BillFilters | None = None,
    *,
    merchants_limit: int = 10,
    items_limit: int = 15,
    tz_offset_minutes: int = 0,
) -> VerticalStatsResponse:
    """Compute vertical-specific KPIs, cost split, merchants, items, and vertical analytics."""
    normalized_vertical = normalize_vertical_slug(vertical)
    vertical_def = get_vertical_definition(normalized_vertical)
    if vertical_def is None:
        raise ValueError(f"Unknown vertical '{vertical}'")

    scoped_filters = (
        filters.model_copy(update={"vertical": vertical_def.id.value, "verticals": None})
        if filters is not None
        else BillFilters(vertical=vertical_def.id.value)
    )
    query = build_bill_query(scoped_filters)
    rows = await _aggregate_summary_rows(query)
    summary = _summarize_rows(rows)

    docs = await _fetch_projected_bills(
        query,
        {
            "source_service": 1,
            "vertical": 1,
            "merchant_name": 1,
            "canonical_merchant": 1,
            "order_date": 1,
            "total_paid": 1,
            "items": 1,
            "charges": 1,
            "discounts": 1,
            "metadata": 1,
            "user_rating": 1,
        },
    )

    cost_split = _build_cost_split(docs, summary)
    all_merchants = _aggregate_merchants_from_docs(docs)
    all_merchants.sort(key=lambda m: (-m.total_spend, -m.order_count, m.merchant.lower()))
    top_merchants = all_merchants[:merchants_limit]
    top_items = _aggregate_top_items_from_docs(docs, limit=items_limit)

    service_scope: str | None = None
    if scoped_filters.service:
        service_scope = scoped_filters.service
    elif scoped_filters.services and len(scoped_filters.services) == 1:
        service_scope = scoped_filters.services[0]

    total_spend = summary["total_spend"]
    total_hidden_fees = summary["total_hidden_fees"]

    food_insights = (
        _build_food_insights(docs, summary, top_merchants, top_items)
        if vertical_def.id == Vertical.FOOD
        else None
    )
    rides_insights = (
        _build_rides_insights(docs, tz_offset_minutes=tz_offset_minutes)
        if vertical_def.id == Vertical.RIDES
        else None
    )
    quick_commerce_insights = (
        _build_quick_commerce_insights(docs, summary, top_items, scoped_filters)
        if vertical_def.id == Vertical.QUICK_COMMERCE
        else None
    )
    events_insights = (
        _build_events_insights(docs, summary)
        if vertical_def.id == Vertical.EVENTS
        else None
    )

    return VerticalStatsResponse(
        vertical=vertical_def.id.value,
        vertical_label=vertical_def.label,
        service_scope=service_scope,
        total_spend=total_spend,
        total_hidden_fees=total_hidden_fees,
        total_taxes=summary["total_taxes"],
        total_tips=summary["total_tips"],
        total_discounts=summary["total_discounts"],
        net_fee_impact=summary["net_fee_impact"],
        bill_count=summary["bill_count"],
        avg_order_value=summary["avg_order_value"],
        fees_pct_of_spend=round((total_hidden_fees / total_spend) * 100.0, 2)
        if total_spend > 0
        else 0.0,
        detail_coverage=summary["detail_coverage"],
        by_service=summary["by_service"],
        cost_split=cost_split,
        top_merchants=top_merchants,
        top_items=top_items,
        food_insights=food_insights,
        rides_insights=rides_insights,
        quick_commerce_insights=quick_commerce_insights,
        events_insights=events_insights,
    )
