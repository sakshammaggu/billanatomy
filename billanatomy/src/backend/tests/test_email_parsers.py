"""Comprehensive HTML fixture and edge-case tests for Wave 1 email parsers."""

from __future__ import annotations

from datetime import datetime, timezone

from app.models.enums import DetailLevel, SourceType
from app.parsers.base import extract_datetime_with_precision
from app.parsers.blinkit import BlinkitEmailParser
from app.parsers.district import DistrictEmailParser
from app.parsers.uber import UberEmailParser
from app.parsers.zomato import ZomatoEmailParser

RECEIVED_AT = datetime(2026, 12, 1, 15, 30, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Zomato (Food)
# ---------------------------------------------------------------------------


async def test_zomato_full_nested_html_receipt_and_validation() -> None:
    """Zomato parser extracts restaurant, items, charges, coupon, tip, IST time, and validates."""
    parser = ZomatoEmailParser()
    assert await parser.can_parse("Zomato <no-reply@zomato.com>", "Your Zomato order from Biryani Blues") is True
    assert await parser.can_parse("Zomato <no-reply@zomato.com>", "Your Zomato verification OTP") is False
    assert await parser.can_parse("Zomato <offers@zomato.com>", "Flat 60% OFF cravings tonight!") is False
    assert await parser.can_parse("Zomato <no-reply@zomato.com>", "Order #9988 cancelled") is False

    html = """
    <html>
      <head><style>.hidden { display: none; }</style></head>
      <body>
        <div style="display:none">Preheader text ₹9999</div>
        <table>
          <tr><td>
            <table>
              <tr><td colspan="3"><h2>Biryani Blues - Connaught Place</h2></td></tr>
              <tr><td>Order ID</td><td colspan="2">5839201482</td></tr>
              <tr><td>Ordered on</td><td colspan="2">01 Dec 2026, 08:42 PM IST</td></tr>
              <tr><th>Item</th><th>Qty</th><th>Price</th></tr>
              <tr><td>Chicken Dum Biryani</td><td>2</td><td>₹598.00</td></tr>
              <tr><td>Garlic Butter Naan</td><td>1</td><td>₹75.00</td></tr>
              <tr><td>Item Total</td><td colspan="2">₹673.00</td></tr>
              <tr><td>Delivery Charge</td><td colspan="2">₹35.00</td></tr>
              <tr><td>Platform Fee</td><td colspan="2">₹10.00</td></tr>
              <tr><td>Restaurant Packaging Charges</td><td colspan="2">₹20.00</td></tr>
              <tr><td>CGST (2.5%)</td><td colspan="2">₹16.83</td></tr>
              <tr><td>SGST (2.5%)</td><td colspan="2">₹16.82</td></tr>
              <tr><td>Delivery Partner Tip</td><td colspan="2">₹20.00</td></tr>
              <tr><td>Promo - (ZOMATO50)</td><td colspan="2">-₹50.00</td></tr>
              <tr><td>You saved ₹50 on this order</td><td colspan="2">₹50.00</td></tr>
              <tr><td>Grand Total</td><td colspan="2">₹741.65</td></tr>
              <tr><td>Paid via</td><td colspan="2">Google Pay (UPI)</td></tr>
            </table>
          </td></tr>
        </table>
      </body>
    </html>
    """
    bill = await parser.parse(html, "Your Zomato order from Biryani Blues", RECEIVED_AT)
    assert bill is not None
    assert bill.source_service == "zomato"
    assert bill.vertical == "food"
    assert bill.source_type == SourceType.EMAIL
    assert bill.order_ref == "5839201482"
    assert bill.merchant_name == "Biryani Blues - Connaught Place"
    # 08:42 PM IST == 15:12 UTC
    assert bill.order_date == datetime(2026, 12, 1, 15, 12, tzinfo=timezone.utc)
    assert len(bill.items) == 2
    assert bill.items[0].name == "Chicken Dum Biryani"
    assert bill.items[0].quantity == 2
    assert bill.items[0].unit_price == 299.0
    assert bill.items[0].line_total == 598.0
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
    assert parser.validate_bill(bill) is True


async def test_zomato_free_delivery_validation_mismatch_and_non_bill() -> None:
    """Zomato handles FREE delivery, flags math mismatches as PARSED_NEEDS_CHECK, and drops non-bills."""
    parser = ZomatoEmailParser()

    free_delivery_html = """
    <html><body>
      <p>Ordered from: Haldiram's</p>
      <table>
        <tr><td>2 x Chole Bhature</td><td>₹320.00</td></tr>
        <tr><td>Delivery Charge</td><td><del>₹40.00</del> FREE</td></tr>
        <tr><td>Taxes &amp; Charges</td><td>₹16.00</td></tr>
        <tr><td>Grand Total</td><td>₹336.00</td></tr>
      </table>
    </body></html>
    """
    free_bill = await parser.parse(free_delivery_html, "Order summary", RECEIVED_AT)
    assert free_bill is not None
    assert free_bill.merchant_name == "Haldiram's"
    assert free_bill.charges.delivery_fee == 0.0
    assert free_bill.charges.taxes == 16.0
    assert free_bill.detail_level == DetailLevel.FULL

    mismatch_html = """
    <html><body>
      <table>
        <tr><td>1 x Paneer Roll</td><td>₹180.00</td></tr>
        <tr><td>Delivery Fee</td><td>₹20.00</td></tr>
        <tr><td>Grand Total</td><td>₹390.00</td></tr>
      </table>
    </body></html>
    """
    mismatch_bill = await parser.parse(mismatch_html, "Your Zomato order from Kathi Roll", RECEIVED_AT)
    assert mismatch_bill is not None
    assert mismatch_bill.detail_level == DetailLevel.PARSED_NEEDS_CHECK
    assert parser.validate_bill(mismatch_bill) is False

    minimal_html = "<html><body><p>Biryani Blues ₹420</p></body></html>"
    minimal_bill = await parser.parse(minimal_html, "Your Zomato order from Biryani Blues", RECEIVED_AT)
    assert minimal_bill is not None
    assert minimal_bill.detail_level == DetailLevel.TOTALS_ONLY
    assert minimal_bill.total_paid == 420.0

    assert await parser.parse("<html><body><p>Rate your meal!</p></body></html>", "How was your order?", RECEIVED_AT) is None


# ---------------------------------------------------------------------------
# Uber (Rides)
# ---------------------------------------------------------------------------


async def test_uber_granular_fare_timeline_and_metadata() -> None:
    """Uber parser captures pickup/drop timeline, km, duration, driver, surge, taxes, and promo."""
    parser = UberEmailParser()
    assert await parser.can_parse("Uber Receipts <noreply@uber.com>", "Your Wednesday morning trip with Uber") is True
    assert await parser.can_parse("Uber Receipts <receipts@uber.com>", "Trip summary receipt") is True
    assert await parser.can_parse("Uber <noreply@uber.com>", "Verify your Uber account OTP") is False
    assert await parser.can_parse("Uber <noreply@uber.com>", "Trip cancelled") is False

    html = """
    <html><body>
      <h2>Thanks for riding, Saksham</h2>
      <p>You rode with Rajesh</p>
      <p>Trip ID: UBR-884120</p>
      <p>Trip Date: Dec 1, 2026, 09:14 AM IST</p>
      <p>Uber Go · 8.4 km | 24 min</p>
      <div>09:14 AM Indiranagar 100 Feet Road, Bengaluru</div>
      <div>09:38 AM MG Road Metro Station, Bengaluru</div>
      <table>
        <tr><td>Base Fare</td><td>₹45.00</td></tr>
        <tr><td>Distance</td><td>₹135.00</td></tr>
        <tr><td>Time</td><td>₹40.00</td></tr>
        <tr><td>Subtotal</td><td>₹220.00</td></tr>
        <tr><td>Surge (1.3x)</td><td>₹35.00</td></tr>
        <tr><td>Booking Fee</td><td>₹15.00</td></tr>
        <tr><td>Taxes</td><td>₹13.50</td></tr>
        <tr><td>Tip</td><td>₹20.00</td></tr>
        <tr><td>Promotion</td><td>-₹30.00</td></tr>
        <tr><td>Total</td><td>₹273.50</td></tr>
        <tr><td>Paid via</td><td>UPI (saksham@okaxis)</td></tr>
      </table>
    </body></html>
    """
    bill = await parser.parse(html, "Your Wednesday morning trip with Uber", RECEIVED_AT)
    assert bill is not None
    assert bill.source_service == "uber"
    assert bill.vertical == "rides"
    assert bill.order_ref == "UBR-884120"
    assert bill.merchant_name == "Uber Go"
    assert bill.order_date == datetime(2026, 12, 1, 3, 44, tzinfo=timezone.utc)
    assert len(bill.items) == 3  # Base, Distance, Time (Subtotal excluded from double counting)
    assert bill.items_subtotal == 220.0
    assert bill.charges.surge_fee == 35.0
    assert bill.charges.convenience_fee == 15.0
    assert bill.charges.taxes == 13.5
    assert bill.charges.tip == 20.0
    assert bill.discounts.coupon_discount == 30.0
    assert bill.total_paid == 273.5
    assert bill.payment_method == "UPI (saksham@okaxis)"
    assert bill.detail_level == DetailLevel.FULL
    assert bill.metadata["trip_id"] == "UBR-884120"
    assert bill.metadata["vehicle_type"] == "Uber Go"
    assert bill.metadata["pickup"] == "Indiranagar 100 Feet Road, Bengaluru"
    assert bill.metadata["drop"] == "MG Road Metro Station, Bengaluru"
    assert bill.metadata["distance_km"] == 8.4
    assert bill.metadata["duration_minutes"] == 24
    assert bill.metadata["driver_name"] == "Rajesh"


async def test_uber_summary_labeled_route_and_mismatch() -> None:
    """Uber parser handles labeled Pickup/Drop summary format and catches math mismatches."""
    parser = UberEmailParser()
    html = """
    <html><body>
      <table>
        <tr><td>Ride ID</td><td>UBR-112</td></tr>
        <tr><td>Pickup</td><td>HSR Layout Sector 2</td></tr>
        <tr><td>Drop</td><td>Koramangala 4th Block</td></tr>
        <tr><td>Trip Fare</td><td>₹120.00</td></tr>
        <tr><td>Taxes</td><td>₹6.00</td></tr>
        <tr><td>Total</td><td>₹126.00</td></tr>
      </table>
      <p>Uber Auto · 4.2 km · 15 mins</p>
    </body></html>
    """
    bill = await parser.parse(html, "Your trip with Uber", RECEIVED_AT)
    assert bill is not None
    assert bill.merchant_name == "Uber Auto"
    assert bill.detail_level == DetailLevel.FULL
    assert bill.metadata["pickup"] == "HSR Layout Sector 2"
    assert bill.metadata["drop"] == "Koramangala 4th Block"
    assert bill.metadata["distance_km"] == 4.2
    assert bill.metadata["duration_minutes"] == 15

    mismatch = await parser.parse(
        "<html><body><table><tr><td>Trip Fare</td><td>₹120.00</td></tr><tr><td>Total</td><td>₹210.00</td></tr></table></body></html>",
        "Your trip with Uber",
        RECEIVED_AT,
    )
    assert mismatch is not None
    assert mismatch.detail_level == DetailLevel.PARSED_NEEDS_CHECK


# ---------------------------------------------------------------------------
# Blinkit (Quick Commerce)
# ---------------------------------------------------------------------------


async def test_blinkit_strikethrough_mrp_unit_reconcile_and_fees() -> None:
    """Blinkit parser ignores struck MRP, reconciles qty x unit price, and extracts cart fees."""
    parser = BlinkitEmailParser()
    assert await parser.can_parse("Blinkit <no-reply@blinkit.com>", "Your Blinkit order invoice") is True
    assert await parser.can_parse("Blinkit <no-reply@blinkit.com>", "Your Blinkit OTP is 9812") is False

    html = """
    <html><body>
      <table>
        <tr><td>Order ID</td><td>BLK-994182</td></tr>
        <tr><td>Dark Store</td><td>Indiranagar Store</td></tr>
        <tr><td>Order Date</td><td>01-12-2026 18:10 IST</td></tr>
      </table>
      <table>
        <tr><th>Product</th><th>Qty</th><th>Unit Price</th></tr>
        <tr><td>Amul Gold Milk (500 ml)</td><td>2</td><td><del>₹36.00</del> ₹34.00</td></tr>
        <tr><td>Harvest Gold Bread</td><td>1</td><td>₹45.00</td></tr>
        <tr><td>Item Total</td><td colspan="2">₹113.00</td></tr>
        <tr><td>Handling Charge</td><td colspan="2">₹4.00</td></tr>
        <tr><td>Small Cart Fee</td><td colspan="2">₹20.00</td></tr>
        <tr><td>Delivery Charge</td><td colspan="2">₹25.00</td></tr>
        <tr><td>Coupon (BLINK15)</td><td colspan="2">-₹15.00</td></tr>
        <tr><td>Grand Total</td><td colspan="2">₹147.00</td></tr>
        <tr><td>Total Savings</td><td colspan="2">₹19.00</td></tr>
      </table>
    </body></html>
    """
    bill = await parser.parse(html, "Your Blinkit order invoice", RECEIVED_AT)
    assert bill is not None
    assert bill.source_service == "blinkit"
    assert bill.vertical == "quick_commerce"
    assert bill.order_ref == "BLK-994182"
    assert bill.merchant_name == "Blinkit - Indiranagar Store"
    assert len(bill.items) == 2
    # Reconciled from Unit Price (₹34 * 2 = ₹68) against Item Total ₹113!
    assert bill.items[0].quantity == 2
    assert bill.items[0].unit_price == 34.0
    assert bill.items[0].line_total == 68.0
    assert bill.charges.handling_fee == 4.0
    assert bill.charges.small_cart_fee == 20.0
    assert bill.charges.delivery_fee == 25.0
    assert bill.discounts.coupon_code == "BLINK15"
    assert bill.discounts.coupon_discount == 15.0
    assert bill.total_paid == 147.0
    assert bill.detail_level == DetailLevel.FULL
    assert bill.metadata["mrp_savings"] == 19.0


async def test_blinkit_inclusive_gst_breakup_not_double_counted() -> None:
    """Inclusive GST breakup rows are stored in metadata without inflating total charges."""
    parser = BlinkitEmailParser()
    html = """
    <html><body>
      <table>
        <tr><td>1 x Hass Avocado</td><td>₹120.00</td></tr>
        <tr><td>Handling Charge</td><td>₹4.00</td></tr>
        <tr><td>Delivery Charge</td><td>FREE</td></tr>
        <tr><td>CGST (Inclusive)</td><td>₹3.00</td></tr>
        <tr><td>SGST (Inclusive)</td><td>₹3.00</td></tr>
        <tr><td>Bill Total</td><td>₹124.00</td></tr>
      </table>
    </body></html>
    """
    bill = await parser.parse(html, "Your Blinkit order summary", RECEIVED_AT)
    assert bill is not None
    assert bill.charges.taxes == 0.0
    assert bill.charges.handling_fee == 4.0
    assert bill.charges.delivery_fee == 0.0
    assert bill.metadata["inclusive_tax_breakup"] == 6.0
    assert bill.detail_level == DetailLevel.FULL


# ---------------------------------------------------------------------------
# District (Events)
# ---------------------------------------------------------------------------


async def test_district_concert_and_movie_bookings_with_metadata() -> None:
    """District parser extracts event_type, venue, seats, convenience fee, GST, and booking ID."""
    parser = DistrictEmailParser()
    assert await parser.can_parse("District <noreply@district.in>", "Your District booking confirmation") is True
    assert await parser.can_parse("District <noreply@district.in>", "Your District login OTP") is False

    concert_html = """
    <html><body>
      <h2>Coldplay: Music of the Spheres</h2>
      <table>
        <tr><td>Booking ID</td><td>DST-774920</td></tr>
        <tr><td>Venue</td><td>DY Patil Stadium, Navi Mumbai</td></tr>
        <tr><td>Seats</td><td>Gold Standing</td></tr>
        <tr><td>Show Date</td><td>18 Jan 2027, 07:00 PM</td></tr>
        <tr><td>Booked on</td><td>01 Dec 2026, 02:00 PM IST</td></tr>
      </table>
      <table>
        <tr><th>Ticket</th><th>Qty</th><th>Amount</th></tr>
        <tr><td>Gold Standing Pass</td><td>2</td><td>₹9,000.00</td></tr>
        <tr><td>Ticket Total</td><td colspan="2">₹9,000.00</td></tr>
        <tr><td>Convenience Fee</td><td colspan="2">₹500.00</td></tr>
        <tr><td>GST on Convenience Fee</td><td colspan="2">₹90.00</td></tr>
        <tr><td>Grand Total</td><td colspan="2">₹9,590.00</td></tr>
      </table>
    </body></html>
    """
    concert_bill = await parser.parse(concert_html, "Your tickets for Coldplay", RECEIVED_AT)
    assert concert_bill is not None
    assert concert_bill.source_service == "district"
    assert concert_bill.vertical == "events"
    assert concert_bill.order_ref == "DST-774920"
    assert concert_bill.merchant_name == "Coldplay: Music of the Spheres"
    assert concert_bill.detail_level == DetailLevel.FULL
    assert len(concert_bill.items) == 1
    assert concert_bill.items[0].quantity == 2
    assert concert_bill.items[0].unit_price == 4500.0
    assert concert_bill.charges.convenience_fee == 500.0
    assert concert_bill.charges.taxes == 90.0
    assert concert_bill.total_paid == 9590.0
    assert concert_bill.metadata["booking_id"] == "DST-774920"
    assert concert_bill.metadata["event_type"] == "concerts"
    assert concert_bill.metadata["venue"] == "DY Patil Stadium, Navi Mumbai"
    assert concert_bill.metadata["seats"] == "Gold Standing"
    assert concert_bill.metadata["ticket_count"] == 2

    movie_html = """
    <html><body>
      <table>
        <tr><td>Booking ID</td><td>DST-MOV-310</td></tr>
        <tr><td>Movie</td><td>Dune: Part Two</td></tr>
        <tr><td>Cinema</td><td>PVR IMAX, Saket</td></tr>
        <tr><td>Screen</td><td>Audi 3 - IMAX</td></tr>
        <tr><td>Seats</td><td>J12, J13</td></tr>
        <tr><td>IMAX 2D Ticket (2 Tickets)</td><td>₹900.00</td></tr>
        <tr><td>Large Popcorn Combo</td><td>₹420.00</td></tr>
        <tr><td>Convenience Fee (incl. GST)</td><td>₹70.80</td></tr>
        <tr><td>Bank Offer Discount</td><td>-₹100.00</td></tr>
        <tr><td>Total Amount Paid</td><td>₹1,290.80</td></tr>
      </table>
    </body></html>
    """
    movie_bill = await parser.parse(movie_html, "District ticket confirmation", RECEIVED_AT)
    assert movie_bill is not None
    assert movie_bill.detail_level == DetailLevel.FULL
    assert movie_bill.metadata["event_type"] == "movies"
    assert movie_bill.metadata["screen"] == "Audi 3 - IMAX"
    assert movie_bill.metadata["ticket_count"] == 2
    assert movie_bill.items[0].quantity == 2
    assert movie_bill.items[0].category == "movies"
    assert movie_bill.items[1].category == "food_and_beverage"
    assert movie_bill.charges.convenience_fee == 70.8
    assert movie_bill.discounts.other_discount == 100.0
    assert movie_bill.total_paid == 1290.8


async def test_plain_text_fallback_and_empty_payloads() -> None:
    """Parsers handle plain-text receipts cleanly and reject empty or amountless emails."""
    zomato = ZomatoEmailParser()
    plain_zomato = (
        "Ordered from: Truffles\n"
        "Order ID: ZOM-PT-101\n"
        "2 x All American Cheese Burger    ₹540.00\n"
        "Delivery Fee    ₹30.00\n"
        "Taxes    ₹27.00\n"
        "Grand Total    ₹597.00\n"
        "Paid via Paytm\n"
    )
    bill = await zomato.parse(plain_zomato, "Your Zomato order from Truffles", RECEIVED_AT)
    assert bill is not None
    assert bill.merchant_name == "Truffles"
    assert bill.order_ref == "ZOM-PT-101"
    assert bill.items[0].quantity == 2
    assert bill.items[0].line_total == 540.0
    assert bill.charges.delivery_fee == 30.0
    assert bill.charges.taxes == 27.0
    assert bill.payment_method == "Paytm"
    assert bill.detail_level == DetailLevel.FULL

    assert await zomato.parse("   ", "Your Zomato order", RECEIVED_AT) is None
    assert await UberEmailParser().parse("<div>Thank you for choosing Uber</div>", "Your trip", RECEIVED_AT) is None
    assert await BlinkitEmailParser().parse("<div>Delivery in 10 mins</div>", "Order update", RECEIVED_AT) is None
    assert await DistrictEmailParser().parse("<div>Event reminder tomorrow</div>", "Reminder", RECEIVED_AT) is None


async def test_tax_deduplication_subject_order_ref_and_district_dining() -> None:
    """Tax summary + CGST/SGST never double-counts; subject order_ref and dining bookings parse cleanly."""
    zomato = ZomatoEmailParser()
    html = """
    <html><body>
      <p>Ordered from: Smoke House Deli</p>
      <table>
        <tr><td>1 x Truffle Pasta</td><td>₹520.00</td></tr>
        <tr><td>Taxes &amp; Charges</td><td>₹26.00</td></tr>
        <tr><td>CGST</td><td>₹13.00</td></tr>
        <tr><td>SGST</td><td>₹13.00</td></tr>
        <tr><td>Grand Total</td><td>₹546.00</td></tr>
      </table>
    </body></html>
    """
    bill = await zomato.parse(html, "Your Zomato order #ZOM-7788", RECEIVED_AT)
    assert bill is not None
    assert bill.order_ref == "ZOM-7788"
    assert bill.charges.taxes == 26.0
    assert bill.detail_level == DetailLevel.FULL

    district = DistrictEmailParser()
    dining_html = """
    <html><body>
      <table>
        <tr><td>Booking ID</td><td>DST-DIN-99</td></tr>
        <tr><td>Venue</td><td>Burma Burma, Indiranagar</td></tr>
        <tr><td>Cover Charge</td><td>₹1,000.00</td></tr>
        <tr><td>Convenience Fee</td><td>₹40.00</td></tr>
        <tr><td>Grand Total</td><td>₹1,040.00</td></tr>
      </table>
    </body></html>
    """
    dining_bill = await district.parse(dining_html, "District dining booking confirmed", RECEIVED_AT)
    assert dining_bill is not None
    assert dining_bill.metadata["event_type"] == "dining"
    assert dining_bill.charges.convenience_fee == 40.0
    assert dining_bill.detail_level == DetailLevel.FULL


async def test_ist_timestamp_normalization_and_date_only_precision() -> None:
    """Naive Indian timestamps default to IST->UTC and date-only receipts flag precision cleanly."""
    # Naive receipt clock time without explicit 'IST' suffix must convert from IST (UTC+05:30) to UTC
    dt_naive, has_time_naive = extract_datetime_with_precision(
        "Order Time: 03 December 2026, 08:04 PM\nCustomer Name: Saksham",
        fallback=datetime(2026, 12, 3, 15, 0, tzinfo=timezone.utc),
        label_hints=("order time", "order date"),
    )
    assert has_time_naive is True
    assert dt_naive == datetime(2026, 12, 3, 14, 34, tzinfo=timezone.utc)

    # Date-only invoice on a different IST day than the email timestamp preserves midnight IST & marks has_time=False
    dt_date_only, has_time_date_only = extract_datetime_with_precision(
        "Invoice Date: 2026-12-05\nOrder Id: 4208871439",
        fallback=datetime(2026, 12, 5, 19, 33, tzinfo=timezone.utc),  # 2026-12-06 01:03 IST
        label_hints=("invoice date", "order date"),
    )
    assert has_time_date_only is False
    assert dt_date_only == datetime(2026, 12, 4, 18, 30, tzinfo=timezone.utc)

    # Date-only receipt on the SAME IST calendar day keeps the fallback clock time & marks has_time=True
    dt_same_day, has_time_same_day = extract_datetime_with_precision(
        "Invoice Date: 2026-12-03",
        fallback=datetime(2026, 12, 3, 14, 34, tzinfo=timezone.utc),
        label_hints=("invoice date", "order date"),
    )
    assert has_time_same_day is True
    assert dt_same_day == datetime(2026, 12, 3, 14, 34, tzinfo=timezone.utc)


async def test_district_real_ramayana_html_skips_payment_rail_and_duplicate_tickets_row() -> None:
    """District movie HTML with 'Tickets' summary + itemized row + 'Samsung Pay UPI' parses FULL without 3x total inflation."""
    parser = DistrictEmailParser()
    html = """
    <html><body>
      <p>Booking Date : Tue, 10 November 2026, 2:02 AM</p>
      <p>Order ID : 10000088485596</p>
      <p>Ramayana</p>
      <p>(U) | Hindi | IMAX 3D</p>
      <table>
        <tr><td>Booking ID</td><td>TUAUDVV</td></tr>
        <tr><td>Date &amp; Time</td><td>Sunday, 15 November 2026 | 6:25 PM</td></tr>
        <tr><td>Theatre</td><td>PVR Nexus (Formerly Forum), Koramangala, Bengaluru</td></tr>
        <tr><td>Screen</td><td>AUDI 1 IMAX</td></tr>
        <tr><td>Seats</td><td>QR - P21</td></tr>
      </table>
      <table><tr><td>Tickets</td><td>₹1500</td></tr></table>
      <table><tr><td>1 x Classic tickets @ ₹1500 each</td><td>₹1500</td></tr></table>
      <table><tr><td>Taxes &amp; Fees</td><td>₹88.50</td></tr></table>
      <table><tr><td>Total Amount Paid</td><td>₹1588.50</td></tr></table>
      <table>
        <tr><td colspan="2">Payment</td></tr>
        <tr><td>Samsung Pay UPI</td><td>₹1588.50</td></tr>
        <tr><td colspan="2">Transaction ID: 10000088485596</td></tr>
      </table>
    </body></html>
    """
    bill = await parser.parse(
        html,
        "It’s Showtime! 🎬 Your movie ticket for Ramayana is confirmed",
        datetime(2026, 11, 9, 20, 32, 31, tzinfo=timezone.utc),
    )
    assert bill is not None
    assert bill.merchant_name == "Ramayana"
    assert bill.order_ref == "TUAUDVV"
    assert bill.detail_level == DetailLevel.FULL
    assert len(bill.items) == 1
    assert bill.items[0].name == "Classic tickets @ ₹1500 each"
    assert bill.items[0].quantity == 1
    assert bill.items[0].line_total == 1500.0
    assert bill.charges.taxes == 88.5
    assert bill.total_paid == 1588.5
    assert bill.metadata["event_name"] == "Ramayana"
    assert bill.metadata["district_order_id"] == "10000088485596"
    assert bill.metadata["venue"] == "PVR Nexus (Formerly Forum), Koramangala, Bengaluru"
    assert bill.metadata["screen"] == "AUDI 1 IMAX"
    assert bill.metadata["seats"] == "QR - P21"
    assert bill.metadata["ticket_count"] == 1


async def test_uber_auto_saver_suggested_fare_stacked_stops_and_promo_rejection() -> None:
    """Uber Auto Saver suggested fare + insurance + stacked timeline stops parse FULL; promo ads return None."""
    parser = UberEmailParser()
    auto_saver_html = """
    <html><body>
      <p>Nov 30, 2026 , 3:50 PM</p>
      <p>Thanks for riding, Saksham</p>
      <table>
        <tr><td>Total</td><td>₹168.68</td></tr>
        <tr><td>Suggested fare</td><td>₹165.68</td></tr>
        <tr><td>Insurance</td><td>₹3.00</td></tr>
        <tr><td>Cash</td><td>₹168.68</td></tr>
      </table>
      <p>Auto Saver</p>
      <p>8.37 kilometres, 27 minutes</p>
      <p>3:52 PM</p>
      <p>43, Bairasandra Main Rd, Bengaluru 560093</p>
      <p>4:19 PM</p>
      <p>Shop No 656, ITPL Main Rd, Bengaluru 560037</p>
    </body></html>
    """
    bill = await parser.parse(
        auto_saver_html,
        "Your Monday afternoon trip with Uber",
        datetime(2026, 11, 30, 10, 50, tzinfo=timezone.utc),
    )
    assert bill is not None
    assert bill.merchant_name == "Auto Saver"
    assert bill.detail_level == DetailLevel.FULL
    assert len(bill.items) == 1
    assert bill.items[0].name == "Auto Saver Fare"
    assert bill.items[0].line_total == 165.68
    assert bill.charges.other_charges == 3.0
    assert bill.total_paid == 168.68
    assert bill.metadata["pickup"] == "43, Bairasandra Main Rd, Bengaluru 560093"
    assert bill.metadata["drop"] == "Shop No 656, ITPL Main Rd, Bengaluru 560037"

    promo_html = """
    <html><body>
      <p>Enjoy 5% back as Uber cash on every ride</p>
      <p>Link Amazon Pay Balance. Credits issued in Uber Cash are limited to INR 100 per day.</p>
    </body></html>
    """
    assert (
        await parser.parse(
            promo_html,
            "You're missing 5% back on every ride.",
            datetime(2026, 10, 17, 12, 10, tzinfo=timezone.utc),
        )
        is None
    )


async def test_uber_wait_time_with_suggested_fare_trip_details_vehicles_and_metro() -> None:
    """Uber parser keeps Suggested fare alongside Wait Time, normalizes Trip details vehicles, and parses Metro tickets."""
    parser = UberEmailParser()

    wait_time_html = """
    <html><body>
      <p>Oct 22, 2026</p>
      <p>11:45 am</p>
      <table>
        <tr><td>Total</td><td>₹697.56</td></tr>
        <tr><td>Booking fee</td><td>₹44.00</td></tr>
        <tr><td>Suggested fare</td><td>₹650.18</td></tr>
        <tr><td>Insurance</td><td>₹3.00</td></tr>
        <tr><td>Wait Time</td><td>₹0.38</td></tr>
        <tr><td>Cash</td><td>₹694.06</td></tr>
        <tr><td>Uber Cash</td><td>₹3.50</td></tr>
      </table>
      <p>Trip details</p>
      <p>Uber Go AC</p>
      <p>38.60 kilometres, 1 hours 10 minutes</p>
      <p>11:54 am</p>
      <p>Urban Living: Laxmi Niwas, Dodsworth Layout, Whitefield, Bengaluru 560066</p>
      <p>1:05 pm</p>
      <p>Terminal 2, Gangamuthanahalli, Karnataka 560300</p>
    </body></html>
    """
    go_ac = await parser.parse(
        wait_time_html,
        "Your Thursday morning trip with Uber",
        datetime(2026, 10, 22, 7, 35, tzinfo=timezone.utc),
    )
    assert go_ac is not None
    assert go_ac.merchant_name == "Uber Go AC"
    assert go_ac.metadata["vehicle_type"] == "Uber Go AC"
    assert go_ac.detail_level == DetailLevel.FULL
    assert [item.name for item in go_ac.items] == ["Uber Go AC Fare", "Wait Time"]
    assert go_ac.items_subtotal == 650.56
    assert go_ac.charges.convenience_fee == 44.0
    assert go_ac.charges.other_charges == 3.0
    assert go_ac.metadata["duration_minutes"] == 70
    assert go_ac.metadata["pickup"] == "Urban Living: Laxmi Niwas, Dodsworth Layout, Whitefield, Bengaluru 560066"
    assert go_ac.metadata["drop"] == "Terminal 2, Gangamuthanahalli, Karnataka 560300"

    auto_wait_html = """
    <html><body>
      <p>Oct 6, 2026</p><p>10:01 am</p>
      <table>
        <tr><td>Total</td><td>₹323.84</td></tr>
        <tr><td>Suggested fare</td><td>₹336.85</td></tr>
        <tr><td>Insurance</td><td>₹3.00</td></tr>
        <tr><td>Wait Time</td><td>₹1.03</td></tr>
        <tr><td>Promotion</td><td>-₹17.04</td></tr>
        <tr><td>Cash</td><td>₹323.84</td></tr>
      </table>
      <p>Trip details</p>
      <p>Auto</p>
      <p>14.38 kilometres, 55 minutes</p>
      <p>10:10 am</p>
      <p>Urban Living: Laxmi Niwas, Whitefield, Bengaluru</p>
      <p>11:06 am</p>
      <p>C V Raman Nagar, Bengaluru</p>
    </body></html>
    """
    auto_bill = await parser.parse(
        auto_wait_html,
        "Your Tuesday morning trip with Uber",
        datetime(2026, 10, 6, 5, 36, tzinfo=timezone.utc),
    )
    assert auto_bill is not None
    assert auto_bill.merchant_name == "Uber Auto"
    assert auto_bill.detail_level == DetailLevel.FULL
    assert auto_bill.discounts.coupon_discount == 17.04
    assert auto_bill.items_subtotal == 337.88

    comfort_airport_html = """
    <html><body>
      <p>Nov 9, 2026</p><p>9:35 pm</p>
      <table>
        <tr><td>Total</td><td>₹1,844.26</td></tr>
        <tr><td>Booking fee</td><td>₹114.00</td></tr>
        <tr><td>Suggested fare</td><td>₹1,411.26</td></tr>
        <tr><td>Insurance</td><td>₹3.00</td></tr>
        <tr><td>Paid to airport</td><td>₹296.00</td></tr>
        <tr><td>Toll</td><td>₹120.00</td></tr>
        <tr><td>Promotion</td><td>-₹100.00</td></tr>
        <tr><td>Estimated fare</td><td>₹1,399.35</td></tr>
      </table>
      <p>Trip details</p>
      <p>Comfort</p>
      <p>50.83 kilometres, 1 hours 15 minutes</p>
    </body></html>
    """
    comfort_bill = await parser.parse(
        comfort_airport_html,
        "Your Monday evening trip with Uber",
        datetime(2026, 11, 9, 17, 23, tzinfo=timezone.utc),
    )
    assert comfort_bill is not None
    assert comfort_bill.merchant_name == "Uber Comfort"
    assert comfort_bill.detail_level == DetailLevel.FULL
    assert comfort_bill.charges.convenience_fee == 114.0
    assert comfort_bill.charges.other_charges == 419.0
    assert comfort_bill.metadata["duration_minutes"] == 75

    non_ac_html = """
    <html><body>
      <p>Nov 15, 2026</p><p>10:20 pm</p>
      <table>
        <tr><td>Total</td><td>₹499.79</td></tr>
        <tr><td>Booking fee</td><td>₹4.90</td></tr>
        <tr><td>Suggested fare</td><td>₹491.89</td></tr>
        <tr><td>Insurance</td><td>₹3.00</td></tr>
      </table>
      <p>Trip details</p>
      <p>Non AC Saver</p>
      <p>19.94 kilometres, 39 minutes</p>
    </body></html>
    """
    non_ac_bill = await parser.parse(
        non_ac_html,
        "Your Sunday evening trip with Uber",
        datetime(2026, 11, 15, 17, 34, tzinfo=timezone.utc),
    )
    assert non_ac_bill is not None
    assert non_ac_bill.merchant_name == "Non AC Saver"
    assert non_ac_bill.detail_level == DetailLevel.FULL

    metro_html = """
    <html><body>
      <p>Oct 13, 2026</p><p>4:32 pm</p>
      <p>Here is the receipt for your metro ticket.</p>
      <table>
        <tr><td>Total</td><td>₹70.00</td></tr>
        <tr><td>Ticket fare</td><td>₹70.00</td></tr>
        <tr><td>Purchase ID</td><td>39f04609-ad70-40a7-bb83-3189e7550c27</td></tr>
      </table>
    </body></html>
    """
    metro_bill = await parser.parse(
        metro_html,
        "Uber: Your public transport ticket receipt",
        datetime(2026, 10, 13, 11, 3, tzinfo=timezone.utc),
    )
    assert metro_bill is not None
    assert metro_bill.merchant_name == "Uber Metro"
    assert metro_bill.order_ref == "39f04609-ad70-40a7-bb83-3189e7550c27"
    assert metro_bill.detail_level == DetailLevel.FULL


async def test_uber_extracts_times_license_plate_driver_rating_and_map_coords() -> None:
    """Uber parser captures pickup/drop clock times, license plate, lowercase driver + rating, and static-map coords."""
    parser = UberEmailParser()
    html = """
    <html><body>
      <p>Nov 30, 2026</p>
      <p>3:50 PM</p>
      <table>
        <tr><td>Total</td><td>₹168.68</td></tr>
        <tr><td>Suggested fare</td><td>₹165.68</td></tr>
        <tr><td>Insurance</td><td>₹3.00</td></tr>
        <tr><td>Cash</td><td>₹168.68</td></tr>
      </table>
      <p>Trip details</p>
      <p>Auto Saver</p>
      <p>8.37 kilometres, 27 minutes</p>
      <p>License Plate:</p>
      <p>KA02AE9053</p>
      <p>3:52 pm</p>
      <p>43, Bairasandra Main Rd, Bengaluru 560093</p>
      <p>4:19 pm</p>
      <p>Shop No 656, ITPL Main Rd, Bengaluru 560037</p>
      <img src="https://static-maps.uber.com/map?width=312&height=358&marker=lat%3A12.97915%24lng%3A77.66624%24icon%3Ahttps%3A%2F%2Fd1a3f4spazzrp4.cloudfront.net%2Freceipt-new%2Forigin%402x.png&marker=lat%3A12.95846%24lng%3A77.71572%24icon%3Ahttps%3A%2F%2Fd1a3f4spazzrp4.cloudfront.net%2Freceipt-new%2Fdestination%402x.png" alt="" />
      <p>You rode with shivakumar</p>
      <p>4.98</p>
    </body></html>
    """
    bill = await parser.parse(
        html,
        "Your Monday afternoon trip with Uber",
        datetime(2026, 11, 30, 10, 50, tzinfo=timezone.utc),
    )
    assert bill is not None
    assert bill.merchant_name == "Auto Saver"
    assert bill.detail_level == DetailLevel.FULL
    assert bill.metadata["pickup_time"] == "3:52 PM"
    assert bill.metadata["drop_time"] == "4:19 PM"
    assert bill.metadata["license_plate"] == "KA02AE9053"
    assert bill.metadata["driver_name"] == "shivakumar"
    assert bill.metadata["driver_rating"] == 4.98
    assert bill.metadata["pickup_lat"] == 12.97915
    assert bill.metadata["pickup_lng"] == 77.66624
    assert bill.metadata["drop_lat"] == 12.95846
    assert bill.metadata["drop_lng"] == 77.71572
    assert bill.metadata["route_map_url"].startswith("https://static-maps.uber.com/map?")

    bike_html = """
    <html><body>
      <table><tr><td>Trip Fare</td><td>₹55.00</td></tr><tr><td>Total</td><td>₹55.00</td></tr></table>
      <p>Trip details</p>
      <p>Bike</p>
      <p>3.2 km, 11 mins</p>
      <p>License Plate: KA05XY1122</p>
    </body></html>
    """
    bike_bill = await parser.parse(
        bike_html,
        "Your trip with Uber",
        datetime(2026, 11, 30, 11, 0, tzinfo=timezone.utc),
    )
    assert bike_bill is not None
    assert bike_bill.merchant_name == "Uber Moto"
    assert bike_bill.metadata["license_plate"] == "KA05XY1122"
