"""Tests for domain enums, service catalog, Beanie models, and index declarations."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from beanie import init_beanie
from pydantic import ValidationError

from app.models import (
    DOCUMENT_MODELS,
    SERVICE_CATALOG,
    Bill,
    BillCharges,
    BillDiscounts,
    BillFields,
    BillItem,
    DetailLevel,
    MerchantFields,
    OAuthCredential,
    OAuthState,
    ProcessedEmailFields,
    ProcessedEmailStatus,
    ServiceName,
    ServiceStatus,
    SourceType,
    SyncStateFields,
    SyncStatus,
    Vertical,
    get_service_definition,
    infer_vertical_for_service,
    is_service_active,
    list_services,
)
from tests.fake_mongo import InMemoryAsyncDatabase


def test_service_catalog_rollout_waves() -> None:
    """Wave 1 services are active while Swiggy/Rapido/BookMyShow are coming_soon."""
    assert is_service_active("zomato") is True
    assert is_service_active("swiggy") is False
    assert is_service_active("uber") is True
    assert is_service_active("rapido") is False
    assert is_service_active("blinkit") is True
    assert is_service_active("district") is True
    assert is_service_active("bookmyshow") is False

    food_all = list_services(vertical=Vertical.FOOD)
    assert [s.id for s in food_all] == [ServiceName.ZOMATO, ServiceName.SWIGGY]
    food_active = list_services(vertical=Vertical.FOOD, active_only=True)
    assert [s.id for s in food_active] == [ServiceName.ZOMATO]

    assert infer_vertical_for_service("zomato") == "food"
    assert infer_vertical_for_service("uber") == "rides"
    assert infer_vertical_for_service("district") == "events"
    assert infer_vertical_for_service("unknown_app") is None
    assert get_service_definition("swiggy").status == ServiceStatus.COMING_SOON  # type: ignore[union-attr]
    assert len(SERVICE_CATALOG) == 8


def test_bill_charges_and_discounts_calculations() -> None:
    """Charges distinguish hidden fees from taxes/tip and discounts compute totals cleanly."""
    charges = BillCharges(
        delivery_fee=35.129,
        platform_fee=10,
        packaging_fee=15.5,
        taxes=24.0,
        tip=20.0,
    )
    assert charges.delivery_fee == 35.13
    assert charges.hidden_fees_total == 60.63
    assert charges.total_charges == 104.63

    discounts = BillDiscounts(
        coupon_code="  TRYNEW  ",
        coupon_discount=50.0,
        cashback=15.0,
        other_discount=10.0,
    )
    assert discounts.coupon_code == "TRYNEW"
    assert discounts.total_discount == 75.0
    assert discounts.upfront_discount == 60.0

    cashback_only = BillDiscounts(cashback=40.0, total_discount=40.0)
    assert cashback_only.upfront_discount == 0.0

    blank_code = BillDiscounts(coupon_code="   ")
    assert blank_code.coupon_code is None


def test_bill_fields_normalization_and_validation() -> None:
    """BillFields enforces UTC datetimes, slugs, ratings, currency, and tag dedup."""
    naive_dt = datetime(2026, 11, 20, 14, 30)
    bill_fields = BillFields(
        source_service="  Zomato ",
        vertical=" Food ",
        order_ref="   ",
        merchant_name="  Biryani Blues  ",
        order_date=naive_dt,
        items=[
            BillItem(name=" Chicken Biryani ", quantity=2, unit_price=299.0, line_total=598.0),
        ],
        charges=BillCharges(delivery_fee=25.0, platform_fee=10.0, taxes=29.9),
        discounts=BillDiscounts(coupon_discount=50.0),
        total_paid=612.9,
        currency=" inr ",
        detail_level=DetailLevel.FULL,
        source_type=SourceType.EMAIL,
        user_rating=4,
        user_tags=["Dinner", "dinner", " Office ", ""],
    )

    assert bill_fields.source_service == "zomato"
    assert bill_fields.vertical == "food"
    assert bill_fields.order_ref is None
    assert bill_fields.merchant_name == "Biryani Blues"
    assert bill_fields.order_date.tzinfo == timezone.utc
    assert bill_fields.currency == "INR"
    assert bill_fields.charges.hidden_fees_total == 35.0
    assert bill_fields.user_tags == ["dinner", "office"]

    with pytest.raises(ValidationError):
        BillFields(
            source_service="zomato",
            vertical="food",
            merchant_name="   ",
            order_date=naive_dt,
            total_paid=100.0,
        )

    with pytest.raises(ValidationError):
        BillFields(
            source_service="zomato",
            vertical="food",
            merchant_name="Test",
            order_date=naive_dt,
            total_paid=100.0,
            user_rating=6,
        )

    with pytest.raises(ValidationError):
        BillFields(
            source_service="zomato",
            vertical="food",
            merchant_name="Test",
            order_date=naive_dt,
            total_paid=-5.0,
        )


def test_sync_email_and_merchant_field_validation() -> None:
    """SyncState, ProcessedEmail, and Merchant fields validate and normalize properly."""
    sync_fields = SyncStateFields(source=" Gmail ", account_email="  user@example.com ")
    assert sync_fields.source == "gmail"
    assert sync_fields.account_email == "user@example.com"
    assert sync_fields.status == SyncStatus.IDLE

    email_fields = ProcessedEmailFields(
        gmail_message_id=" msg-1 ",
        sender="no-reply@zomato.com",
        subject="  Your Zomato order  ",
        received_at=datetime(2026, 11, 20, 15, 0),
        service_detected=" Zomato ",
        status=ProcessedEmailStatus.PROCESSED,
    )
    assert email_fields.gmail_message_id == "msg-1"
    assert email_fields.service_detected == "zomato"
    assert email_fields.received_at.tzinfo == timezone.utc

    merchant_fields = MerchantFields(
        raw_name="  Biryani   Blues - CP  ",
        canonical_name="Biryani Blues",
        service="Zomato",
        vertical="Food",
    )
    assert merchant_fields.raw_name_normalized == "biryani blues - cp"
    assert merchant_fields.service == "zomato"


async def test_init_beanie_registers_all_models_and_partial_indexes() -> None:
    """init_beanie initializes all 7 document models and declares safe partial unique indexes."""
    fake_db = InMemoryAsyncDatabase()
    await init_beanie(database=fake_db, document_models=DOCUMENT_MODELS)  # type: ignore[arg-type]

    assert len(DOCUMENT_MODELS) == 7
    bill_indexes = await fake_db["bills"].index_information()
    assert bill_indexes["uniq_source_email_id"]["partialFilterExpression"] == {
        "source_email_id": {"$type": "string"}
    }
    assert bill_indexes["uniq_service_order_ref"]["partialFilterExpression"] == {
        "order_ref": {"$type": "string"}
    }
    assert "idx_bill_text_search" in bill_indexes
    assert "uniq_stored_pdf_sha256" in await fake_db["stored_pdfs"].index_information()
    assert "uniq_sync_source" in await fake_db["sync_states"].index_information()
    assert "uniq_gmail_message_id" in await fake_db["processed_emails"].index_information()
    assert "uniq_service_raw_merchant" in await fake_db["merchants"].index_information()
    assert "uniq_oauth_provider" in await fake_db["oauth_credentials"].index_information()
    oauth_state_indexes = await fake_db["oauth_states"].index_information()
    assert "uniq_oauth_state_nonce" in oauth_state_indexes
    assert "ttl_oauth_state_expires" in oauth_state_indexes

    cred = OAuthCredential(
        provider=" Google Gmail ",
        account_email="  User@Example.COM ",
        encrypted_refresh_token="enc-refresh",
        scopes=["gmail.readonly", "gmail.readonly"],
    )
    assert cred.provider == "google_gmail"
    assert cred.account_email == "user@example.com"
    assert cred.scopes == ["gmail.readonly"]

    state_doc = OAuthState(
        state_nonce="nonce-12345678",
        encrypted_code_verifier="enc-verifier",
        expires_at=datetime(2026, 12, 2, 18, 0),
    )
    assert state_doc.expires_at.tzinfo == timezone.utc

    # Verify Bill can be instantiated after Beanie init without errors
    bill = Bill(
        source_service="uber",
        vertical="rides",
        merchant_name="Uber Trip",
        order_date=datetime(2026, 11, 21, 9, 0, tzinfo=timezone.utc),
        items=[BillItem(name="Uber Go Ride", quantity=1, unit_price=220.0, line_total=220.0)],
        charges=BillCharges(surge_fee=25.0),
        total_paid=245.0,
        metadata={"distance_km": 8.4, "pickup": "Indiranagar", "drop": "MG Road"},
    )
    assert bill.items_subtotal == 220.0
    assert bill.hidden_fees_total == 25.0
    assert bill.metadata["distance_km"] == 8.4
