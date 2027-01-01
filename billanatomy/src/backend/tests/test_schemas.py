"""Tests for Pydantic request, filter, response, and catalog schemas."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from beanie import init_beanie
from bson import ObjectId
from pydantic import ValidationError

from app.models import (
    DOCUMENT_MODELS,
    SERVICE_CATALOG,
    Bill,
    BillCharges,
    BillDiscounts,
    BillItem,
    DetailLevel,
    Merchant,
    ProcessedEmail,
    ProcessedEmailStatus,
    ServiceName,
    SourceType,
    SyncState,
    SyncStatus,
    Vertical,
)
from app.schemas import (
    AggregationResponse,
    BillCreate,
    BillFilters,
    BillListResponse,
    BillResponse,
    BillSummary,
    BillUpdate,
    DetailCoverageSummary,
    MerchantCreate,
    MerchantResponse,
    ProcessedEmailResponse,
    ServiceCatalogItem,
    SyncStateResponse,
    VerticalCatalogResponse,
)
from tests.fake_mongo import InMemoryAsyncDatabase


def test_bill_create_infers_vertical_and_forbids_extra_fields() -> None:
    """BillCreate infers vertical from catalog and rejects unknown fields."""
    payload = BillCreate(
        source_service="district",
        merchant_name="PVR IMAX",
        order_date=datetime(2026, 11, 18, 19, 30, tzinfo=timezone.utc),
        total_paid=850.0,
        charges=BillCharges(convenience_fee=75.0, taxes=55.0),
        detail_level=DetailLevel.FULL,
    )
    assert payload.vertical == "events"
    assert payload.currency == "INR"

    with pytest.raises(ValidationError):
        BillCreate(
            source_service="zomato",
            merchant_name="Test",
            order_date=datetime(2026, 11, 18, 19, 30, tzinfo=timezone.utc),
            total_paid=100.0,
            unexpected_field="nope",  # type: ignore[call-arg]
        )


def test_bill_update_and_filter_validation() -> None:
    """BillUpdate tracks unset fields and BillFilters rejects inverted ranges."""
    update = BillUpdate(user_rating=5, user_tags=["Favorite", "favorite"])
    dumped = update.model_dump(exclude_unset=True)
    assert dumped == {"user_rating": 5, "user_tags": ["favorite"]}

    with pytest.raises(ValidationError, match="date_from"):
        BillFilters(
            date_from=datetime(2026, 11, 20, tzinfo=timezone.utc),
            date_to=datetime(2026, 11, 10, tzinfo=timezone.utc),
        )

    with pytest.raises(ValidationError, match="min_amount"):
        BillFilters(min_amount=500.0, max_amount=100.0)

    qc_filter = BillFilters(
        vertical="quick-commerce",
        services=["Zomato", "zomato", "Blinkit"],
        detail_levels=[DetailLevel.TOTALS_ONLY, DetailLevel.TOTALS_ONLY, DetailLevel.PARSED_NEEDS_CHECK],
        vehicle_type="  Uber Premier  ",
        pickup="  Indiranagar ",
        drop=" MG Road  ",
        has_surge=True,
    )
    assert qc_filter.vertical == "quick_commerce"
    assert qc_filter.services == ["zomato", "blinkit"]
    assert qc_filter.detail_levels == [DetailLevel.TOTALS_ONLY, DetailLevel.PARSED_NEEDS_CHECK]
    assert qc_filter.vehicle_type == "Uber Premier"
    assert qc_filter.pickup == "Indiranagar"
    assert qc_filter.drop == "MG Road"
    assert qc_filter.has_surge is True

    with pytest.raises(ValidationError, match="charges cannot be null"):
        BillUpdate(charges=None)


async def test_document_schemas_roundtrip_serialization() -> None:
    """Response schemas serialize Beanie Document instances including ObjectId strings."""
    fake_db = InMemoryAsyncDatabase()
    await init_beanie(database=fake_db, document_models=DOCUMENT_MODELS)  # type: ignore[arg-type]

    bill = Bill(
        id=ObjectId(),
        source_service="zomato",
        vertical="food",
        order_ref="ZOM-1001",
        merchant_name="Biryani Blues",
        canonical_merchant="Biryani Blues",
        order_date=datetime(2026, 11, 20, 21, 42, tzinfo=timezone.utc),
        items=[BillItem(name="Hyderabadi Biryani", quantity=1, unit_price=350.0, line_total=350.0)],
        charges=BillCharges(delivery_fee=35.0, platform_fee=10.0, taxes=19.5),
        discounts=BillDiscounts(coupon_code="ZOM50", coupon_discount=50.0),
        total_paid=364.5,
        detail_level=DetailLevel.FULL,
        source_type=SourceType.EMAIL,
        user_rating=5,
        user_tags=["weekend"],
        is_reviewed=True,
    )
    response = BillResponse.from_bill(bill)
    summary = BillSummary.from_bill(bill)
    list_dto = BillListResponse(items=[summary], total=1, page=1, limit=20, has_more=False)

    assert response.id == str(bill.id)
    assert response.items_subtotal == 350.0
    assert response.hidden_fees_total == 45.0
    json_payload = response.model_dump(mode="json")
    assert isinstance(json_payload["id"], str)
    assert json_payload["charges"]["delivery_fee"] == 35.0
    assert list_dto.items[0].items_count == 1
    assert list_dto.items[0].hidden_fees_total == 45.0
    assert list_dto.items[0].items_preview == ["Hyderabadi Biryani"]
    assert list_dto.items[0].small_cart_fee == 0.0
    assert list_dto.items[0].handling_fee == 0.0
    assert list_dto.items[0].convenience_fee == 0.0
    assert list_dto.items[0].taxes == 19.5

    qc_filter = BillFilters(vertical="quick-commerce", has_small_cart=True)
    assert qc_filter.vertical == "quick_commerce"
    assert qc_filter.has_small_cart is True

    events_filter = BillFilters(vertical="events", event_type="movies", venue="PVR Nexus")
    assert events_filter.vertical == "events"
    assert events_filter.event_type == "movies"
    assert events_filter.venue == "PVR Nexus"

    fee_filter = BillFilters(fee_type="SMALL-CART-FEE")
    assert fee_filter.fee_type == "small_cart_fee"
    assert BillFilters(fee_type="any").fee_type == "any"
    with pytest.raises(ValidationError):
        BillFilters(fee_type="bogus_fee")

    sync_doc = SyncState(
        id=ObjectId(),
        source="gmail",
        account_email="saksham@example.com",
        status=SyncStatus.IDLE,
        total_emails_processed=12,
    )
    sync_dto = SyncStateResponse.from_sync_state(sync_doc)
    assert sync_dto.id == str(sync_doc.id)
    assert sync_dto.account_email == "saksham@example.com"

    email_doc = ProcessedEmail(
        id=ObjectId(),
        gmail_message_id="msg-abc",
        sender="no-reply@zomato.com",
        subject="Order delivered",
        received_at=datetime(2026, 11, 20, 21, 45, tzinfo=timezone.utc),
        status=ProcessedEmailStatus.PROCESSED,
        service_detected="zomato",
        bill_id=str(bill.id),
    )
    email_dto = ProcessedEmailResponse.from_processed_email(email_doc)
    assert email_dto.bill_id == str(bill.id)

    merchant_create = MerchantCreate(
        raw_name="Biryani Blues - Sector 18",
        canonical_name="Biryani Blues",
        service="zomato",
    )
    assert merchant_create.resolved_vertical() == "food"
    merchant_doc = Merchant(
        id=ObjectId(),
        raw_name=merchant_create.raw_name,
        canonical_name=merchant_create.canonical_name,
        service=merchant_create.service,
        vertical=merchant_create.resolved_vertical(),
    )
    merchant_dto = MerchantResponse.from_merchant(merchant_doc)
    assert merchant_dto.raw_name_normalized == "biryani blues - sector 18"


def test_aggregation_and_catalog_schemas() -> None:
    """AggregationResponse and VerticalCatalogResponse serialize cleanly."""
    agg = AggregationResponse(
        total_spend=1500.0,
        total_hidden_fees=120.0,
        total_taxes=75.0,
        total_discounts=150.0,
        net_fee_impact=30.0,
        bill_count=3,
        avg_order_value=500.0,
        detail_coverage=DetailCoverageSummary(
            full_count=2, totals_only_count=1, total_count=3, full_coverage_pct=66.67
        ),
    )
    assert agg.detail_coverage.full_coverage_pct == 66.67

    food_catalog = VerticalCatalogResponse(
        vertical=Vertical.FOOD,
        services=[
            ServiceCatalogItem.from_definition(SERVICE_CATALOG[ServiceName.ZOMATO]),
            ServiceCatalogItem.from_definition(SERVICE_CATALOG[ServiceName.SWIGGY]),
        ],
    )
    assert [s.id for s in food_catalog.services] == ["zomato", "swiggy"]
    assert food_catalog.services[0].is_active is True
    assert food_catalog.services[1].is_active is False
