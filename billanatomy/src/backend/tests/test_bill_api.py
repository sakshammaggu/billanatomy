"""Comprehensive API integration tests for Bills CRUD, filtering, and analytics endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock

import httpx
import pytest
from beanie import init_beanie
from bson import ObjectId

from app.api import bills as bills_api_mod
from app.config import Settings
from app.database import DatabaseManager
from app.main import create_app
from app.models import (
    DOCUMENT_MODELS,
    Bill,
    BillCharges,
    BillDiscounts,
    BillItem,
    DetailLevel,
    EmailAttachmentMeta,
    Merchant,
    ProcessedEmail,
    ProcessedEmailStatus,
    SourceType,
    StoredPDF,
)
from tests.fake_mongo import InMemoryAsyncDatabase
from tests.pdf_fixtures import make_text_pdf


@pytest.fixture
def bill_api_settings() -> Settings:
    """Return isolated Settings for Bills API tests."""
    return Settings(
        _env_file=None,
        environment="development",
    )


@pytest.fixture
async def initialized_bill_api_db() -> InMemoryAsyncDatabase:
    """Initialize Beanie ODM with an isolated in-memory MongoDB instance."""
    db = InMemoryAsyncDatabase()
    await init_beanie(database=db, document_models=DOCUMENT_MODELS)  # type: ignore[arg-type]
    return db


@pytest.fixture
async def bill_api_client(
    bill_api_settings: Settings,
    initialized_bill_api_db: InMemoryAsyncDatabase,
) -> tuple[httpx.AsyncClient, DatabaseManager]:
    """Yield an async httpx client bound to FastAPI with initialized fake MongoDB."""
    manager = DatabaseManager()
    manager._database = initialized_bill_api_db  # type: ignore[assignment]
    manager._beanie_initialized = True
    manager.connect = AsyncMock(return_value=initialized_bill_api_db)  # type: ignore[method-assign]
    manager.disconnect = AsyncMock(return_value=None)  # type: ignore[method-assign]
    manager.ping = AsyncMock(return_value=True)  # type: ignore[method-assign]

    app = create_app(bill_api_settings, manager=manager)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        yield client, manager


async def _seed_rich_dataset() -> dict[str, Bill]:
    """Seed representative Wave 1 bills across Food, Rides, Quick Commerce, and Events."""
    await Merchant(
        raw_name="Biryani Blues - CP",
        canonical_name="Biryani Blues",
        service="zomato",
        vertical="food",
    ).insert()
    await Merchant(
        raw_name="Biryani Blues - Indiranagar",
        canonical_name="Biryani Blues",
        service="zomato",
        vertical="food",
    ).insert()

    # 1. Zomato Food #1 (Full, coupon, rated 5)
    zom1 = Bill(
        source_service="zomato",
        vertical="food",
        order_ref="ZOM-101",
        merchant_name="Biryani Blues - CP",
        canonical_merchant="Biryani Blues",
        order_date=datetime(2026, 11, 5, 19, 30, tzinfo=timezone.utc),
        items=[
            BillItem(name="Veg Dum Biryani", quantity=1, unit_price=300.0, line_total=300.0),
            BillItem(name="Gulab Jamun", quantity=2, unit_price=50.0, line_total=100.0),
        ],
        charges=BillCharges(delivery_fee=40.0, platform_fee=10.0, packaging_fee=20.0, taxes=20.0),
        discounts=BillDiscounts(coupon_code="BIRYANI50", coupon_discount=50.0),
        total_paid=440.0,
        detail_level=DetailLevel.FULL,
        source_type=SourceType.EMAIL,
        user_rating=5,
        user_notes="Hot and fresh biryani",
        user_tags=["dinner", "favorite"],
        is_reviewed=True,
    )
    await zom1.insert()

    # 2. Zomato Food #2 (Full, small fee-heavy order >25% fees, rated 2)
    zom2 = Bill(
        source_service="zomato",
        vertical="food",
        order_ref="ZOM-102",
        merchant_name="Biryani Blues - Indiranagar",
        canonical_merchant="Biryani Blues",
        order_date=datetime(2026, 11, 18, 22, 15, tzinfo=timezone.utc),
        items=[
            BillItem(name="Veg Dum Biryani", quantity=1, unit_price=140.0, line_total=140.0),
        ],
        charges=BillCharges(delivery_fee=50.0, platform_fee=10.0, surge_fee=20.0, taxes=10.0),
        discounts=BillDiscounts(),
        total_paid=230.0,  # hidden fees = 80 / 230 = 34.78%
        detail_level=DetailLevel.FULL,
        source_type=SourceType.PDF,
        user_rating=2,
        user_notes="Delayed and expensive fees",
        user_tags=["late-night", "waste"],
        is_reviewed=True,
    )
    await zom2.insert()

    # 3. Uber Ride #1 (Full, with distance, surge, route)
    uber1 = Bill(
        source_service="uber",
        vertical="rides",
        order_ref="UBR-201",
        merchant_name="Uber Premier",
        order_date=datetime(2026, 11, 10, 9, 0, tzinfo=timezone.utc),
        items=[BillItem(name="Base Fare", quantity=1, unit_price=180.0, line_total=180.0)],
        charges=BillCharges(surge_fee=60.0, platform_fee=10.0, taxes=10.0),
        discounts=BillDiscounts(),
        total_paid=260.0,  # hidden fees = 70 / 260 = 26.92%
        detail_level=DetailLevel.FULL,
        source_type=SourceType.EMAIL,
        metadata={
            "vehicle_type": "Uber Premier",
            "pickup": "Indiranagar",
            "drop": "MG Road",
            "distance_km": 10.0,
            "duration_minutes": 28,
        },
        user_rating=4,
        user_tags=["office"],
        is_reviewed=True,
    )
    await uber1.insert()

    # 4. Uber Ride #2 (Totals only, NO distance, same route)
    uber2 = Bill(
        source_service="uber",
        vertical="rides",
        order_ref="UBR-202",
        merchant_name="Uber Auto",
        order_date=datetime(2026, 12, 2, 18, 45, tzinfo=timezone.utc),
        items=[],
        charges=BillCharges(convenience_fee=10.0, taxes=5.0),
        discounts=BillDiscounts(),
        total_paid=140.0,
        detail_level=DetailLevel.TOTALS_ONLY,
        source_type=SourceType.MANUAL,
        metadata={
            "vehicle_type": "Uber Auto",
            "pickup": "Indiranagar",
            "drop": "MG Road",
        },
    )
    await uber2.insert()

    # 5. Blinkit Quick Commerce #1 (Full, small cart fee, low basket)
    blk1 = Bill(
        source_service="blinkit",
        vertical="quick_commerce",
        order_ref="BLK-301",
        merchant_name="Blinkit - Koramangala",
        order_date=datetime(2026, 11, 12, 11, 0, tzinfo=timezone.utc),
        items=[
            BillItem(name="Amul Gold Milk", quantity=2, unit_price=34.0, line_total=68.0),
            BillItem(name="Brown Bread", quantity=1, unit_price=45.0, line_total=45.0),
        ],
        charges=BillCharges(delivery_fee=25.0, handling_fee=9.0, small_cart_fee=20.0),
        discounts=BillDiscounts(),
        total_paid=167.0,  # hidden fees = 54 / 167 = 32.34%
        detail_level=DetailLevel.FULL,
        source_type=SourceType.EMAIL,
        user_rating=3,
        user_tags=["groceries"],
        is_reviewed=False,
    )
    await blk1.insert()

    # 6. Blinkit Quick Commerce #2 (Full, medium basket, repeat item)
    blk2 = Bill(
        source_service="blinkit",
        vertical="quick_commerce",
        order_ref="BLK-302",
        merchant_name="Blinkit - Koramangala",
        order_date=datetime(2026, 11, 26, 16, 0, tzinfo=timezone.utc),
        items=[
            BillItem(name="Amul Gold Milk", quantity=4, unit_price=34.0, line_total=136.0),
            BillItem(name="Olive Oil 1L", quantity=1, unit_price=540.0, line_total=540.0),
        ],
        charges=BillCharges(handling_fee=12.0),
        discounts=BillDiscounts(coupon_code="BLK30", coupon_discount=30.0),
        total_paid=658.0,
        detail_level=DetailLevel.FULL,
        source_type=SourceType.EMAIL,
    )
    await blk2.insert()

    # 7. District Events #1 (Movies, needs check)
    dst1 = Bill(
        source_service="district",
        vertical="events",
        order_ref="DST-401",
        merchant_name="Interstellar IMAX",
        order_date=datetime(2026, 11, 20, 14, 0, tzinfo=timezone.utc),
        items=[
            BillItem(
                name="IMAX Ticket",
                quantity=2,
                unit_price=400.0,
                line_total=800.0,
                category="movies",
            ),
        ],
        charges=BillCharges(convenience_fee=90.0, taxes=16.2),
        discounts=BillDiscounts(),
        total_paid=906.2,
        detail_level=DetailLevel.PARSED_NEEDS_CHECK,
        source_type=SourceType.EMAIL,
        metadata={
            "event_type": "movies",
            "venue": "PVR Phoenix IMAX",
            "ticket_count": 2,
        },
        user_rating=5,
        user_tags=["favorite", "weekend"],
        is_reviewed=True,
    )
    await dst1.insert()

    return {
        "zom1": zom1,
        "zom2": zom2,
        "uber1": uber1,
        "uber2": uber2,
        "blk1": blk1,
        "blk2": blk2,
        "dst1": dst1,
    }


async def test_empty_database_and_error_responses(
    bill_api_client: tuple[httpx.AsyncClient, DatabaseManager],
) -> None:
    """Empty DB returns clean zeroed responses, 404s for missing resources, and 503 when DB is down."""
    client, manager = bill_api_client

    list_resp = await client.get("/api/bills")
    assert list_resp.status_code == 200
    assert list_resp.json() == {
        "items": [],
        "total": 0,
        "page": 1,
        "limit": 20,
        "has_more": False,
    }

    overview = (await client.get("/api/bills/stats/overview")).json()
    assert overview["total_spend"] == 0.0
    assert overview["bill_count"] == 0
    assert overview["detail_coverage"]["full_coverage_pct"] == 0.0

    fees = (await client.get("/api/bills/stats/fees")).json()
    assert fees["total_hidden_fees"] == 0.0
    assert fees["biggest_offenders"] == []
    assert fees["discount_reality"]["fees_exceeded_discounts"] is False

    merchants = (await client.get("/api/bills/stats/merchants")).json()
    assert merchants == {
        "merchants": [],
        "total_merchants": 0,
        "total_spend": 0.0,
        "total_orders": 0,
    }

    timeline = (await client.get("/api/bills/stats/timeline")).json()
    assert timeline["points"] == []
    assert timeline["total_bills"] == 0

    ratings = (await client.get("/api/bills/stats/ratings")).json()
    assert ratings["rated_count"] == 0
    assert ratings["avg_rating"] is None
    assert len(ratings["rating_distribution"]) == 5

    food_empty = (await client.get("/api/bills/stats/food")).json()
    assert food_empty["vertical"] == "food"
    assert food_empty["bill_count"] == 0
    assert food_empty["food_insights"]["coupon_usage_count"] == 0

    assert (await client.get("/api/bills/stats/unknown_vertical")).status_code == 404
    assert (await client.get(f"/api/bills/{ObjectId()}")).status_code == 404
    assert (await client.get("/api/bills/not-a-valid-id")).status_code == 404
    assert (await client.delete(f"/api/bills/{ObjectId()}")).status_code == 404

    manager.ping = AsyncMock(return_value=False)  # type: ignore[method-assign]
    assert (await client.get("/api/bills")).status_code == 503
    assert (await client.get("/api/bills/stats/overview")).status_code == 503


async def test_bills_crud_lifecycle_nested_updates_and_validation(
    bill_api_client: tuple[httpx.AsyncClient, DatabaseManager],
) -> None:
    """POST, GET, PATCH (including nested charges/items & null rules), and DELETE work end-to-end."""
    client, _ = bill_api_client

    await Merchant(
        raw_name="Third Wave Coffee - HSR",
        canonical_name="Third Wave Coffee",
        service="zomato",
        vertical="food",
    ).insert()

    create_payload = {
        "source_service": "zomato",
        "order_ref": "ZOM-CREATE-1",
        "merchant_name": "Third Wave Coffee - HSR",
        "order_date": "2026-11-25T10:30:00Z",
        "items": [
            {"name": "Iced Americano", "quantity": 1, "unit_price": 220.0, "line_total": 220.0}
        ],
        "charges": {"delivery_fee": 25.0, "platform_fee": 5.0, "taxes": 12.5},
        "discounts": {"coupon_code": "COFFEE", "coupon_discount": 20.0},
        "total_paid": 242.5,
    }
    created_resp = await client.post("/api/bills", json=create_payload)
    assert created_resp.status_code == 201
    created = created_resp.json()
    bill_id = created["id"]
    assert created["vertical"] == "food"
    assert created["canonical_merchant"] == "Third Wave Coffee"
    assert created["source_type"] == "manual"
    assert created["detail_level"] == "full"
    assert created["items_subtotal"] == 220.0
    assert created["hidden_fees_total"] == 30.0

    # Duplicate (source_service, order_ref) returns 409 Conflict
    dup_resp = await client.post("/api/bills", json=create_payload)
    assert dup_resp.status_code == 409

    # GET single bill
    get_resp = await client.get(f"/api/bills/{bill_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["order_ref"] == "ZOM-CREATE-1"

    # PATCH nested charges/items & review fields (verifying model instances remain intact)
    patch_resp = await client.patch(
        f"/api/bills/{bill_id}",
        json={
            "charges": {"delivery_fee": 40.0, "platform_fee": 10.0, "taxes": 12.5},
            "items": [
                {"name": "Iced Americano", "quantity": 2, "unit_price": 220.0, "line_total": 440.0}
            ],
            "total_paid": 482.5,
            "user_rating": 5,
            "user_notes": "Smooth cold brew",
            "user_tags": ["Coffee", "favorite"],
            "is_reviewed": True,
        },
    )
    assert patch_resp.status_code == 200
    patched = patch_resp.json()
    assert patched["items_subtotal"] == 440.0
    assert patched["hidden_fees_total"] == 50.0
    assert patched["user_rating"] == 5
    assert patched["user_tags"] == ["coffee", "favorite"]
    assert patched["is_reviewed"] is True

    # Explicit null on nullable field clears it; explicit null on non-nullable fails 422
    clear_note_resp = await client.patch(f"/api/bills/{bill_id}", json={"user_notes": None})
    assert clear_note_resp.status_code == 200
    assert clear_note_resp.json()["user_notes"] is None

    bad_null_resp = await client.patch(f"/api/bills/{bill_id}", json={"charges": None})
    assert bad_null_resp.status_code == 422

    # Second bill to test order_ref collision on PATCH -> 409
    second_resp = await client.post(
        "/api/bills",
        json={
            "source_service": "zomato",
            "order_ref": "ZOM-CREATE-2",
            "merchant_name": "Subway",
            "order_date": "2026-11-26T10:30:00Z",
            "total_paid": 199.0,
        },
    )
    assert second_resp.status_code == 201
    second_id = second_resp.json()["id"]

    conflict_patch = await client.patch(
        f"/api/bills/{second_id}",
        json={"order_ref": "ZOM-CREATE-1"},
    )
    assert conflict_patch.status_code == 409

    # DELETE
    del_resp = await client.delete(f"/api/bills/{bill_id}")
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True
    assert (await client.get(f"/api/bills/{bill_id}")).status_code == 404


async def test_list_bills_filters_sorting_dates_and_pagination(
    bill_api_client: tuple[httpx.AsyncClient, DatabaseManager],
) -> None:
    """GET /api/bills supports multi-service, hyphenated vertical, inclusive date-only, text, and pagination."""
    client, _ = bill_api_client
    await _seed_rich_dataset()

    # Pagination
    p1 = (await client.get("/api/bills?page=1&limit=3&sort_by=order_date&sort_desc=true")).json()
    assert p1["total"] == 7
    assert len(p1["items"]) == 3
    assert p1["has_more"] is True
    assert [i["order_ref"] for i in p1["items"]] == ["UBR-202", "BLK-302", "DST-401"]

    p3 = (await client.get("/api/bills?page=3&limit=3&sort_by=order_date&sort_desc=true")).json()
    assert len(p3["items"]) == 1
    assert p3["has_more"] is False

    # Multi-service CSV & repeated params
    multi_srv = (await client.get("/api/bills?service=zomato,district")).json()
    assert multi_srv["total"] == 3
    assert {i["source_service"] for i in multi_srv["items"]} == {"zomato", "district"}

    repeated_srv = (await client.get("/api/bills?service=uber&service=blinkit")).json()
    assert repeated_srv["total"] == 4

    # Hyphenated vertical alias quick-commerce -> quick_commerce
    qc = (await client.get("/api/bills?vertical=quick-commerce")).json()
    assert qc["total"] == 2
    assert {i["source_service"] for i in qc["items"]} == {"blinkit"}

    # Inclusive calendar date-only boundary: 2026-11-18 includes 22:15Z ZOM-102
    date_filtered = (
        await client.get("/api/bills?date_from=2026-11-18&date_to=2026-11-18")
    ).json()
    assert date_filtered["total"] == 1
    assert date_filtered["items"][0]["order_ref"] == "ZOM-102"

    # Inverted date / amount bounds -> 422
    assert (await client.get("/api/bills?date_from=2026-11-20&date_to=2026-11-10")).status_code == 422
    assert (await client.get("/api/bills?min_amount=500&max_amount=100")).status_code == 422
    assert (await client.get("/api/bills?date_from=not-a-date")).status_code == 422

    # Combined filters: min_rating, tag, search, amount, sort_order=asc
    search_items = (await client.get("/api/bills?search=Amul%20Gold&sort_by=total_paid&sort_order=asc")).json()
    assert search_items["total"] == 2
    assert [i["order_ref"] for i in search_items["items"]] == ["BLK-301", "BLK-302"]

    rated = (await client.get("/api/bills?min_rating=5&tag=favorite")).json()
    assert rated["total"] == 2
    assert {i["order_ref"] for i in rated["items"]} == {"ZOM-101", "DST-401"}

    reviewed_only = (await client.get("/api/bills?is_reviewed=true&source_type=pdf")).json()
    assert reviewed_only["total"] == 1
    assert reviewed_only["items"][0]["order_ref"] == "ZOM-102"

    # Multi-detail_level CSV & repeated query params (orders needing attention)
    attention_csv = (
        await client.get("/api/bills?detail_level=totals_only,parsed_needs_check")
    ).json()
    assert attention_csv["total"] == 2
    assert {i["order_ref"] for i in attention_csv["items"]} == {"UBR-202", "DST-401"}

    attention_rep = (
        await client.get("/api/bills?detail_level=totals_only&detail_level=parsed_needs_check")
    ).json()
    assert attention_rep["total"] == 2
    assert {i["order_ref"] for i in attention_rep["items"]} == {"UBR-202", "DST-401"}

    assert (await client.get("/api/bills?detail_level=full")).json()["total"] == 5
    attention_overview = (
        await client.get("/api/bills/stats/overview?detail_level=totals_only,parsed_needs_check")
    ).json()
    assert attention_overview["bill_count"] == 2
    assert (await client.get("/api/bills?detail_level=invalid_level")).status_code == 422


async def test_overview_fees_merchants_timeline_and_ratings_stats(
    bill_api_client: tuple[httpx.AsyncClient, DatabaseManager],
) -> None:
    """Overview, fee analysis, merchants, timeline, and rating aggregations match exact seeded math."""
    client, _ = bill_api_client
    await _seed_rich_dataset()

    # 1. Overview stats
    ov = (await client.get("/api/bills/stats/overview")).json()
    # 440 + 230 + 260 + 140 + 167 + 658 + 906.2 = 2801.2
    assert ov["bill_count"] == 7
    assert ov["total_spend"] == 2801.2
    # Hidden fees: zom1(70) + zom2(80) + uber1(70) + uber2(10) + blk1(54) + blk2(12) + dst1(90) = 386.0
    assert ov["total_hidden_fees"] == 386.0
    # Taxes: 20 + 10 + 10 + 5 + 0 + 0 + 16.2 = 61.2
    assert ov["total_taxes"] == 61.2
    # Discounts: 50 + 30 = 80.0 -> net_fee_impact = 80 - 386 = -306.0
    assert ov["total_discounts"] == 80.0
    assert ov["net_fee_impact"] == -306.0
    assert ov["avg_order_value"] == 400.17
    assert ov["detail_coverage"] == {
        "full_count": 5,
        "totals_only_count": 1,
        "needs_check_count": 1,
        "total_count": 7,
        "full_coverage_pct": 71.43,
    }
    assert round(sum(v["share_pct"] for v in ov["by_vertical"]), 1) == 100.0
    assert ov["by_fee_type"][0]["fee_type"] == "delivery_fee"
    assert ov["by_fee_type"][0]["amount"] == 115.0

    # 2. Hidden Costs / Fees stats
    fees = (await client.get("/api/bills/stats/fees")).json()
    assert fees["total_hidden_fees"] == 386.0
    assert fees["bills_with_fees_count"] == 7
    assert fees["discount_reality"]["fees_exceeded_discounts"] is True
    assert fees["discount_reality"]["net_impact"] == -306.0
    # Offenders >= 25%: ZOM-102 (34.78%), BLK-301 (32.34%), UBR-201 (26.92%)
    assert [o["order_ref"] if "order_ref" in o else o["merchant_name"] for o in fees["biggest_offenders"]] == [
        "Biryani Blues - Indiranagar",
        "Blinkit - Koramangala",
        "Uber Premier",
    ]
    assert [round(o["fee_pct"], 2) for o in fees["biggest_offenders"]] == [34.78, 32.34, 26.92]
    assert [t["period"] for t in fees["monthly_trend"]] == ["2026-11", "2026-12"]
    assert fees["monthly_trend"][0]["bill_count"] == 6
    assert fees["monthly_trend"][1]["bill_count"] == 1

    # 3. Merchants stats (canonical Biryani Blues aggregates ZOM-101 + ZOM-102)
    merchants = (await client.get("/api/bills/stats/merchants?sort_by=total_spend")).json()
    by_name = {m["merchant"]: m for m in merchants["merchants"]}
    assert "Biryani Blues" in by_name
    bb = by_name["Biryani Blues"]
    assert bb["order_count"] == 2
    assert bb["total_spend"] == 670.0
    assert bb["total_hidden_fees"] == 150.0
    assert bb["avg_rating"] == 3.5
    assert bb["rated_count"] == 2
    assert bb["raw_names"] == ["Biryani Blues - CP", "Biryani Blues - Indiranagar"]

    # 4. Timeline stats (monthly & IST timezone offset check)
    tl_month = (await client.get("/api/bills/stats/timeline?granularity=month")).json()
    assert [p["period"] for p in tl_month["points"]] == ["2026-11", "2026-12"]
    assert tl_month["points"][0]["by_vertical"]["food"] == 670.0

    # UBR-202 is 2026-12-02 18:45Z -> in IST (+330 mins), that is 2026-12-03 00:15!
    tl_day_ist = (
        await client.get("/api/bills/stats/timeline?granularity=day&tz_offset_minutes=330&service=uber")
    ).json()
    assert [p["period"] for p in tl_day_ist["points"]] == ["2026-11-10", "2026-12-03"]

    tl_week = (await client.get("/api/bills/stats/timeline?granularity=week")).json()
    assert len(tl_week["points"]) >= 4

    # 5. Ratings stats
    ratings = (await client.get("/api/bills/stats/ratings")).json()
    assert ratings["total_bills"] == 7
    assert ratings["reviewed_count"] == 4
    assert ratings["rated_count"] == 5
    # Ratings: 5, 2, 4, 3, 5 -> avg = 19/5 = 3.8
    assert ratings["avg_rating"] == 3.8
    dist = {r["rating"]: r["count"] for r in ratings["rating_distribution"]}
    assert dist == {5: 2, 4: 1, 3: 1, 2: 1, 1: 0}
    assert ratings["top_tags"][0]["tag"] == "favorite"
    assert ratings["top_tags"][0]["count"] == 2
    assert ratings["top_rated_merchants"][0]["merchant"] == "Interstellar IMAX"
    assert ratings["lowest_rated_merchants"][0]["merchant"] == "Blinkit - Koramangala"
    assert ratings["lowest_rated_merchants"][0]["avg_rating"] == 3.0


async def test_vertical_stats_across_food_rides_quick_commerce_and_events(
    bill_api_client: tuple[httpx.AsyncClient, DatabaseManager],
) -> None:
    """Vertical stats compute Food, Rides, Quick Commerce, Events metrics and service subsection scoping."""
    client, _ = bill_api_client
    await _seed_rich_dataset()

    # 1. Food vertical (plus ?service=zomato subsection scoping)
    food = (await client.get("/api/bills/stats/food?service=zomato")).json()
    assert food["vertical"] == "food"
    assert food["service_scope"] == "zomato"
    assert food["total_spend"] == 670.0
    assert food["bill_count"] == 2
    assert food["food_insights"]["coupon_usage_count"] == 1
    assert food["food_insights"]["coupon_usage_pct"] == 50.0
    assert food["food_insights"]["avg_delivery_fee"] == 45.0
    assert food["food_insights"]["avg_fee_per_order"] == 75.0
    assert food["food_insights"]["top_dishes"][0]["name"] == "Veg Dum Biryani"
    assert food["food_insights"]["top_dishes"][0]["order_count"] == 2
    assert food["cost_split"][0]["component"] == "base_items"
    assert food["cost_split"][0]["amount"] == 540.0

    # Food subsection for coming-soon Swiggy returns clean empty stats
    swiggy_empty = (await client.get("/api/bills/stats/food?service=swiggy")).json()
    assert swiggy_empty["vertical"] == "food"
    assert swiggy_empty["service_scope"] == "swiggy"
    assert swiggy_empty["bill_count"] == 0
    assert swiggy_empty["total_spend"] == 0.0
    assert swiggy_empty["cost_split"] == []

    # Food date window + restaurant/dish order filtering
    food_nov = (
        await client.get(
            "/api/bills/stats/food?service=zomato&date_from=2026-11-01&date_to=2026-11-10"
        )
    ).json()
    assert food_nov["bill_count"] == 1
    assert food_nov["total_spend"] == 440.0
    by_merchant = (
        await client.get("/api/bills?vertical=food&merchant=Biryani%20Blues")
    ).json()
    assert by_merchant["total"] == 2
    by_dish = (
        await client.get("/api/bills?vertical=food&search=Gulab%20Jamun")
    ).json()
    assert by_dish["total"] == 1
    assert by_dish["items"][0]["order_ref"] == "ZOM-101"

    # 2. Rides vertical (verifies cost/km excludes distance-less ride UBR-202!)
    rides = (await client.get("/api/bills/stats/rides?service=uber")).json()
    assert rides["total_spend"] == 400.0
    ri = rides["rides_insights"]
    assert ri["total_distance_km"] == 10.0
    assert ri["rides_with_distance_count"] == 1
    assert ri["total_duration_minutes"] == 28
    # Only UBR-201 (260.0 / 10.0 km = 26.0/km), NOT 400/10
    assert ri["avg_cost_per_km"] == 26.0
    assert ri["total_surge_fee"] == 60.0
    assert ri["surge_rides_count"] == 1
    assert ri["surge_rides_pct"] == 50.0
    assert ri["frequent_routes"][0]["route_label"] == "Indiranagar → MG Road"
    assert ri["frequent_routes"][0]["ride_count"] == 2
    assert ri["frequent_routes"][0]["avg_fare"] == 200.0
    assert ri["frequent_routes"][0]["avg_distance_km"] == 10.0
    assert len(ri["cost_per_km_by_hour"]) == 2

    # 3. Quick Commerce vertical (both hyphenated URL & underscore slug)
    qc = (await client.get("/api/bills/stats/quick-commerce?service=blinkit")).json()
    assert qc["vertical"] == "quick_commerce"
    qci = qc["quick_commerce_insights"]
    assert qci["orders_per_week"] == 0.99  # 2 orders across 14d 5h (2.03 weeks)
    assert qci["avg_basket_size"] == 412.5
    qc_bounded = (
        await client.get(
            "/api/bills/stats/quick-commerce?service=blinkit"
            "&date_from=2026-11-12&date_to=2026-11-26"
        )
    ).json()
    assert qc_bounded["bill_count"] == 2
    assert qc_bounded["quick_commerce_insights"]["orders_per_week"] == 0.93
    assert qci["avg_items_per_order"] == 4.0  # (3 + 5) / 2
    assert qci["small_cart_orders_count"] == 1
    assert qci["small_cart_orders_pct"] == 50.0
    assert qci["total_small_cart_fees"] == 20.0
    assert qci["total_handling_fees"] == 21.0
    assert qci["most_bought_items"][0]["name"] == "Amul Gold Milk"
    assert qci["most_bought_items"][0]["total_quantity"] == 6
    hist = {b["label"]: b["order_count"] for b in qci["basket_histogram"]}
    assert hist == {
        "₹0–₹199": 1,
        "₹200–₹499": 0,
        "₹500–₹999": 1,
        "₹1,000–₹1,999": 0,
        "₹2,000+": 0,
    }

    # 4. Events vertical
    events = (await client.get("/api/bills/stats/events?service=district")).json()
    ei = events["events_insights"]
    assert ei["total_bookings"] == 1
    assert ei["total_tickets"] == 2
    assert ei["total_convenience_fees"] == 90.0
    assert ei["avg_convenience_fee"] == 90.0
    assert ei["spend_by_type"][0]["event_type"] == "movies"
    assert ei["top_venues"][0]["venue"] == "PVR Phoenix IMAX"


async def test_food_cost_split_handles_totals_only_bill_with_discount(
    bill_api_client: tuple[httpx.AsyncClient, DatabaseManager],
) -> None:
    """Food cost split restores pre-discount base item spend for totals-only bills with coupons."""
    client, _ = bill_api_client
    await Bill(
        source_service="zomato",
        vertical="food",
        order_ref="ZOM-TOTALS-DISC",
        merchant_name="Truffles",
        order_date=datetime(2026, 12, 1, 20, 0, tzinfo=timezone.utc),
        items=[],
        charges=BillCharges(delivery_fee=40.0, platform_fee=10.0, taxes=20.0),
        discounts=BillDiscounts(coupon_code="SAVE50", coupon_discount=50.0),
        total_paid=320.0,  # implies base food = 320 + 50 - (40 + 10 + 20) = 300.0
        detail_level=DetailLevel.TOTALS_ONLY,
        source_type=SourceType.MANUAL,
    ).insert()

    food = (await client.get("/api/bills/stats/food?service=zomato")).json()
    split_by_key = {item["component"]: item["amount"] for item in food["cost_split"]}
    assert split_by_key["base_items"] == 300.0
    assert split_by_key["delivery_fee"] == 40.0
    assert split_by_key["platform_fee"] == 10.0
    assert split_by_key["taxes"] == 20.0
    assert round(sum(item["share_pct"] for item in food["cost_split"]), 1) == 100.0


async def test_uploaded_and_legacy_pdfs_stored_and_served_with_proper_names(
    bill_api_client: tuple[httpx.AsyncClient, DatabaseManager],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Uploaded PDFs persist to StoredPDF with proper filenames and GET /{bill_id}/pdfs/{sha256} serves inline PDFs."""
    client, _ = bill_api_client

    zomato_pdf = make_text_pdf(
        [
            "Zomato Limited",
            "Order Summary",
            "Restaurant Name: Truffles",
            "Order ID: 8914588099",
            "Order Time: 03 December 2026, 08:04 PM",
            "1 x All American Cheese Burger    ₹420.00",
            "Platform fee    ₹10.00",
            "Total    ₹430.00",
        ]
    )
    upload_resp = await client.post(
        "/api/bills/upload-pdf",
        files={"file": ("Order_ID_8914588099.pdf", zomato_pdf, "application/pdf")},
    )
    assert upload_resp.status_code == 200
    uploaded = upload_resp.json()
    bill_id = uploaded["bill"]["id"]
    source_pdfs = uploaded["bill"]["source_pdfs"]
    assert len(source_pdfs) == 1
    assert source_pdfs[0]["filename"] == "Zomato_Truffles_Order_Summary_8914588099.pdf"
    assert source_pdfs[0]["label"] == "Order Summary Receipt"
    sha = source_pdfs[0]["sha256"]

    stored = await StoredPDF.find_one(StoredPDF.sha256 == sha)
    assert stored is not None
    assert stored.filename == "Zomato_Truffles_Order_Summary_8914588099.pdf"

    detail_resp = await client.get(f"/api/bills/{bill_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["order_date_has_time"] is True
    assert detail_resp.json()["source_pdfs"][0]["sha256"] == sha

    pdf_resp = await client.get(f"/api/bills/{bill_id}/pdfs/{sha}")
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"].startswith("application/pdf")
    assert "Zomato_Truffles_Order_Summary_8914588099.pdf" in pdf_resp.headers["content-disposition"]
    assert pdf_resp.content.startswith(b"%PDF")

    # Unrelated digest is rejected cleanly
    assert (await client.get(f"/api/bills/{bill_id}/pdfs/{'0' * 64}")).status_code == 404

    # Legacy Gmail multi-PDF lazy fetch fallback when StoredPDF was not yet cached
    att_bytes = make_text_pdf(["User Charge Invoice", "Platform Fee ₹15.00"])
    import hashlib

    att_sha = hashlib.sha256(att_bytes).hexdigest()
    legacy_bill = await Bill(
        source_service="zomato",
        vertical="food",
        order_ref="8905928892",
        merchant_name="BLR Brewing Co.",
        order_date=datetime(2026, 12, 1, 14, 25, tzinfo=timezone.utc),
        total_paid=512.0,
        detail_level=DetailLevel.FULL,
        source_type=SourceType.PDF,
        source_email_id="msg-legacy-multi",
        source_file_path="Order_ID_8905928892.pdf",
    ).insert()
    await ProcessedEmail(
        gmail_message_id="msg-legacy-multi",
        sender="Zomato <noreply@zomato.com>",
        subject="Your Zomato order",
        received_at=datetime(2026, 12, 1, 14, 25, tzinfo=timezone.utc),
        status=ProcessedEmailStatus.PROCESSED,
        service_detected="zomato",
        bill_id=str(legacy_bill.id),
        has_pdf_attachment=True,
        attachments=[
            EmailAttachmentMeta(
                attachment_id="att-fee",
                filename="User_Charge_Invoice8905928892.pdf",
                mime_type="application/pdf",
                size_bytes=len(att_bytes),
                is_pdf=True,
                sha256=att_sha,
            )
        ],
    ).insert()

    monkeypatch.setattr(
        bills_api_mod,
        "fetch_gmail_attachment_bytes",
        AsyncMock(return_value=att_bytes),
    )
    legacy_detail = (await client.get(f"/api/bills/{legacy_bill.id}")).json()
    assert len(legacy_detail["source_pdfs"]) == 1
    assert (
        legacy_detail["source_pdfs"][0]["filename"]
        == "Zomato_BLR_Brewing_Co_Platform_Fee_Invoice_8905928892.pdf"
    )
    fetched_pdf = await client.get(f"/api/bills/{legacy_bill.id}/pdfs/{att_sha}")
    assert fetched_pdf.status_code == 200
    assert fetched_pdf.content == att_bytes
    assert await StoredPDF.find_one(StoredPDF.sha256 == att_sha) is not None


async def test_rides_stats_subsection_scoping_hourly_ist_and_ride_filters(
    bill_api_client: tuple[httpx.AsyncClient, DatabaseManager],
) -> None:
    """Rides stats support Rapido coming-soon empty state, IST hourly buckets, and ride list filters."""
    client, _ = bill_api_client
    await _seed_rich_dataset()

    # Additional Uber Go + Uber Go Sedan rides to verify exact vehicle_type & route filtering
    await Bill(
        source_service="uber",
        vertical="rides",
        order_ref="UBR-203",
        merchant_name="Uber Go",
        order_date=datetime(2026, 11, 14, 4, 30, tzinfo=timezone.utc),  # 10:00 IST
        items=[BillItem(name="Uber Go Fare", quantity=1, unit_price=150.0, line_total=150.0)],
        charges=BillCharges(other_charges=10.0, taxes=8.0),
        discounts=BillDiscounts(),
        total_paid=168.0,
        detail_level=DetailLevel.FULL,
        source_type=SourceType.EMAIL,
        metadata={
            "vehicle_type": "Uber Go",
            "pickup": "Koramangala 4th Block",
            "drop": "Kempegowda International Airport",
            "distance_km": 42.0,
            "duration_minutes": 65,
            "license_plate": "KA02AE9053",
            "pickup_time": "10:00 AM",
            "drop_time": "11:05 AM",
            "driver_name": "Suresh",
            "driver_rating": 4.95,
            "pickup_lat": 12.9352,
            "pickup_lng": 77.6245,
            "drop_lat": 13.1986,
            "drop_lng": 77.7066,
        },
    ).insert()
    await Bill(
        source_service="uber",
        vertical="rides",
        order_ref="UBR-204",
        merchant_name="Uber Go Sedan",
        order_date=datetime(2026, 11, 15, 13, 0, tzinfo=timezone.utc),  # 18:30 IST
        items=[BillItem(name="Uber Go Sedan Fare", quantity=1, unit_price=240.0, line_total=240.0)],
        charges=BillCharges(surge_fee=40.0, taxes=14.0),
        discounts=BillDiscounts(coupon_code="RIDE20", coupon_discount=20.0),
        total_paid=274.0,
        detail_level=DetailLevel.FULL,
        source_type=SourceType.EMAIL,
        metadata={
            "vehicle_type": "Uber Go Sedan",
            "pickup": "Koramangala 4th Block",
            "drop": "Whitefield",
            "distance_km": "18.0",
            "duration_minutes": 45,
            "driver_name": "Mahesh",
        },
    ).insert()

    # Coming-soon Rapido subsection returns clean empty stats
    rapido_empty = (await client.get("/api/bills/stats/rides?service=rapido")).json()
    assert rapido_empty["vertical"] == "rides"
    assert rapido_empty["service_scope"] == "rapido"
    assert rapido_empty["bill_count"] == 0
    assert rapido_empty["total_spend"] == 0.0
    assert rapido_empty["cost_split"] == []
    assert rapido_empty["rides_insights"]["avg_cost_per_km"] is None
    assert rapido_empty["rides_insights"]["cost_per_km_by_hour"] == []
    assert rapido_empty["rides_insights"]["frequent_routes"] == []

    # Uber subsection with IST timezone (+330)
    rides_ist = (
        await client.get("/api/bills/stats/rides?service=uber&tz_offset_minutes=330")
    ).json()
    assert rides_ist["bill_count"] == 4
    # 260 + 140 + 168 + 274 = 842.0
    assert rides_ist["total_spend"] == 842.0
    ri = rides_ist["rides_insights"]
    # Distance rides: UBR-201 (10km, 260), UBR-203 (42km, 168), UBR-204 (18km, 274) => 70km, 702.0 => 10.03/km
    assert ri["total_distance_km"] == 70.0
    assert ri["rides_with_distance_count"] == 3
    assert ri["avg_cost_per_km"] == 10.03
    assert ri["total_surge_fee"] == 100.0
    assert ri["surge_rides_count"] == 2
    assert ri["surge_rides_pct"] == 50.0
    assert [h["hour"] for h in ri["cost_per_km_by_hour"]] == [0, 10, 14, 18]
    hour_14 = next(h for h in ri["cost_per_km_by_hour"] if h["hour"] == 14)
    assert hour_14["avg_cost_per_km"] == 26.0
    hour_0 = next(h for h in ri["cost_per_km_by_hour"] if h["hour"] == 0)
    assert hour_0["avg_cost_per_km"] is None
    assert hour_0["avg_fare"] == 140.0

    # Date-window scoping
    nov_rides = (
        await client.get(
            "/api/bills/stats/rides?service=uber&date_from=2026-11-01&date_to=2026-11-30"
        )
    ).json()
    assert nov_rides["bill_count"] == 3
    assert nov_rides["total_spend"] == 702.0
    nov_split = {item["component"]: item["amount"] for item in nov_rides["cost_split"]}
    assert nov_split["base_items"] == 570.0
    assert nov_split["surge_fee"] == 100.0
    assert nov_split["platform_fee"] == 10.0
    assert nov_split["other_charges"] == 10.0
    assert nov_split["taxes"] == 32.0

    # Exact vehicle_type filter distinguishes "Uber Go" from "Uber Go Sedan"
    go_only = (
        await client.get("/api/bills?vertical=rides&vehicle_type=Uber%20Go")
    ).json()
    assert go_only["total"] == 1
    assert go_only["items"][0]["order_ref"] == "UBR-203"

    # Pickup + Drop route filter
    route_filtered = (
        await client.get(
            "/api/bills?vertical=rides&pickup=Indiranagar&drop=MG%20Road"
        )
    ).json()
    assert route_filtered["total"] == 2
    assert {item["order_ref"] for item in route_filtered["items"]} == {"UBR-201", "UBR-202"}

    # Surge filter
    surge_only = (
        await client.get("/api/bills?vertical=rides&has_surge=true")
    ).json()
    assert surge_only["total"] == 2
    assert {item["order_ref"] for item in surge_only["items"]} == {"UBR-201", "UBR-204"}

    no_surge = (
        await client.get("/api/bills?vertical=rides&has_surge=false")
    ).json()
    assert no_surge["total"] == 2
    assert {item["order_ref"] for item in no_surge["items"]} == {"UBR-202", "UBR-203"}

    # Search across pickup, drop, and driver metadata
    by_drop = (
        await client.get("/api/bills?vertical=rides&search=Kempegowda")
    ).json()
    assert by_drop["total"] == 1
    assert by_drop["items"][0]["order_ref"] == "UBR-203"

    by_driver = (
        await client.get("/api/bills?vertical=rides&search=Mahesh")
    ).json()
    assert by_driver["total"] == 1
    assert by_driver["items"][0]["order_ref"] == "UBR-204"

    # License plate search & compact ride metadata on BillSummary + FrequentRouteStat coords
    by_plate = (
        await client.get("/api/bills?vertical=rides&search=KA02AE9053")
    ).json()
    assert by_plate["total"] == 1
    ubr203_summary = by_plate["items"][0]
    assert ubr203_summary["order_ref"] == "UBR-203"
    assert ubr203_summary["metadata"]["license_plate"] == "KA02AE9053"
    assert ubr203_summary["metadata"]["pickup_time"] == "10:00 AM"
    assert ubr203_summary["metadata"]["drop_time"] == "11:05 AM"
    assert ubr203_summary["metadata"]["driver_rating"] == 4.95
    assert ubr203_summary["metadata"]["pickup_lat"] == 12.9352

    airport_route = next(
        r for r in ri["frequent_routes"] if "Airport" in r["drop"]
    )
    assert airport_route["pickup_lat"] == 12.9352
    assert airport_route["drop_lat"] == 13.1986


async def test_quick_commerce_stats_filters_small_cart_and_summary_fields(
    bill_api_client: tuple[httpx.AsyncClient, DatabaseManager],
) -> None:
    """Quick Commerce stats, small-cart fee metrics, histogram, totals-only coverage, and filters work end-to-end."""
    client, _ = bill_api_client

    # Seed Blinkit bills: 2 full (1 small-cart, 1 high basket), 1 totals-only, 1 small-cart boundary
    await Bill(
        source_service="blinkit",
        vertical="quick_commerce",
        order_ref="BLK-QC-101",
        merchant_name="Blinkit - Indiranagar Hub",
        order_date=datetime(2026, 11, 2, 10, 0, tzinfo=timezone.utc),
        items=[
            BillItem(name="Amul Gold Milk", quantity=2, unit_price=34.0, line_total=68.0),
            BillItem(name="Brown Bread", quantity=1, unit_price=45.0, line_total=45.0),
        ],
        charges=BillCharges(
            delivery_fee=25.0,
            handling_fee=9.0,
            small_cart_fee=20.0,
            surge_fee=10.0,
        ),
        discounts=BillDiscounts(),
        total_paid=177.0,
        detail_level=DetailLevel.FULL,
        source_type=SourceType.PDF,
        metadata={"store_name": "Blinkit - Indiranagar Hub", "mrp_savings": 14.0},
    ).insert()

    await Bill(
        source_service="blinkit",
        vertical="quick_commerce",
        order_ref="BLK-QC-102",
        merchant_name="Blinkit - Koramangala Hub",
        order_date=datetime(2026, 11, 9, 14, 0, tzinfo=timezone.utc),
        items=[
            BillItem(name="Hass Avocado", quantity=1, unit_price=130.0, line_total=130.0),
        ],
        charges=BillCharges(handling_fee=4.0, small_cart_fee=30.0),
        discounts=BillDiscounts(),
        total_paid=164.0,
        detail_level=DetailLevel.FULL,
        source_type=SourceType.EMAIL,
        metadata={"store_name": "Blinkit - Koramangala Hub"},
    ).insert()

    await Bill(
        source_service="blinkit",
        vertical="quick_commerce",
        order_ref="BLK-QC-103",
        merchant_name="Blinkit",
        order_date=datetime(2026, 11, 16, 18, 0, tzinfo=timezone.utc),
        items=[],
        charges=BillCharges(),
        discounts=BillDiscounts(),
        total_paid=299.0,
        detail_level=DetailLevel.TOTALS_ONLY,
        source_type=SourceType.EMAIL,
        metadata={"invoice_source": "email_summary_only"},
    ).insert()

    await Bill(
        source_service="blinkit",
        vertical="quick_commerce",
        order_ref="BLK-QC-104",
        merchant_name="Blinkit - Indiranagar Hub",
        order_date=datetime(2026, 11, 23, 20, 0, tzinfo=timezone.utc),
        items=[
            BillItem(name="Amul Gold Milk", quantity=4, unit_price=34.0, line_total=136.0),
            BillItem(name="Olive Oil 1L", quantity=2, unit_price=950.0, line_total=1900.0),
            BillItem(name="Eggs Pack", quantity=2, unit_price=90.0, line_total=180.0),
            BillItem(name="Greek Yogurt", quantity=1, unit_price=120.0, line_total=120.0),
        ],
        charges=BillCharges(handling_fee=12.0),
        discounts=BillDiscounts(coupon_code="BLINK50", coupon_discount=50.0),
        total_paid=2298.0,
        detail_level=DetailLevel.FULL,
        source_type=SourceType.PDF,
        metadata={
            "store_name": "Blinkit - Indiranagar Hub",
            "mrp_savings": 120.0,
            "invoice_source": "email_link",
        },
    ).insert()

    qc = (await client.get("/api/bills/stats/quick-commerce?service=blinkit")).json()
    assert qc["vertical"] == "quick_commerce"
    assert qc["service_scope"] == "blinkit"
    assert qc["bill_count"] == 4
    # 177 + 164 + 299 + 2298 = 2938.0
    assert qc["total_spend"] == 2938.0
    # Hidden fees: (25+9+20+10) + (4+30) + 0 + 12 = 110.0
    assert qc["total_hidden_fees"] == 110.0
    assert qc["detail_coverage"] == {
        "full_count": 3,
        "totals_only_count": 1,
        "needs_check_count": 0,
        "total_count": 4,
        "full_coverage_pct": 75.0,
    }

    qci = qc["quick_commerce_insights"]
    # 4 orders across 21d 10h = 3.06 weeks -> 4 / 3.0595 = 1.31
    assert qci["orders_per_week"] == 1.31
    assert qci["avg_basket_size"] == 734.5
    # 3 itemized orders with quantities: (2+1) + 1 + (4+2+2+1) = 13 / 3 = 4.33
    assert qci["avg_items_per_order"] == 4.33
    assert qci["small_cart_orders_count"] == 2
    assert qci["small_cart_orders_pct"] == 50.0
    assert qci["total_small_cart_fees"] == 50.0
    assert qci["avg_small_cart_fee"] == 25.0
    # (177 + 164) / 2 = 170.5
    assert qci["small_cart_avg_basket"] == 170.5
    assert qci["total_handling_fees"] == 25.0
    assert qci["total_delivery_fees"] == 25.0
    assert qci["total_surge_fees"] == 10.0
    assert qci["avg_fee_per_order"] == 27.5
    assert qci["total_mrp_savings"] == 134.0
    assert qci["most_bought_items"][0]["name"] == "Amul Gold Milk"
    assert qci["most_bought_items"][0]["total_quantity"] == 6
    assert qci["most_bought_items"][0]["order_count"] == 2

    hist = {b["label"]: (b["order_count"], b["total_spend"]) for b in qci["basket_histogram"]}
    assert hist == {
        "₹0–₹199": (2, 341.0),
        "₹200–₹499": (1, 299.0),
        "₹500–₹999": (0, 0.0),
        "₹1,000–₹1,999": (0, 0.0),
        "₹2,000+": (1, 2298.0),
    }

    # Small-cart filter on GET /api/bills
    sc_only = (await client.get("/api/bills?vertical=quick_commerce&has_small_cart=true")).json()
    assert sc_only["total"] == 2
    assert {item["order_ref"] for item in sc_only["items"]} == {"BLK-QC-101", "BLK-QC-102"}

    no_sc = (await client.get("/api/bills?vertical=quick_commerce&has_small_cart=false")).json()
    assert no_sc["total"] == 2
    assert {item["order_ref"] for item in no_sc["items"]} == {"BLK-QC-103", "BLK-QC-104"}

    # Basket bucket boundary filter + compact BillSummary preview fields
    low_basket = (
        await client.get("/api/bills?vertical=quick_commerce&min_amount=0&max_amount=199.99")
    ).json()
    assert low_basket["total"] == 2
    blk101_summary = next(i for i in low_basket["items"] if i["order_ref"] == "BLK-QC-101")
    assert blk101_summary["small_cart_fee"] == 20.0
    assert blk101_summary["handling_fee"] == 9.0
    assert blk101_summary["items_preview"] == ["Amul Gold Milk", "Brown Bread"]
    assert blk101_summary["metadata"]["mrp_savings"] == 14.0

    # Items preview capped at 3 on BillSummary & empty on totals_only
    full_bills = (await client.get("/api/bills?vertical=quick_commerce&detail_level=full")).json()
    blk104_summary = next(i for i in full_bills["items"] if i["order_ref"] == "BLK-QC-104")
    assert blk104_summary["items_count"] == 4
    assert blk104_summary["items_preview"] == ["Amul Gold Milk", "Olive Oil 1L", "Eggs Pack"]

    totals_only_bills = (
        await client.get("/api/bills?vertical=quick_commerce&detail_level=totals_only")
    ).json()
    assert totals_only_bills["total"] == 1
    assert totals_only_bills["items"][0]["order_ref"] == "BLK-QC-103"
    assert totals_only_bills["items"][0]["items_preview"] == []

    # Empty date window returns clean zeroed QuickCommerceVerticalMetrics
    empty_qc = (
        await client.get(
            "/api/bills/stats/quick-commerce?service=blinkit&date_from=2025-01-01&date_to=2025-01-31"
        )
    ).json()
    assert empty_qc["bill_count"] == 0
    assert empty_qc["quick_commerce_insights"]["orders_per_week"] == 0.0
    assert empty_qc["quick_commerce_insights"]["small_cart_orders_count"] == 0
    assert len(empty_qc["quick_commerce_insights"]["basket_histogram"]) == 5


async def test_events_stats_subsection_filters_and_booking_breakdown(
    bill_api_client: tuple[httpx.AsyncClient, DatabaseManager],
) -> None:
    """Events stats, per-booking convenience fee breakdown, type/venue filters, and metadata search work end-to-end."""
    client, _ = bill_api_client

    # 1. District Movie booking with F&B add-on + bundled PDF metadata
    await Bill(
        source_service="district",
        vertical="events",
        order_ref="TUAUDVV",
        merchant_name="Ramayana",
        order_date=datetime(2026, 11, 9, 20, 32, tzinfo=timezone.utc),
        items=[
            BillItem(
                name="IMAX 3D Ticket",
                quantity=2,
                unit_price=750.0,
                line_total=1500.0,
                category="movies",
            ),
            BillItem(
                name="Large Caramel Popcorn",
                quantity=1,
                unit_price=380.0,
                line_total=380.0,
                category="food_and_beverage",
            ),
        ],
        charges=BillCharges(convenience_fee=75.0, taxes=13.5),
        discounts=BillDiscounts(),
        total_paid=1968.5,
        detail_level=DetailLevel.FULL,
        source_type=SourceType.EMAIL,
        metadata={
            "event_name": "Ramayana",
            "event_type": "movies",
            "venue": "PVR Nexus, Bengaluru",
            "screen": "Audi 1 IMAX",
            "seats": "J12, J13",
            "event_date": "10 Nov 2026, 07:30 PM",
            "ticket_count": 2,
            "booking_id": "TUAUDVV",
            "district_order_id": "10000088485596",
            "district_bundle_emails": 3,
            "district_bundle_pdfs": 2,
        },
    ).insert()

    # 2. District Concert booking (highest convenience fee)
    await Bill(
        source_service="district",
        vertical="events",
        order_ref="DST-CON-901",
        merchant_name="Coldplay: Music of the Spheres",
        order_date=datetime(2026, 11, 20, 14, 0, tzinfo=timezone.utc),
        items=[
            BillItem(
                name="Gold Standing Pass",
                quantity=2,
                unit_price=4500.0,
                line_total=9000.0,
                category="concerts",
            )
        ],
        charges=BillCharges(convenience_fee=500.0, taxes=90.0),
        discounts=BillDiscounts(),
        total_paid=9590.0,
        detail_level=DetailLevel.FULL,
        source_type=SourceType.EMAIL,
        metadata={
            "event_name": "Coldplay: Music of the Spheres",
            "event_type": "concerts",
            "venue": "DY Patil Stadium, Navi Mumbai",
            "seats": "Gold Standing",
            "event_date": "18 Jan 2027, 07:00 PM",
            "ticket_count": 2,
            "booking_id": "DST-CON-901",
        },
    ).insert()

    # 3. District Dining booking (zero convenience fee)
    await Bill(
        source_service="district",
        vertical="events",
        order_ref="DST-DIN-204",
        merchant_name="Burma Burma",
        order_date=datetime(2026, 11, 25, 19, 45, tzinfo=timezone.utc),
        items=[],
        charges=BillCharges(),
        discounts=BillDiscounts(other_discount=300.0),
        total_paid=1700.0,
        detail_level=DetailLevel.TOTALS_ONLY,
        source_type=SourceType.EMAIL,
        metadata={
            "event_name": "Burma Burma",
            "event_type": "dining",
            "venue": "Indiranagar, Bengaluru",
            "booking_id": "DST-DIN-204",
        },
    ).insert()

    # Events vertical stats + District subsection scoping
    ev = (await client.get("/api/bills/stats/events?service=district")).json()
    assert ev["vertical"] == "events"
    assert ev["service_scope"] == "district"
    assert ev["bill_count"] == 3
    # 1968.5 + 9590.0 + 1700.0 = 13258.5
    assert ev["total_spend"] == 13258.5
    ei = ev["events_insights"]
    assert ei["total_bookings"] == 3
    assert ei["total_tickets"] == 4
    assert ei["total_convenience_fees"] == 575.0
    assert ei["avg_convenience_fee"] == 191.67
    assert ei["bookings_with_conv_fee_count"] == 2
    assert ei["max_convenience_fee"] == 500.0
    assert ei["total_fnb_spend"] == 380.0
    assert ei["bookings_with_fnb_count"] == 1
    assert [t["event_type"] for t in ei["spend_by_type"]] == ["concerts", "movies", "dining"]
    assert ei["top_venues"][0]["venue"] == "DY Patil Stadium, Navi Mumbai"
    assert ei["top_venues"][1]["ticket_count"] == 2
    assert [b["merchant_name"] for b in ei["booking_fee_breakdown"]] == [
        "Coldplay: Music of the Spheres",
        "Ramayana",
        "Burma Burma",
    ]
    assert ei["booking_fee_breakdown"][0]["convenience_fee"] == 500.0
    assert ei["booking_fee_breakdown"][0]["taxes"] == 90.0
    assert ei["booking_fee_breakdown"][1]["convenience_fee"] == 75.0
    assert ei["booking_fee_breakdown"][2]["convenience_fee"] == 0.0

    # BookMyShow (Wave 2 coming soon) returns clean empty stats
    bms_empty = (await client.get("/api/bills/stats/events?service=bookmyshow")).json()
    assert bms_empty["vertical"] == "events"
    assert bms_empty["service_scope"] == "bookmyshow"
    assert bms_empty["bill_count"] == 0
    assert bms_empty["events_insights"]["total_bookings"] == 0
    assert bms_empty["events_insights"]["booking_fee_breakdown"] == []

    # Event type & venue filters + metadata search + BillSummary fields
    movies_only = (await client.get("/api/bills?vertical=events&event_type=movies")).json()
    assert movies_only["total"] == 1
    mov_summary = movies_only["items"][0]
    assert mov_summary["order_ref"] == "TUAUDVV"
    assert mov_summary["convenience_fee"] == 75.0
    assert mov_summary["taxes"] == 13.5
    assert mov_summary["metadata"]["venue"] == "PVR Nexus, Bengaluru"
    assert mov_summary["metadata"]["screen"] == "Audi 1 IMAX"
    assert mov_summary["metadata"]["seats"] == "J12, J13"
    assert mov_summary["metadata"]["district_bundle_pdfs"] == 2

    venue_only = (
        await client.get("/api/bills?vertical=events&venue=DY%20Patil%20Stadium%2C%20Navi%20Mumbai")
    ).json()
    assert venue_only["total"] == 1
    assert venue_only["items"][0]["order_ref"] == "DST-CON-901"

    by_seats = (await client.get("/api/bills?vertical=events&search=J13")).json()
    assert by_seats["total"] == 1
    assert by_seats["items"][0]["order_ref"] == "TUAUDVV"

    by_dist_order = (await client.get("/api/bills?vertical=events&search=10000088485596")).json()
    assert by_dist_order["total"] == 1
    assert by_dist_order["items"][0]["order_ref"] == "TUAUDVV"


async def test_hidden_costs_fee_type_filter_offender_count_and_breakdown(
    bill_api_client: tuple[httpx.AsyncClient, DatabaseManager],
) -> None:
    """Fee stats report per-type bill counts, uncapped offender totals, date-only flags, discount math, and fee_type filters."""
    client, _ = bill_api_client
    await _seed_rich_dataset()

    # Add a zero-fee bill to confirm fee_type=any excludes zero-fee orders
    await Bill(
        source_service="zomato",
        vertical="food",
        order_ref="ZOM-ZERO-999",
        merchant_name="Local Cafe",
        order_date=datetime(2026, 11, 22, 12, 0, tzinfo=timezone.utc),
        charges=BillCharges(),
        discounts=BillDiscounts(),
        total_paid=200.0,
        detail_level=DetailLevel.TOTALS_ONLY,
        source_type=SourceType.MANUAL,
        metadata={"order_date_has_time": False},
    ).insert()

    # Insert a raw legacy doc with total_discount=0 while coupon_discount=40.0
    # and high fee % (80/200 = 40%) with date-only metadata
    bills_col = Bill.get_pymongo_collection()
    await bills_col.insert_one(
        {
            "source_service": "blinkit",
            "vertical": "quick_commerce",
            "order_ref": "BLK-LEGACY-888",
            "merchant_name": "Blinkit - Indiranagar",
            "canonical_merchant": None,
            "order_date": datetime(2026, 11, 28, 0, 0, tzinfo=timezone.utc),
            "parsed_at": datetime(2026, 11, 28, 0, 0, tzinfo=timezone.utc),
            "items": [],
            "charges": {
                "delivery_fee": 35.0,
                "platform_fee": 0.0,
                "handling_fee": 15.0,
                "small_cart_fee": 30.0,
                "packaging_fee": 0.0,
                "surge_fee": 0.0,
                "convenience_fee": 0.0,
                "shipping_fee": 0.0,
                "taxes": 0.0,
                "tip": 0.0,
                "other_charges": 0.0,
            },
            "discounts": {
                "coupon_code": "LEGACY40",
                "coupon_discount": 40.0,
                "cashback": 0.0,
                "other_discount": 0.0,
                "total_discount": 0.0,
            },
            "total_paid": 200.0,
            "currency": "INR",
            "detail_level": "totals_only",
            "source_type": "email",
            "metadata": {"order_date_has_time": False},
            "user_tags": [],
            "is_reviewed": False,
            "created_at": datetime(2026, 11, 28, 0, 0, tzinfo=timezone.utc),
            "updated_at": datetime(2026, 11, 28, 0, 0, tzinfo=timezone.utc),
        }
    )

    # Full fee stats with truncated offenders_limit=2
    fees = (await client.get("/api/bills/stats/fees?offenders_limit=2")).json()
    # 7 original fee-bearing + 1 legacy = 8 (zero-fee excluded)
    assert fees["bill_count"] == 9
    assert fees["bills_with_fees_count"] == 8
    # Hidden fees: 386.0 + 80.0 = 466.0
    assert fees["total_hidden_fees"] == 466.0
    # Discounts: 80.0 + 40.0 (legacy component fallback) = 120.0 -> net = -346.0
    assert fees["discount_reality"]["total_discounts"] == 120.0
    assert fees["discount_reality"]["net_impact"] == -346.0
    assert fees["discount_reality"]["fees_exceeded_discounts"] is True
    # Sum of service discounts & net impacts reconcile exactly with discount_reality
    assert round(sum(s["total_discounts"] for s in fees["by_service"]), 2) == 120.0
    assert round(sum(s["net_impact"] for s in fees["by_service"]), 2) == -346.0
    assert round(sum(m["total_discounts"] for m in fees["monthly_trend"]), 2) == 120.0

    # Per-fee-type bill counts populated
    fee_map = {item["fee_type"]: item for item in fees["by_fee_type"]}
    assert fee_map["delivery_fee"]["amount"] == 150.0
    assert fee_map["delivery_fee"]["bill_count"] >= 3
    assert fee_map["small_cart_fee"]["bill_count"] >= 2

    # Offenders total count reflects all 4 bills >= 25% even when limit=2
    assert fees["offenders_total_count"] == 4
    assert len(fees["biggest_offenders"]) == 2
    assert fees["biggest_offenders"][0]["merchant_name"] == "Blinkit - Indiranagar"
    assert fees["biggest_offenders"][0]["fee_pct"] == 40.0
    assert fees["biggest_offenders"][0]["order_date_has_time"] is False
    assert fees["biggest_offenders"][1]["merchant_name"] == "Biryani Blues - Indiranagar"
    assert fees["biggest_offenders"][1]["order_date_has_time"] is True

    # Higher threshold narrows offenders cleanly
    strict = (await client.get("/api/bills/stats/fees?offender_threshold_pct=35")).json()
    assert strict["offenders_total_count"] == 1

    # fee_type filters on GET /api/bills
    with_any_fee = (await client.get("/api/bills?fee_type=any")).json()
    assert with_any_fee["total"] == 8

    with_delivery = (await client.get("/api/bills?fee_type=delivery_fee")).json()
    assert with_delivery["total"] == fee_map["delivery_fee"]["bill_count"]

    with_conv = (await client.get("/api/bills?fee_type=convenience_fee")).json()
    assert with_conv["total"] == fee_map["convenience_fee"]["bill_count"] == 2
    assert {item["source_service"] for item in with_conv["items"]} == {"district", "uber"}

    # Hyphenated alias works; invalid fee_type returns 422
    with_small_cart = (await client.get("/api/bills?fee_type=small-cart-fee")).json()
    assert with_small_cart["total"] == fee_map["small_cart_fee"]["bill_count"]
    assert (await client.get("/api/bills?fee_type=unknown_fee")).status_code == 422
