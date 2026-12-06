"""Comprehensive tests for PDF extraction, Wave 1 + generic PDF parsing, and /api/bills/upload-pdf."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock

from beanie import init_beanie
import httpx
import pytest

from app.config import Settings
from app.database import DatabaseManager
from app.main import create_app
from app.models import DOCUMENT_MODELS, Bill, DetailLevel, Merchant, SourceType
from app.parsers.pdf_parser import (
    InvalidPDFError,
    PDFBillParser,
    PDFEncryptedError,
    PDFNoBillDataError,
    PDFNoTextError,
    extract_pdf_content,
    identify_service_from_pdf,
    parse_pdf_bytes,
    sanitize_pdf_filename,
)
from tests.fake_mongo import InMemoryAsyncDatabase
from tests.pdf_fixtures import PDFPageSpec, PDFTableSpec, build_pdf_bytes, make_text_pdf


@pytest.fixture
def pdf_settings() -> Settings:
    """Return isolated Settings for PDF upload endpoint tests."""
    return Settings(
        _env_file=None,
        environment="development",
        pdf_max_upload_bytes=1024 * 1024,
    )


@pytest.fixture
async def pdf_db() -> InMemoryAsyncDatabase:
    """Initialize Beanie ODM with an isolated in-memory database."""
    db = InMemoryAsyncDatabase()
    await init_beanie(database=db, document_models=DOCUMENT_MODELS)  # type: ignore[arg-type]
    return db


@pytest.fixture
async def pdf_client(
    pdf_settings: Settings,
    pdf_db: InMemoryAsyncDatabase,
) -> tuple[httpx.AsyncClient, DatabaseManager]:
    """Yield an async httpx client bound to FastAPI with initialized Beanie ODM."""
    manager = DatabaseManager()
    manager._database = pdf_db  # type: ignore[assignment]
    manager._beanie_initialized = True
    manager.connect = AsyncMock(return_value=pdf_db)  # type: ignore[method-assign]
    manager.disconnect = AsyncMock(return_value=None)  # type: ignore[method-assign]
    manager.ping = AsyncMock(return_value=True)  # type: ignore[method-assign]

    app = create_app(pdf_settings, manager=manager)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        yield client, manager


def _make_zomato_multipage_gst_pdf() -> bytes:
    """Create a realistic 2-page Zomato tax invoice PDF with bordered GST item & summary tables."""
    page1 = PDFPageSpec(
        text_lines=[
            (40, 755, "Zomato Limited - Tax Invoice"),
            (40, 735, "Ordered from: Biryani Blues - Connaught Place"),
            (40, 715, "Order ID: ZOM-PDF-9012    Ordered on: 01 Dec 2026, 08:42 PM IST"),
            (40, 695, "Invoice No: INV-ZOM-7788"),
        ],
        tables=[
            PDFTableSpec(
                top_y=670,
                col_widths=[28, 175, 45, 32, 55, 58, 45, 45, 55],
                rows=[
                    ["Sr", "Item Description", "HSN", "Qty", "Rate", "Taxable", "CGST", "SGST", "Total"],
                    ["1", "Chicken Dum Biryani", "9963", "2", "299.00", "598.00", "14.95", "14.95", "627.90"],
                    ["", "Extra Raita Pack", "", "", "", "", "", "", ""],
                    ["2", "Garlic Butter Naan", "9963", "1", "75.00", "75.00", "1.88", "1.87", "78.75"],
                ],
            )
        ],
    )
    page2 = PDFPageSpec(
        text_lines=[
            (40, 755, "Zomato Tax Invoice (Continued) - Order ID: ZOM-PDF-9012"),
            (40, 735, "Paid via: Google Pay (UPI)"),
        ],
        tables=[
            PDFTableSpec(
                top_y=705,
                col_widths=[280, 120],
                rows=[
                    ["Item Total", "₹673.00"],
                    ["Delivery Charge", "₹35.00"],
                    ["Platform Fee", "₹10.00"],
                    ["Restaurant Packaging Charges", "₹20.00"],
                    ["CGST (2.5%)", "₹16.83"],
                    ["SGST (2.5%)", "₹16.82"],
                    ["Delivery Partner Tip", "₹20.00"],
                    ["Promo - (ZOMATO50)", "-₹50.00"],
                    ["Grand Total", "₹741.65"],
                ],
            )
        ],
    )
    return build_pdf_bytes([page1, page2])


def _make_uber_borderless_pdf() -> bytes:
    """Create a borderless layout-spaced Uber trip receipt PDF."""
    return make_text_pdf(
        [
            "Uber India Systems Pvt. Ltd.",
            "Thanks for riding with Uber Premier",
            "Trip ID: UBR-PDF-4410",
            "Trip Date: 02 Dec 2026, 09:15 AM IST",
            "You rode with Rajesh Kumar",
            "09:15 AM   Connaught Place, New Delhi",
            "09:47 AM   IGI Airport Terminal 3",
            "Distance: 18.4 km    Duration: 32 min",
            "Base Fare                                          ₹85.00",
            "Distance Charge                                   ₹210.00",
            "Time Charge                                        ₹45.00",
            "Surge (1.2x)                                       ₹40.00",
            "Booking Fee                                        ₹20.00",
            "CGST (2.5%)                                        ₹10.00",
            "SGST (2.5%)                                        ₹10.00",
            "Driver Tip                                         ₹30.00",
            "Promotion                                         -₹50.00",
            "Grand Total                                       ₹400.00",
            "Paid via: HDFC Visa •••• 4321",
        ]
    )


def _make_blinkit_pdf() -> bytes:
    """Create a Blinkit quick-commerce PDF invoice mentioning Zomato group in footer."""
    return build_pdf_bytes(
        [
            PDFPageSpec(
                text_lines=[
                    (40, 755, "Blink Commerce Private Limited (Blinkit)"),
                    (40, 735, "Dark Store: Indiranagar Hub"),
                    (40, 715, "Order ID: BLK-PDF-3321    Order Date: 03 Dec 2026, 11:20 AM IST"),
                    (40, 695, "Delivered to: 100 Feet Road, Indiranagar"),
                    (40, 120, "Blinkit is a Zomato group company. Taxes incl. MRP where noted."),
                ],
                tables=[
                    PDFTableSpec(
                        top_y=665,
                        col_widths=[240, 50, 80, 90],
                        rows=[
                            ["Item", "Qty", "Rate", "Amount"],
                            ["Amul Taaza Milk 500ml", "2", "27.00", "54.00"],
                            ["Harvest Gold Bread", "1", "45.00", "45.00"],
                            ["Handling Charge", "", "", "9.00"],
                            ["Delivery Charge", "", "", "FREE"],
                            ["Small Cart Fee", "", "", "15.00"],
                            ["Coupon (BLINK10)", "", "", "-10.00"],
                            ["Grand Total", "", "", "₹113.00"],
                        ],
                    )
                ],
            )
        ]
    )


def _make_district_pdf() -> bytes:
    """Create a District by Zomato movie/event ticket PDF invoice."""
    return build_pdf_bytes(
        [
            PDFPageSpec(
                text_lines=[
                    (40, 755, "District by Zomato - Ticket Confirmation"),
                    (40, 735, "Issued by: Zomato Entertainment Private Limited"),
                    (40, 715, "Booking ID: DST-PDF-7780"),
                    (40, 695, "Movie: Interstellar IMAX    Booked on: 04 Dec 2026, 06:10 PM IST"),
                    (40, 675, "Cinema: PVR Select Citywalk, Saket"),
                    (40, 655, "Screen: IMAX Audi 1    Seats: J10, J11"),
                ],
                tables=[
                    PDFTableSpec(
                        top_y=625,
                        col_widths=[260, 60, 110],
                        rows=[
                            ["Particulars", "Qty", "Amount"],
                            ["IMAX Re-release Ticket", "2", "₹900.00"],
                            ["Large Salted Popcorn Combo", "1", "₹380.00"],
                            ["Convenience Fee", "", "₹70.80"],
                            ["GST on Convenience Fee", "", "₹12.74"],
                            ["Grand Total", "", "₹1,363.54"],
                        ],
                    )
                ],
            )
        ]
    )


def _make_generic_pdf() -> bytes:
    """Create a generic non-Wave-1 vendor PDF invoice for fallback testing."""
    return build_pdf_bytes(
        [
            PDFPageSpec(
                text_lines=[
                    (40, 755, "Tax Invoice"),
                    (40, 735, "Sold by: Blue Tokai Coffee Roasters"),
                    (40, 715, "Invoice No: BTCR-2026-881    Invoice Date: 05 Dec 2026"),
                    (40, 695, "Payment Method: Net Banking"),
                ],
                tables=[
                    PDFTableSpec(
                        top_y=665,
                        col_widths=[260, 50, 100],
                        rows=[
                            ["Product", "Qty", "Total"],
                            ["Attikan Estate Roast 250g", "2", "₹1,080.00"],
                            ["Shipping Charge", "", "₹60.00"],
                            ["GST (5%)", "", "₹54.00"],
                            ["Grand Total", "", "₹1,194.00"],
                        ],
                    )
                ],
            )
        ]
    )


async def test_parse_zomato_multipage_gst_pdf_table_and_reconciliation() -> None:
    """Multi-page Zomato GST invoice PDF extracts items, wraps multi-line item name, avoids GST double-count, and validates FULL."""
    pdf_bytes = _make_zomato_multipage_gst_pdf()
    result = await parse_pdf_bytes(pdf_bytes, filename="zomato_invoice.pdf")

    assert result.detected_service == "zomato"
    assert result.detected_vertical == "food"
    assert result.page_count == 2
    assert result.extraction_method == "pdfplumber"
    assert result.bill is not None

    bill = result.bill
    assert bill.source_service == "zomato"
    assert bill.vertical == "food"
    assert bill.source_type == SourceType.PDF
    assert bill.order_ref == "ZOM-PDF-9012"
    assert bill.merchant_name == "Biryani Blues - Connaught Place"
    assert bill.order_date == datetime(2026, 12, 1, 15, 12, tzinfo=timezone.utc)
    assert len(bill.items) == 2
    assert bill.items[0].name == "Chicken Dum Biryani Extra Raita Pack"
    assert bill.items[0].quantity == 2
    assert bill.items[0].unit_price == 299.0
    assert bill.items[0].line_total == 598.0
    assert bill.items[1].line_total == 75.0
    assert bill.charges.delivery_fee == 35.0
    assert bill.charges.platform_fee == 10.0
    assert bill.charges.packaging_fee == 20.0
    assert bill.charges.taxes == 33.65
    assert bill.charges.tip == 20.0
    assert bill.discounts.coupon_code == "ZOMATO50"
    assert bill.discounts.coupon_discount == 50.0
    assert bill.total_paid == 741.65
    assert bill.payment_method == "Google Pay (UPI)"
    assert bill.detail_level == DetailLevel.FULL
    assert bill.source_file_path == "zomato_invoice.pdf"
    assert bill.raw_content_ref == f"pdf:sha256:{result.sha256}"
    assert bill.metadata["pdf_page_count"] == 2
    assert result.warnings == []


async def test_parse_uber_borderless_pdf_extracts_route_and_fares() -> None:
    """Borderless spaced Uber trip PDF extracts vehicle, pickup/drop, distance, duration, fares, and validates FULL."""
    result = await parse_pdf_bytes(_make_uber_borderless_pdf(), filename="uber_trip.pdf")

    assert result.detected_service == "uber"
    assert result.detected_vertical == "rides"
    bill = result.bill
    assert bill is not None
    assert bill.source_type == SourceType.PDF
    assert bill.merchant_name == "Uber Premier"
    assert bill.order_ref == "UBR-PDF-4410"
    assert bill.metadata["trip_id"] == "UBR-PDF-4410"
    assert bill.metadata["pickup"] == "Connaught Place, New Delhi"
    assert bill.metadata["drop"] == "IGI Airport Terminal 3"
    assert bill.metadata["distance_km"] == 18.4
    assert bill.metadata["duration_minutes"] == 32
    assert bill.metadata["driver_name"] == "Rajesh Kumar"
    assert len(bill.items) == 3
    assert bill.charges.surge_fee == 40.0
    assert bill.charges.convenience_fee == 20.0
    assert bill.charges.taxes == 20.0
    assert bill.charges.tip == 30.0
    assert bill.discounts.coupon_discount == 50.0
    assert bill.discounts.total_discount == 50.0
    assert bill.total_paid == 400.0
    assert bill.detail_level == DetailLevel.FULL


async def test_parse_blinkit_and_district_disambiguate_from_zomato() -> None:
    """Blinkit and District PDFs mentioning Zomato group/entertainment route accurately without misclassifying as Zomato."""
    blinkit_res = await parse_pdf_bytes(_make_blinkit_pdf(), filename="invoice_123.pdf")
    assert blinkit_res.detected_service == "blinkit"
    assert blinkit_res.detected_vertical == "quick_commerce"
    blinkit_bill = blinkit_res.bill
    assert blinkit_bill is not None
    assert blinkit_bill.merchant_name == "Blinkit - Indiranagar Hub"
    assert blinkit_bill.order_ref == "BLK-PDF-3321"
    assert len(blinkit_bill.items) == 2
    assert blinkit_bill.charges.handling_fee == 9.0
    assert blinkit_bill.charges.delivery_fee == 0.0
    assert blinkit_bill.charges.small_cart_fee == 15.0
    assert blinkit_bill.discounts.coupon_code == "BLINK10"
    assert blinkit_bill.discounts.coupon_discount == 10.0
    assert blinkit_bill.total_paid == 113.0
    assert blinkit_bill.detail_level == DetailLevel.FULL

    district_res = await parse_pdf_bytes(_make_district_pdf(), filename="ticket_booking.pdf")
    assert district_res.detected_service == "district"
    assert district_res.detected_vertical == "events"
    district_bill = district_res.bill
    assert district_bill is not None
    assert district_bill.merchant_name == "Interstellar IMAX"
    assert district_bill.order_ref == "DST-PDF-7780"
    assert district_bill.metadata["event_type"] == "movies"
    assert district_bill.metadata["venue"] == "PVR Select Citywalk, Saket"
    assert district_bill.metadata["screen"] == "IMAX Audi 1"
    assert district_bill.metadata["seats"] == "J10, J11"
    assert district_bill.metadata["ticket_count"] == 2
    assert district_bill.charges.convenience_fee == 70.8
    assert district_bill.charges.taxes == 12.74
    assert district_bill.total_paid == 1363.54
    assert district_bill.detail_level == DetailLevel.FULL


async def test_parse_generic_pdf_fallback_and_validation_levels() -> None:
    """Unknown vendor PDF routes to generic `other` service, and detects validation mismatch / totals-only."""
    generic_res = await parse_pdf_bytes(_make_generic_pdf(), filename="coffee_receipt.pdf")
    assert generic_res.detected_service == "other"
    assert generic_res.detected_vertical == "other"
    assert generic_res.bill is not None
    assert generic_res.bill.merchant_name == "Blue Tokai Coffee Roasters"
    assert generic_res.bill.order_ref == "BTCR-2026-881"
    assert generic_res.bill.charges.shipping_fee == 60.0
    assert generic_res.bill.charges.taxes == 54.0
    assert generic_res.bill.total_paid == 1194.0
    assert generic_res.bill.detail_level == DetailLevel.FULL

    mismatch_pdf = make_text_pdf(
        [
            "Zomato Order Receipt",
            "Order ID: ZOM-MIS-1",
            "1 x Paneer Roll   ₹180.00",
            "Delivery Fee      ₹20.00",
            "Grand Total       ₹350.00",
        ]
    )
    mismatch_res = await parse_pdf_bytes(mismatch_pdf)
    assert mismatch_res.bill is not None
    assert mismatch_res.bill.detail_level == DetailLevel.PARSED_NEEDS_CHECK
    assert any("within ₹1.00" in w for w in mismatch_res.warnings)

    totals_only_pdf = make_text_pdf(["Some Merchant", "Grand Total: ₹500.00"])
    totals_res = await parse_pdf_bytes(totals_only_pdf)
    assert totals_res.bill is not None
    assert totals_res.bill.detail_level == DetailLevel.TOTALS_ONLY
    assert any("summary total" in w.lower() for w in totals_res.warnings)
    assert any("sha-256" in w.lower() for w in totals_res.warnings)


async def test_pdf_error_handling_for_empty_corrupt_encrypted_blank_and_non_bill() -> None:
    """Invalid, encrypted, zero-text, and non-bill PDFs raise explicit domain exceptions."""
    assert sanitize_pdf_filename("../../evil/path/my bill?.pdf") == "my bill_.pdf"
    assert identify_service_from_pdf("Generic Receipt ₹100") == ("other", "other")

    with pytest.raises(InvalidPDFError):
        extract_pdf_content(b"")

    with pytest.raises(InvalidPDFError):
        extract_pdf_content(b"<html>not a pdf</html>")

    with pytest.raises(InvalidPDFError):
        extract_pdf_content(b"%PDF-1.4\ncorrupted-garbage-body")

    encrypted_pdf = make_text_pdf(["Zomato", "Grand Total ₹250.00"], password="secret")
    with pytest.raises(PDFEncryptedError):
        await parse_pdf_bytes(encrypted_pdf)

    blank_pdf = build_pdf_bytes([PDFPageSpec(text_lines=[])])
    with pytest.raises(PDFNoTextError):
        await parse_pdf_bytes(blank_pdf)

    non_bill_pdf = make_text_pdf(["Zomato Terms & Conditions", "Please read carefully."])
    soft_res = await parse_pdf_bytes(non_bill_pdf, raise_on_empty_bill=False)
    assert soft_res.bill is None
    with pytest.raises(PDFNoBillDataError):
        await parse_pdf_bytes(non_bill_pdf, raise_on_empty_bill=True)

    # Compatibility BaseEmailParser text interface
    compat_bill = await PDFBillParser().parse(
        "Uber Go\nTrip ID: UBR-111\nBase Fare  ₹100.00\nGrand Total  ₹100.00",
        "uber_compat.pdf",
        datetime(2026, 12, 1, tzinfo=timezone.utc),
    )
    assert compat_bill is not None
    assert compat_bill.source_service == "uber"
    assert compat_bill.total_paid == 100.0


async def test_upload_pdf_endpoint_persists_dedupes_upgrades_and_previews(
    pdf_client: tuple[httpx.AsyncClient, DatabaseManager],
) -> None:
    """POST /api/bills/upload-pdf parses, resolves merchants, deduplicates, upgrades EMAIL->PDF, and previews cleanly."""
    client, manager = pdf_client

    await Merchant(
        raw_name="Biryani Blues - Connaught Place",
        canonical_name="Biryani Blues",
        service="zomato",
        vertical="food",
    ).insert()

    # 1. Preview mode (save=False) works without inserting into MongoDB
    zomato_pdf = _make_zomato_multipage_gst_pdf()
    preview_resp = await client.post(
        "/api/bills/upload-pdf",
        params={"save": "false"},
        files={"file": ("zomato_invoice.pdf", zomato_pdf, "application/pdf")},
    )
    assert preview_resp.status_code == 200
    preview_data = preview_resp.json()
    assert preview_data["saved"] is False
    assert preview_data["bill"] is None
    assert preview_data["preview"]["order_ref"] == "ZOM-PDF-9012"
    assert preview_data["preview"]["canonical_merchant"] == "Biryani Blues"
    assert await Bill.find_all().count() == 0

    # 2. Save mode persists parsed bill
    save_resp = await client.post(
        "/api/bills/upload-pdf",
        files={"file": ("zomato_invoice.pdf", zomato_pdf, "application/pdf")},
    )
    assert save_resp.status_code == 200
    save_data = save_resp.json()
    assert save_data["saved"] is True
    assert save_data["deduplicated"] is False
    assert save_data["upgraded"] is False
    assert save_data["detected_service"] == "zomato"
    assert save_data["bill"]["canonical_merchant"] == "Biryani Blues"
    assert save_data["bill"]["detail_level"] == "full"
    assert save_data["bill"]["source_type"] == "pdf"
    assert len(save_data["bill"]["items"]) == 2
    assert await Bill.find_all().count() == 1

    # 3. Re-uploading exact same PDF deduplicates cleanly (no 500 error)
    dup_resp = await client.post(
        "/api/bills/upload-pdf",
        files={"file": ("zomato_copy.pdf", zomato_pdf, "application/pdf")},
    )
    assert dup_resp.status_code == 200
    dup_data = dup_resp.json()
    assert dup_data["saved"] is False
    assert dup_data["deduplicated"] is True
    assert dup_data["bill"]["id"] == save_data["bill"]["id"]
    assert await Bill.find_all().count() == 1

    # 4. Existing TOTALS_ONLY EMAIL bill upgrades to FULL PDF on matching (source_service, order_ref)
    await Bill(
        source_service="uber",
        vertical="rides",
        order_ref="UBR-PDF-4410",
        merchant_name="Uber Trip",
        order_date=datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc),
        total_paid=400.0,
        detail_level=DetailLevel.TOTALS_ONLY,
        source_type=SourceType.EMAIL,
        source_email_id="gmail-uber-99",
    ).insert()

    upgrade_resp = await client.post(
        "/api/bills/upload-pdf",
        files={"file": ("uber_trip.pdf", _make_uber_borderless_pdf(), "application/pdf")},
    )
    assert upgrade_resp.status_code == 200
    upgrade_data = upgrade_resp.json()
    assert upgrade_data["upgraded"] is True
    assert upgrade_data["bill"]["detail_level"] == "full"
    assert upgrade_data["bill"]["source_type"] == "pdf"
    assert upgrade_data["bill"]["source_email_id"] == "gmail-uber-99"
    assert upgrade_data["bill"]["metadata"]["trip_id"] == "UBR-PDF-4410"

    # 5. Identical non-ref generic PDF deduplicates by SHA-256
    no_ref_pdf = make_text_pdf(["Local Cafe", "Grand Total: ₹185.00"])
    first_no_ref = await client.post(
        "/api/bills/upload-pdf",
        files={"file": ("cafe.pdf", no_ref_pdf, "application/pdf")},
    )
    second_no_ref = await client.post(
        "/api/bills/upload-pdf",
        files={"file": ("cafe_dup.pdf", no_ref_pdf, "application/pdf")},
    )
    assert first_no_ref.status_code == 200 and first_no_ref.json()["saved"] is True
    assert second_no_ref.status_code == 200 and second_no_ref.json()["deduplicated"] is True

    # 6. Offline DB allows preview (save=False) while rejecting save=True with 503
    manager.ping = AsyncMock(return_value=False)  # type: ignore[method-assign]
    offline_save = await client.post(
        "/api/bills/upload-pdf",
        files={"file": ("zomato_invoice.pdf", zomato_pdf, "application/pdf")},
    )
    assert offline_save.status_code == 503

    offline_preview = await client.post(
        "/api/bills/upload-pdf",
        params={"save": "false"},
        files={"file": ("zomato_invoice.pdf", zomato_pdf, "application/pdf")},
    )
    assert offline_preview.status_code == 200
    assert offline_preview.json()["saved"] is False

    # 7. Reviewed bill is never overwritten by a later PDF upload, and explicit service override works
    manager.ping = AsyncMock(return_value=True)  # type: ignore[method-assign]
    reviewed_bill = await Bill(
        source_service="zomato",
        vertical="food",
        order_ref="ZOM-REV-77",
        merchant_name="User Edited Restaurant",
        order_date=datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc),
        total_paid=310.0,
        detail_level=DetailLevel.TOTALS_ONLY,
        source_type=SourceType.EMAIL,
        is_reviewed=True,
        user_rating=5,
        user_notes="Verified manually",
    ).insert()

    unbranded_pdf = make_text_pdf(
        [
            "Order ID: ZOM-REV-77",
            "1 x Masala Dosa   ₹280.00",
            "Delivery Charge    ₹30.00",
            "Grand Total       ₹310.00",
        ]
    )
    reviewed_resp = await client.post(
        "/api/bills/upload-pdf",
        params={"service": "zomato"},
        files={"file": ("unbranded.pdf", unbranded_pdf, "application/pdf")},
    )
    assert reviewed_resp.status_code == 200
    rev_data = reviewed_resp.json()
    assert rev_data["detected_service"] == "zomato"
    assert rev_data["deduplicated"] is True
    assert rev_data["upgraded"] is False
    assert rev_data["bill"]["id"] == str(reviewed_bill.id)
    assert rev_data["bill"]["merchant_name"] == "User Edited Restaurant"
    assert rev_data["bill"]["user_rating"] == 5


async def test_pdf_pypdf2_fallback_when_pdfplumber_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When pdfplumber fails to open a stream, extraction falls back to PyPDF2 and emits a review warning."""
    from pdfplumber.utils.exceptions import PdfminerException
    from app.parsers import pdf_parser

    real_pdf = make_text_pdf(["Zomato Order", "Order ID: ZOM-FB-1", "Grand Total: ₹220.00"])

    def _boom(*_args: object, **_kwargs: object) -> object:
        raise PdfminerException("Simulated xref issue")

    monkeypatch.setattr(pdf_parser.pdfplumber, "open", _boom)
    result = await parse_pdf_bytes(real_pdf, filename="fallback.pdf")
    assert result.extraction_method == "pypdf2_fallback"
    assert result.detected_service == "zomato"
    assert result.bill is not None
    assert result.bill.total_paid == 220.0
    assert any("PyPDF2 fallback" in w for w in result.warnings)


async def test_upload_pdf_endpoint_validates_inputs_sizes_and_errors(
    pdf_client: tuple[httpx.AsyncClient, DatabaseManager],
    pdf_settings: Settings,
) -> None:
    """POST /api/bills/upload-pdf rejects non-PDFs, oversized uploads, bad services, encrypted/blank/non-bill PDFs."""
    client, _ = pdf_client
    valid_pdf = _make_generic_pdf()

    bad_ext = await client.post(
        "/api/bills/upload-pdf",
        files={"file": ("receipt.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 400

    bad_magic = await client.post(
        "/api/bills/upload-pdf",
        files={"file": ("fake.pdf", b"not actually a pdf", "application/pdf")},
    )
    assert bad_magic.status_code == 400

    bad_service = await client.post(
        "/api/bills/upload-pdf",
        params={"service": "unknown_app"},
        files={"file": ("ok.pdf", valid_pdf, "application/pdf")},
    )
    assert bad_service.status_code == 400

    wave2_service = await client.post(
        "/api/bills/upload-pdf",
        params={"service": "swiggy"},
        files={"file": ("ok.pdf", valid_pdf, "application/pdf")},
    )
    assert wave2_service.status_code == 400

    oversized = b"%PDF-1.4\n" + (b"0" * (pdf_settings.pdf_max_upload_bytes + 100))
    too_large = await client.post(
        "/api/bills/upload-pdf",
        files={"file": ("huge.pdf", oversized, "application/pdf")},
    )
    assert too_large.status_code == 413

    encrypted = make_text_pdf(["Zomato", "Total ₹200"], password="pw")
    enc_resp = await client.post(
        "/api/bills/upload-pdf",
        files={"file": ("locked.pdf", encrypted, "application/pdf")},
    )
    assert enc_resp.status_code == 422

    blank_pdf = build_pdf_bytes([PDFPageSpec(text_lines=[])])
    blank_resp = await client.post(
        "/api/bills/upload-pdf",
        files={"file": ("scan.pdf", blank_pdf, "application/pdf")},
    )
    assert blank_resp.status_code == 422

    non_bill = make_text_pdf(["Welcome to BillAnatomy", "No charges here"])
    non_bill_resp = await client.post(
        "/api/bills/upload-pdf",
        files={"file": ("terms.pdf", non_bill, "application/pdf")},
    )
    assert non_bill_resp.status_code == 422


async def test_parse_split_two_page_blinkit_gst_pdf_with_total_rows() -> None:
    """Two-page Blinkit GST PDF (goods + service fee tax invoices) excludes Total rows and reconciles FULL."""
    page1 = PDFPageSpec(
        text_lines=[
            (40, 755, "Tax Invoice - Goods"),
            (40, 735, "Sold by: Blink Commerce Private Limited"),
            (40, 715, "Dark Store: Koramangala Hub"),
            (40, 695, "Order ID: BLK-SPLIT-801    Invoice Date: 05 Dec 2026, 04:15 PM IST"),
        ],
        tables=[
            PDFTableSpec(
                top_y=660,
                col_widths=[30, 200, 45, 70, 80],
                rows=[
                    ["Sr", "Item Description", "Qty", "Rate", "Amount"],
                    ["1", "Amul Gold Milk 1L", "2", "68.00", "136.00"],
                    ["2", "Farm Eggs Pack of 6", "1", "104.00", "104.00"],
                    ["", "Total", "3", "", "₹240.00"],
                ],
            )
        ],
    )
    page2 = PDFPageSpec(
        text_lines=[
            (40, 755, "Tax Invoice - Services (Blink Commerce)"),
            (40, 735, "Order ID: BLK-SPLIT-801"),
        ],
        tables=[
            PDFTableSpec(
                top_y=680,
                col_widths=[260, 120],
                rows=[
                    ["Particulars", "Total"],
                    ["Handling Charge", "₹9.00"],
                    ["Delivery Charge", "₹20.00"],
                    ["Total Invoice Value", "₹29.00"],
                ],
            )
        ],
    )
    pdf_bytes = build_pdf_bytes([page1, page2])
    result = await parse_pdf_bytes(pdf_bytes, filename="blinkit_split.pdf")

    assert result.detected_service == "blinkit"
    assert result.detected_vertical == "quick_commerce"
    bill = result.bill
    assert bill is not None
    assert bill.order_ref == "BLK-SPLIT-801"
    assert bill.merchant_name == "Blinkit - Koramangala Hub"
    assert len(bill.items) == 2
    assert [i.name for i in bill.items] == ["Amul Gold Milk 1L", "Farm Eggs Pack of 6"]
    assert bill.items_subtotal == 240.0
    assert bill.charges.handling_fee == 9.0
    assert bill.charges.delivery_fee == 20.0
    assert bill.total_paid == 269.0
    assert bill.detail_level == DetailLevel.FULL


async def test_parse_zomato_summary_wrapped_packaging_gold_waiver_and_invoice_summary_row(
    pdf_db: InMemoryAsyncDatabase,
) -> None:
    """Real Zomato Order_ID receipts handle wrapped packaging charges, Gold waivers, and delivery subtotals."""
    _ = pdf_db
    summary_pdf = build_pdf_bytes(
        [
            PDFPageSpec(
                text_lines=[
                    (40, 760, "Zomato Food Order: Summary and Receipt"),
                    (40, 740, "Order ID: 8914588037"),
                    (40, 725, "Order Time: 03 December 2026, 08:04 PM"),
                    (40, 710, "Restaurant Name: Anand Sweets And Savouries"),
                    (40, 685, "Item"),
                    (250, 685, "Quantity"),
                    (330, 685, "Unit Price"),
                    (420, 685, "Total Price"),
                    (40, 668, "Dal Makhani"),
                    (260, 668, "1"),
                    (335, 668, "₹330"),
                    (425, 668, "₹330"),
                    (40, 650, "Moong Burfi"),
                    (260, 650, "1"),
                    (335, 650, "₹220"),
                    (425, 650, "₹220"),
                    (320, 625, "Taxes"),
                    (425, 625, "₹30.00"),
                    (240, 608, "Restaurant Packaging Charges"),
                    (425, 594, "₹15"),
                    (210, 580, "This is decided and charged by the restaurant"),
                    (250, 564, "Delivery charge subtotal"),
                    (425, 564, "₹54"),
                    (250, 548, "Donate ₹4 to Feeding India"),
                    (425, 548, "₹4"),
                    (300, 532, "Platform fee"),
                    (425, 532, "₹14.99"),
                    (245, 516, "Free Delivery with Gold"),
                    (422, 516, "(₹54)"),
                    (280, 500, "Coupon - (GET75)"),
                    (422, 500, "(₹75)"),
                    (330, 480, "Total"),
                    (420, 480, "₹538.99"),
                    (40, 460, "Paid via UPI"),
                ]
            )
        ]
    )
    parsed_summary = await parse_pdf_bytes(summary_pdf, filename="Order_ID_8914588037.pdf")
    bill = parsed_summary.bill
    assert bill is not None
    assert parsed_summary.detected_service == "zomato"
    assert bill.merchant_name == "Anand Sweets And Savouries"
    assert [i.name for i in bill.items] == ["Dal Makhani", "Moong Burfi"]
    assert bill.charges.packaging_fee == 15.0
    assert bill.charges.delivery_fee == 0.0
    assert bill.charges.platform_fee == 14.99
    assert bill.charges.taxes == 30.0
    assert bill.charges.other_charges == 4.0
    assert bill.discounts.coupon_code == "GET75"
    assert bill.discounts.coupon_discount == 75.0
    assert bill.total_paid == 538.99
    assert bill.detail_level == DetailLevel.FULL
    assert bill.metadata.get("item_total_reported") is None

    # Order_Invoice tables containing "Item(s) Total" summary rows must never emit bogus items
    invoice_pdf = build_pdf_bytes(
        [
            PDFPageSpec(
                text_lines=[
                    (40, 755, "Tax Invoice"),
                    (40, 735, "For ETERNAL LIMITED (FORMERLY KNOWN AS ZOMATO LIMITED)"),
                    (40, 715, "Restaurant Name: Anand Sweets And Savouries"),
                    (40, 695, "Order ID: 8914588037"),
                    (40, 560, "Amount of INR 346.50 settled digitally against Order ID 8914588037."),
                ],
                tables=[
                    PDFTableSpec(
                        top_y=660,
                        col_widths=[180, 90, 90],
                        rows=[
                            ["Particulars", "Net value", "Total"],
                            ["1 x Dal Makhani", "330.00", "346.50"],
                            ["Item(s) Total", "330.00", "346.50"],
                            ["Total Value", "330.00", "346.50"],
                        ],
                    )
                ],
            )
        ]
    )
    parsed_invoice = await parse_pdf_bytes(invoice_pdf, filename="Order_Invoice8914588037.pdf")
    assert parsed_invoice.bill is not None
    assert [i.name for i in parsed_invoice.bill.items] == ["Dal Makhani"]
    assert parsed_invoice.bill.detail_level == DetailLevel.FULL


async def test_parse_blinkit_merged_hsn_items_delivery_split_and_date_only_precision() -> None:
    """Blinkit merged PDFs with inline (HSN-...) tags, interleaved Delivery rows, and Annexure tables parse FULL."""
    blinkit_merged_pdf = build_pdf_bytes(
        [
            PDFPageSpec(
                text_lines=[
                    (40, 760, "Blink Commerce Private Limited"),
                    (40, 742, "TAX INVOICE"),
                    (40, 724, "Invoice Date: 2026-12-05"),
                    (40, 708, "Order Id: 4208871439"),
                ],
                tables=[
                    PDFTableSpec(
                        top_y=675,
                        col_widths=[275, 45, 50, 75],
                        rows=[
                            ["Description", "Qty", "MRP", "Total"],
                            ["Farm Fresh Organic Banana (HSN-08039010)", "1", "80.00", "69.00"],
                            ["Delivery and other charges", "1", "1.53", "1.53"],
                            ["Amul Gold Full Cream Milk (HSN-04012000)", "2", "80.00", "156.00"],
                            ["Delivery and other charges", "1", "3.44", "3.44"],
                            ["Epigamia Greek Yogurt (HSN-04039090)", "1", "140.00", "129.00"],
                            ["Delivery and other charges", "1", "2.85", "2.85"],
                            ["Fresh Blueberries Imported (HSN-08104000)", "1", "320.00", "280.00"],
                            ["Delivery and other charges", "1", "6.18", "6.18"],
                            ["Total", "", "", "648.00"],
                        ],
                    ),
                    PDFTableSpec(
                        top_y=410,
                        col_widths=[140, 80, 100],
                        rows=[
                            ["Annexure: Tax Breakup", "Tax Rate", "Amount"],
                            ["Nature of charge: Goods Supply", "5% GST", "30.19"],
                            ["Delivery and other charges", "18% GST", "2.14"],
                        ],
                    ),
                ],
            )
        ]
    )

    parsed = await parse_pdf_bytes(
        blinkit_merged_pdf,
        filename="RetailForwardOrder_4208871439_merged.pdf",
        received_at=datetime(2026, 12, 5, 19, 33, tzinfo=timezone.utc),
    )
    bill = parsed.bill
    assert bill is not None
    assert parsed.detected_service == "blinkit"
    assert bill.order_ref == "4208871439"
    assert bill.detail_level == DetailLevel.FULL
    assert [i.name for i in bill.items] == [
        "Farm Fresh Organic Banana",
        "Amul Gold Full Cream Milk",
        "Epigamia Greek Yogurt",
        "Fresh Blueberries Imported",
    ]
    assert [i.quantity for i in bill.items] == [1, 2, 1, 1]
    assert bill.items_subtotal == 634.0
    assert bill.charges.delivery_fee == 14.0
    assert bill.total_paid == 648.0
    assert bill.order_date == datetime(2026, 12, 4, 18, 30, tzinfo=timezone.utc)
    assert bill.metadata.get("order_date_has_time") is False


async def test_parse_district_bill_summary_and_ticketnew_charges_invoice_pdfs() -> None:
    """District bill-summary and Orbgen/Ticketnew Charges Invoice PDFs identify cleanly as district FULL."""
    bill_summary_pdf = build_pdf_bytes(
        [
            PDFPageSpec(
                text_lines=[
                    (40, 760, "Order Summary and Receipt"),
                    (40, 742, "ORDER ID"),
                    (40, 728, "10000088485596"),
                    (40, 710, "MOVIE & SHOWTIME"),
                    (40, 694, "Ramayana (U · Hindi · IMAX 3D)"),
                    (40, 676, "Movie Theatre: PVR Nexus, Bengaluru"),
                    (40, 650, "Particulars          Quantity    Total (INR)"),
                    (40, 634, "Movie Ticket         1           ₹1500.00"),
                    (40, 618, "Booking Fee          1           ₹88.50"),
                    (40, 602, "Total                            ₹1588.50"),
                    (40, 586, "Includes Tax                     ₹13.50"),
                    (40, 560, "Write to us at feedback@district.in"),
                ]
            )
        ]
    )
    parsed_sum = await parse_pdf_bytes(
        bill_summary_pdf,
        filename="bill-summary-10000088485596.pdf",
        received_at=datetime(2026, 11, 9, 20, 32, 30, tzinfo=timezone.utc),
    )
    assert parsed_sum.detected_service == "district"
    sum_bill = parsed_sum.bill
    assert sum_bill is not None
    assert sum_bill.detail_level == DetailLevel.FULL
    assert sum_bill.merchant_name == "Ramayana"
    assert sum_bill.total_paid == 1588.5
    assert sum_bill.charges.convenience_fee == 88.5
    assert sum_bill.charges.taxes == 0.0
    assert sum_bill.metadata["district_order_id"] == "10000088485596"

    charges_invoice_pdf = build_pdf_bytes(
        [
            PDFPageSpec(
                text_lines=[
                    (40, 760, "Tax Invoice"),
                    (40, 742, "ORBGEN TECHNOLOGIES PRIVATE LIMITED"),
                    (40, 724, "Order ID: 10000088485596"),
                    (40, 708, "Booking ID: TUAUDVV"),
                    (40, 692, "Cinema Name & Address: PVR Nexus, Bengaluru"),
                    (40, 640, "Booking Charge       998599   1   ₹75.00"),
                    (40, 624, "SubTotal                          ₹75.00"),
                    (40, 608, "Integrated Goods and Service Tax @18%   ₹13.50"),
                    (40, 592, "Grand Total                       ₹88.50"),
                ]
            )
        ]
    )
    parsed_chg = await parse_pdf_bytes(
        charges_invoice_pdf,
        filename="Charges Invoice - Order 10000088485596 - Ticketnew.pdf",
        received_at=datetime(2026, 11, 9, 20, 32, 28, tzinfo=timezone.utc),
    )
    assert parsed_chg.detected_service == "district"
    chg_bill = parsed_chg.bill
    assert chg_bill is not None
    assert chg_bill.detail_level == DetailLevel.FULL
    assert chg_bill.charges.convenience_fee == 75.0
    assert chg_bill.charges.taxes == 13.5
    assert chg_bill.total_paid == 88.5
    assert chg_bill.metadata["is_partial_charges_invoice"] is True
    assert chg_bill.metadata["booking_id"] == "TUAUDVV"
