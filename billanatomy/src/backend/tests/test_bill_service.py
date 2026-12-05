"""Async CRUD, deduplication index, filtering, and persistence tests via Beanie ODM."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from beanie import init_beanie
from pymongo.errors import DuplicateKeyError

from app.models import (
    DOCUMENT_MODELS,
    BillCharges,
    BillDiscounts,
    BillItem,
    DetailLevel,
    ProcessedEmail,
    ProcessedEmailStatus,
    SourceType,
    SyncState,
    SyncStatus,
)
from app.schemas import BillCreate, BillFilters, BillUpdate, MerchantCreate
from app.services import (
    create_bill,
    delete_bill,
    get_bill_by_id,
    list_bills,
    update_bill,
    upsert_merchant,
)
from tests.fake_mongo import InMemoryAsyncDatabase


@pytest.fixture
async def initialized_fake_db() -> InMemoryAsyncDatabase:
    """Initialize Beanie against an isolated in-memory PyMongo Async database."""
    db = InMemoryAsyncDatabase()
    await init_beanie(database=db, document_models=DOCUMENT_MODELS)  # type: ignore[arg-type]
    return db


async def test_bill_crud_lifecycle_and_merchant_resolution(
    initialized_fake_db: InMemoryAsyncDatabase,
) -> None:
    """Create, retrieve, update, and delete bills with merchant canonicalization."""
    await upsert_merchant(
        MerchantCreate(
            raw_name="Biryani Blues - Connaught Place",
            canonical_name="Biryani Blues",
            service="zomato",
            category="Biryani",
        )
    )

    created = await create_bill(
        BillCreate(
            source_service="zomato",
            order_ref="ZOM-42",
            merchant_name="  Biryani   Blues - Connaught Place ",
            order_date=datetime(2026, 11, 20, 21, 0, tzinfo=timezone.utc),
            items=[BillItem(name="Veg Biryani", quantity=1, unit_price=280.0, line_total=280.0)],
            charges=BillCharges(delivery_fee=30.0, platform_fee=10.0, taxes=14.0),
            discounts=BillDiscounts(coupon_code="SAVE40", coupon_discount=40.0),
            total_paid=294.0,
            detail_level=DetailLevel.FULL,
            source_type=SourceType.EMAIL,
            source_email_id="gmail-msg-42",
        )
    )

    assert created.id is not None
    assert created.vertical == "food"
    assert created.canonical_merchant == "Biryani Blues"

    fetched = await get_bill_by_id(str(created.id))
    assert fetched is not None
    assert fetched.order_ref == "ZOM-42"
    assert await get_bill_by_id("not-an-object-id") is None

    updated = await update_bill(
        str(created.id),
        BillUpdate(
            user_rating=5,
            user_notes="Great portion size",
            user_tags=["Dinner", "Favorite"],
            is_reviewed=True,
        ),
    )
    assert updated is not None
    assert updated.user_rating == 5
    assert updated.user_notes == "Great portion size"
    assert updated.user_tags == ["dinner", "favorite"]
    assert updated.is_reviewed is True
    assert updated.updated_at >= created.updated_at

    # Explicit None clears optional note while preserving rating
    cleared = await update_bill(str(created.id), BillUpdate(user_notes=None))
    assert cleared is not None
    assert cleared.user_notes is None
    assert cleared.user_rating == 5

    assert await delete_bill(str(created.id)) is True
    assert await delete_bill(str(created.id)) is False
    assert await get_bill_by_id(str(created.id)) is None


async def test_partial_unique_indexes_allow_multiple_manual_none_bills(
    initialized_fake_db: InMemoryAsyncDatabase,
) -> None:
    """Partial unique indexes permit multiple None values while blocking real duplicates."""
    manual_one = await create_bill(
        BillCreate(
            source_service="other",
            vertical="other",
            merchant_name="Local Chai Stall",
            order_date=datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc),
            total_paid=40.0,
            source_type=SourceType.MANUAL,
        )
    )
    manual_two = await create_bill(
        BillCreate(
            source_service="other",
            vertical="other",
            merchant_name="Bookstore",
            order_date=datetime(2026, 11, 20, 11, 0, tzinfo=timezone.utc),
            total_paid=320.0,
            source_type=SourceType.MANUAL,
        )
    )
    assert manual_one.id != manual_two.id

    await create_bill(
        BillCreate(
            source_service="zomato",
            order_ref="ORD-100",
            merchant_name="Pizza Hut",
            order_date=datetime(2026, 11, 21, 20, 0, tzinfo=timezone.utc),
            total_paid=450.0,
            source_email_id="gmail-100",
        )
    )

    with pytest.raises(DuplicateKeyError):
        await create_bill(
            BillCreate(
                source_service="zomato",
                order_ref="ORD-101",
                merchant_name="Pizza Hut",
                order_date=datetime(2026, 11, 21, 20, 5, tzinfo=timezone.utc),
                total_paid=450.0,
                source_email_id="gmail-100",
            )
        )

    with pytest.raises(DuplicateKeyError):
        await create_bill(
            BillCreate(
                source_service="zomato",
                order_ref="ORD-100",
                merchant_name="Pizza Hut",
                order_date=datetime(2026, 11, 21, 20, 10, tzinfo=timezone.utc),
                total_paid=450.0,
                source_email_id="gmail-101",
            )
        )

    # Same order_ref on a different service is allowed
    cross_service = await create_bill(
        BillCreate(
            source_service="uber",
            order_ref="ORD-100",
            merchant_name="Uber Auto",
            order_date=datetime(2026, 11, 21, 21, 0, tzinfo=timezone.utc),
            total_paid=120.0,
            source_email_id="gmail-102",
        )
    )
    assert cross_service.vertical == "rides"


async def test_list_bills_filtering_sorting_and_pagination(
    initialized_fake_db: InMemoryAsyncDatabase,
) -> None:
    """list_bills supports vertical/service/date/amount/regex-safe search and pagination."""
    await create_bill(
        BillCreate(
            source_service="zomato",
            merchant_name="McDonald's (CP)",
            order_date=datetime(2026, 11, 10, 13, 0, tzinfo=timezone.utc),
            items=[BillItem(name="McAloo Tikki Burger", quantity=2, unit_price=70.0, line_total=140.0)],
            total_paid=185.0,
            detail_level=DetailLevel.FULL,
            user_tags=["lunch"],
            is_reviewed=True,
        )
    )
    await create_bill(
        BillCreate(
            source_service="uber",
            merchant_name="Uber Go",
            order_date=datetime(2026, 11, 15, 9, 30, tzinfo=timezone.utc),
            total_paid=310.0,
            detail_level=DetailLevel.TOTALS_ONLY,
        )
    )
    await create_bill(
        BillCreate(
            source_service="blinkit",
            merchant_name="Blinkit Dark Store",
            order_date=datetime(2026, 11, 18, 18, 0, tzinfo=timezone.utc),
            items=[BillItem(name="Amul Gold Milk", quantity=2, unit_price=34.0, line_total=68.0)],
            total_paid=115.0,
            detail_level=DetailLevel.FULL,
        )
    )

    all_items, total = await list_bills(page=1, limit=2, sort_by="order_date", sort_desc=True)
    assert total == 3
    assert [b.source_service for b in all_items] == ["blinkit", "uber"]

    page_two, total_two = await list_bills(page=2, limit=2, sort_by="order_date", sort_desc=True)
    assert total_two == 3
    assert [b.source_service for b in page_two] == ["zomato"]

    food_items, food_total = await list_bills(
        BillFilters(vertical="food", service="zomato", merchant="(CP)", tag="LUNCH")
    )
    assert food_total == 1
    assert food_items[0].merchant_name == "McDonald's (CP)"

    milk_search, milk_total = await list_bills(BillFilters(search="Amul Gold"))
    assert milk_total == 1
    assert milk_search[0].source_service == "blinkit"

    price_filtered, price_total = await list_bills(
        BillFilters(min_amount=150.0, max_amount=350.0),
        sort_by="total_paid",
        sort_desc=False,
    )
    assert price_total == 2
    assert [b.total_paid for b in price_filtered] == [185.0, 310.0]

    multi_filtered, multi_total = await list_bills(
        BillFilters(services=["zomato", "blinkit"], min_rating=None, detail_level=DetailLevel.FULL)
    )
    assert multi_total == 2
    assert {b.source_service for b in multi_filtered} == {"zomato", "blinkit"}

    # Updating nested BillCharges preserves Pydantic model properties and canonical merchant
    await upsert_merchant(
        MerchantCreate(
            raw_name="Blinkit Express Store",
            canonical_name="Blinkit Express",
            service="blinkit",
        )
    )
    updated_blinkit = await update_bill(
        str(multi_filtered[0].id) if multi_filtered[0].source_service == "blinkit" else str(multi_filtered[1].id),
        BillUpdate(
            merchant_name="Blinkit Express Store",
            charges=BillCharges(delivery_fee=25.0, handling_fee=9.0),
        ),
    )
    assert updated_blinkit is not None
    assert updated_blinkit.canonical_merchant == "Blinkit Express"
    assert updated_blinkit.hidden_fees_total == 34.0


async def test_sync_state_and_processed_email_persistence(
    initialized_fake_db: InMemoryAsyncDatabase,
) -> None:
    """SyncState and ProcessedEmail documents persist and enforce unique constraints."""
    sync_state = SyncState(
        source="gmail",
        account_email="user@example.com",
        status=SyncStatus.SYNCING,
        current_run_total=5,
    )
    await sync_state.insert()
    loaded = await SyncState.find_one({"source": "gmail"})
    assert loaded is not None
    assert loaded.current_run_total == 5

    email = ProcessedEmail(
        gmail_message_id="gmail-msg-99",
        sender="no-reply@zomato.com",
        subject="Order delivered",
        received_at=datetime(2026, 11, 22, 12, 0, tzinfo=timezone.utc),
        status=ProcessedEmailStatus.PROCESSED,
        service_detected="zomato",
        has_pdf_attachment=True,
    )
    await email.insert()
    with pytest.raises(DuplicateKeyError):
        await ProcessedEmail(
            gmail_message_id="gmail-msg-99",
            sender="no-reply@zomato.com",
            subject="Duplicate",
            received_at=datetime(2026, 11, 22, 12, 0, tzinfo=timezone.utc),
        ).insert()
