"""Uber HTML email receipt parser (Rides vertical — Wave 1)."""

from __future__ import annotations

from datetime import datetime
import re
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from bs4 import BeautifulSoup

from app.models.bill import Bill, BillCharges, BillDiscounts, BillItem
from app.models.catalog import SERVICE_CATALOG
from app.models.common import round_currency
from app.models.enums import ServiceName, Vertical
from app.parsers.base import (
    DEFAULT_RECEIPT_SUBJECT_KEYWORDS,
    BaseEmailParser,
    build_soup,
    clean_text,
    extract_all_inr_amounts,
    extract_datetime_with_precision,
    extract_label_value_pairs,
    extract_order_ref,
    extract_payment_method,
    extract_text_lines,
    is_non_receipt_subject,
    matches_service_email,
    parse_inr_amount,
    parse_inr_or_free,
    pick_best_total,
    resolve_tax_total,
)

_UBER_DEF = SERVICE_CATALOG[ServiceName.UBER]
_UBER_SUBJECT_KEYWORDS = DEFAULT_RECEIPT_SUBJECT_KEYWORDS + ("trip", "ride", "uber")

_UBER_TRIP_REF_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\btrip\s*(?:id|no\.?|number|#)\s*[:\-]?\s*#?([A-Z0-9][A-Z0-9\-]{3,40})\b", re.IGNORECASE),
    re.compile(r"\bride\s*(?:id|no\.?|number|#)\s*[:\-]?\s*#?([A-Z0-9][A-Z0-9\-]{3,40})\b", re.IGNORECASE),
    re.compile(r"\bpurchase\s*(?:id|no\.?|number|#)\s*[:\-]?\s*#?([A-Z0-9][A-Z0-9\-]{3,40})\b", re.IGNORECASE),
    re.compile(r"\breceipt\s*#\s*([A-Z0-9][A-Z0-9\-]{3,40})\b", re.IGNORECASE),
)

_VEHICLE_TYPES: tuple[str, ...] = (
    "Uber Go Sedan",
    "Uber Go AC",
    "Uber Intercity",
    "Uber Premier",
    "Uber Comfort",
    "Uber Rentals",
    "Uber Shuttle",
    "Uber Reserve",
    "Uber Green",
    "Uber Black",
    "Uber Auto Saver",
    "Uber Auto",
    "Auto Saver",
    "Non AC Saver",
    "Auto Priority",
    "Bike Saver",
    "Moto Saver",
    "Uber Moto",
    "Uber Bike",
    "Uber Courier",
    "Uber Pool",
    "Uber Priority",
    "Uber XL",
    "Uber Pet",
    "Uber Go",
    "Uber Sedan",
    "Uber Mini",
    "Uber Electric",
    "Uber Metro",
)

_VEHICLE_ALIASES: dict[str, str] = {
    "auto": "Uber Auto",
    "uber auto": "Uber Auto",
    "auto saver": "Auto Saver",
    "uber auto saver": "Auto Saver",
    "auto priority": "Auto Priority",
    "non ac saver": "Non AC Saver",
    "non-ac saver": "Non AC Saver",
    "comfort": "Uber Comfort",
    "uber comfort": "Uber Comfort",
    "premier": "Uber Premier",
    "uber premier": "Uber Premier",
    "moto": "Uber Moto",
    "uber moto": "Uber Moto",
    "bike": "Uber Moto",
    "uber bike": "Uber Moto",
    "bike saver": "Bike Saver",
    "moto saver": "Moto Saver",
    "go": "Uber Go",
    "uber go": "Uber Go",
    "uber go ac": "Uber Go AC",
    "go ac": "Uber Go AC",
    "go sedan": "Uber Go Sedan",
    "uber go sedan": "Uber Go Sedan",
    "xl": "Uber XL",
    "uber xl": "Uber XL",
    "pool": "Uber Pool",
    "uber pool": "Uber Pool",
    "priority": "Uber Priority",
    "uber priority": "Uber Priority",
    "sedan": "Uber Sedan",
    "uber sedan": "Uber Sedan",
    "mini": "Uber Mini",
    "uber mini": "Uber Mini",
    "electric": "Uber Electric",
    "uber electric": "Uber Electric",
    "intercity": "Uber Intercity",
    "uber intercity": "Uber Intercity",
    "rentals": "Uber Rentals",
    "uber rentals": "Uber Rentals",
    "shuttle": "Uber Shuttle",
    "uber shuttle": "Uber Shuttle",
    "reserve": "Uber Reserve",
    "uber reserve": "Uber Reserve",
    "green": "Uber Green",
    "uber green": "Uber Green",
    "black": "Uber Black",
    "uber black": "Uber Black",
    "courier": "Uber Courier",
    "uber courier": "Uber Courier",
    "pet": "Uber Pet",
    "uber pet": "Uber Pet",
    "uber metro": "Uber Metro",
}

_DISTANCE_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:km|kms|kilometre[s]?|kilometer[s]?)\b", re.IGNORECASE)
_DURATION_RE = re.compile(
    r"(?:(?P<hours>\d+)\s*(?:hr|hrs|hour|hours)\s*)?(?P<mins>\d+)\s*(?:min|mins|minute|minutes)\b",
    re.IGNORECASE,
)
_TIMELINE_STOP_RE = re.compile(r"^\s*(?P<time>\d{1,2}:\d{2}\s*(?:AM|PM)?)\s*[\|\-–]?\s*(?P<loc>.{5,200})$", re.IGNORECASE)
_TIMELINE_ONLY_TIME_RE = re.compile(r"^\s*\d{1,2}:\d{2}\s*(?:AM|PM)?\s*$", re.IGNORECASE)
_UBER_PROMO_BODY_RE = re.compile(
    r"\b(?:try\s+\d+\s+weeks?\s+for\s+free|uber\s+one\s+is\s+a\s+subscription|"
    r"you'?re\s+missing\s+\d+%\s+back|enjoy\s+\d+%\s+back\s+as\s+uber\s+cash)\b",
    re.IGNORECASE,
)
_UBER_RECEIPT_BODY_RE = re.compile(
    r"\b(?:thanks\s+for\s+riding|thanks\s+for\s+booking|you\s+rode\s+with|download\s+pdf|"
    r"trip\s+fare|suggested\s+fare|ticket\s+fare|base\s+fare|trip\s+id|purchase\s+id)\b",
    re.IGNORECASE,
)
_DRIVER_RE = re.compile(
    r"\b(?:[Yy]ou\s+rode\s+with|[Dd]river(?:\s+[Nn]ame)?\s*[:\-])\s*([A-Za-z][A-Za-z.']*(?:[ \t]+[A-Za-z][A-Za-z.']*){0,2})\b"
)
_LICENSE_PLATE_INLINE_RE = re.compile(
    r"^license\s*plate\s*[:\-]?\s*([A-Z0-9][A-Z0-9 \-]{3,16})$",
    re.IGNORECASE,
)
_LICENSE_PLATE_VALUE_RE = re.compile(r"^[A-Z0-9][A-Z0-9 \-]{3,16}$", re.IGNORECASE)
_RATING_VALUE_RE = re.compile(r"^([1-5](?:\.\d{1,2})?)$")
_MARKER_COORD_RE = re.compile(r"lat:([-+]?\d+(?:\.\d+)?)\$lng:([-+]?\d+(?:\.\d+)?)", re.IGNORECASE)
_INCLUSIVE_TAX_RE = re.compile(r"\b(?:incl\.?|inclusive|included|tax\s+breakup|gst\s+breakup)\b", re.IGNORECASE)


def _normalize_clock_label(raw_time: str | None) -> str | None:
    """Format extracted clock time cleanly (e.g. '3:52 pm' -> '3:52 PM')."""
    if not raw_time:
        return None
    cleaned = clean_text(raw_time)
    if not cleaned:
        return None
    return re.sub(r"\b(am|pm)\b", lambda m: m.group(1).upper(), cleaned, flags=re.IGNORECASE)


def _parse_driver_rating(raw_value: str | None) -> float | None:
    """Parse a 1.0–5.0 driver rating string safely."""
    if not raw_value:
        return None
    match = _RATING_VALUE_RE.match(clean_text(raw_value))
    if not match:
        return None
    rating = round(float(match.group(1)), 2)
    return rating if 1.0 <= rating <= 5.0 else None


def _extract_uber_map_details(soup: BeautifulSoup | None) -> dict[str, Any]:
    """Extract pickup/drop coordinates and static route map URL from Uber receipt map images."""
    if soup is None:
        return {
            "pickup_lat": None,
            "pickup_lng": None,
            "drop_lat": None,
            "drop_lng": None,
            "route_map_url": None,
        }

    for img in soup.find_all("img", src=True):
        src = clean_text(str(img.get("src") or ""))
        if "static-maps.uber.com" not in src.lower():
            continue
        parsed = urlsplit(src)
        qs = parse_qs(parsed.query)
        markers = [unquote(m) for m in qs.get("marker", [])]
        pickup_coords: tuple[float, float] | None = None
        drop_coords: tuple[float, float] | None = None
        fallback_coords: list[tuple[float, float]] = []

        for marker in markers:
            coord_match = _MARKER_COORD_RE.search(marker)
            if not coord_match:
                continue
            lat = round(float(coord_match.group(1)), 6)
            lng = round(float(coord_match.group(2)), 6)
            fallback_coords.append((lat, lng))
            low_marker = marker.lower()
            if "origin" in low_marker and pickup_coords is None:
                pickup_coords = (lat, lng)
            elif "destination" in low_marker and drop_coords is None:
                drop_coords = (lat, lng)

        if pickup_coords is None and len(fallback_coords) >= 1:
            pickup_coords = fallback_coords[0]
        if drop_coords is None and len(fallback_coords) >= 2:
            drop_coords = fallback_coords[-1]

        return {
            "pickup_lat": pickup_coords[0] if pickup_coords else None,
            "pickup_lng": pickup_coords[1] if pickup_coords else None,
            "drop_lat": drop_coords[0] if drop_coords else None,
            "drop_lng": drop_coords[1] if drop_coords else None,
            "route_map_url": src if src.lower().startswith("https://static-maps.uber.com/") else None,
        }

    return {
        "pickup_lat": None,
        "pickup_lng": None,
        "drop_lat": None,
        "drop_lng": None,
        "route_map_url": None,
    }


def _normalize_vehicle_label(raw_label: str) -> str:
    """Normalize known Uber India product names (e.g. 'Auto' -> 'Uber Auto')."""
    cleaned = clean_text(raw_label)
    if not cleaned:
        return "Uber Trip"
    return _VEHICLE_ALIASES.get(cleaned.lower(), cleaned)


def _detect_vehicle_type(
    text: str,
    subject: str,
    lines: list[str] | None = None,
) -> str:
    """Detect the specific Uber ride product (e.g., Uber Go AC, Uber Auto, Auto Saver) from receipt text."""
    combined = f"{subject}\n{text}"
    if re.search(r"\b(?:metro\s+ticket|public\s+transport\s+ticket)\b", combined, re.IGNORECASE):
        return "Uber Metro"

    if lines:
        for idx, line in enumerate(lines):
            if clean_text(line).lower() == "trip details" and idx + 1 < len(lines):
                candidate = clean_text(lines[idx + 1])
                if (
                    candidate
                    and len(candidate) <= 48
                    and not _DISTANCE_RE.search(candidate)
                    and not _TIMELINE_ONLY_TIME_RE.match(candidate)
                    and not candidate.lower().startswith("license plate")
                ):
                    return _normalize_vehicle_label(candidate)

    for product in _VEHICLE_TYPES:
        if re.search(rf"\b{re.escape(product)}\b", combined, re.IGNORECASE):
            return _normalize_vehicle_label(product)
    return "Uber Trip"


def _extract_route_details(
    pairs: list[tuple[str, str]],
    lines: list[str],
    body_text: str,
) -> dict[str, str | float | None]:
    """Extract pickup/drop stops, times, distance_km, duration_minutes, license_plate, driver, and rating."""
    pickup: str | None = None
    drop: str | None = None
    pickup_time: str | None = None
    drop_time: str | None = None
    license_plate: str | None = None
    driver_name: str | None = None
    driver_rating: float | None = None

    for label, value in pairs:
        low = label.lower()
        if any(k in low for k in ("pickup time", "pick-up time", "start time")):
            if pickup_time is None:
                pickup_time = _normalize_clock_label(value)
        elif any(k in low for k in ("drop time", "drop-off time", "dropoff time", "end time")):
            if drop_time is None:
                drop_time = _normalize_clock_label(value)
        elif any(k in low for k in ("pickup", "pick-up", "pick up", "origin")) or low == "from":
            if pickup is None:
                pickup = clean_text(value)[:240]
        elif any(k in low for k in ("drop-off", "dropoff", "drop off", "destination")) or low in {"drop", "to"}:
            if drop is None and not low.startswith("to pay"):
                drop = clean_text(value)[:240]
        elif "license plate" in low or "vehicle number" in low or "vehicle no" in low:
            if license_plate is None and _LICENSE_PLATE_VALUE_RE.match(clean_text(value)):
                license_plate = clean_text(value).upper()
        elif "you rode with" in low:
            m_driver = _DRIVER_RE.search(label)
            if m_driver and driver_name is None:
                driver_name = clean_text(m_driver.group(1))
            if driver_rating is None:
                driver_rating = _parse_driver_rating(value)

    if pickup is None or drop is None or pickup_time is None or drop_time is None:
        timeline_stops: list[tuple[str | None, str]] = []
        for idx, line in enumerate(lines):
            stop_match = _TIMELINE_STOP_RE.match(line)
            if stop_match:
                loc = clean_text(stop_match.group("loc"))
                stop_time = _normalize_clock_label(stop_match.group("time"))
                if loc and not re.search(r"^(?:₹|rs|inr|\d+\.\d+\s*km)", loc, re.IGNORECASE):
                    timeline_stops.append((stop_time, loc))
            elif _TIMELINE_ONLY_TIME_RE.match(line) and idx + 1 < len(lines):
                next_loc = clean_text(lines[idx + 1])
                if (
                    len(next_loc) >= 8
                    and not _TIMELINE_ONLY_TIME_RE.match(next_loc)
                    and not re.search(r"^(?:₹|rs|inr|thanks\s+for|download|total|suggested|payments?)", next_loc, re.IGNORECASE)
                ):
                    timeline_stops.append((_normalize_clock_label(line), next_loc))
        if len(timeline_stops) >= 2:
            pickup_time = pickup_time or timeline_stops[0][0]
            pickup = pickup or timeline_stops[0][1][:240]
            drop_time = drop_time or timeline_stops[-1][0]
            drop = drop or timeline_stops[-1][1][:240]

    if license_plate is None:
        for idx, line in enumerate(lines):
            cleaned_line = clean_text(line)
            inline_plate = _LICENSE_PLATE_INLINE_RE.match(cleaned_line)
            if inline_plate:
                license_plate = clean_text(inline_plate.group(1)).upper()
                break
            if re.match(r"^license\s*plate\s*:?\s*$", cleaned_line, re.IGNORECASE) and idx + 1 < len(lines):
                next_plate = clean_text(lines[idx + 1])
                if _LICENSE_PLATE_VALUE_RE.match(next_plate) and any(ch.isdigit() for ch in next_plate):
                    license_plate = next_plate.upper()
                    break

    distance_km: float | None = None
    dist_match = _DISTANCE_RE.search(body_text)
    if dist_match:
        try:
            distance_km = round(float(dist_match.group(1)), 2)
        except ValueError:
            distance_km = None

    duration_minutes: int | None = None
    dur_match = _DURATION_RE.search(body_text)
    if dur_match:
        hours = int(dur_match.group("hours") or 0)
        mins = int(dur_match.group("mins") or 0)
        total_mins = hours * 60 + mins
        if total_mins > 0:
            duration_minutes = total_mins

    if driver_name is None:
        driver_match = _DRIVER_RE.search(body_text)
        driver_name = clean_text(driver_match.group(1)) if driver_match else None

    if driver_rating is None:
        for idx, line in enumerate(lines):
            if line.lower().startswith("you rode with ") and idx + 1 < len(lines):
                parsed_rating = _parse_driver_rating(lines[idx + 1])
                if parsed_rating is not None:
                    driver_rating = parsed_rating
                    break

    return {
        "pickup": pickup,
        "drop": drop,
        "pickup_time": pickup_time,
        "drop_time": drop_time,
        "distance_km": distance_km,
        "duration_minutes": duration_minutes,
        "license_plate": license_plate,
        "driver_name": driver_name,
        "driver_rating": driver_rating,
    }


def extract_uber_financials(
    pairs: list[tuple[str, str]],
    body_text: str,
    vehicle_type: str,
) -> tuple[list[BillItem], BillCharges, BillDiscounts, float | None]:
    """Extract ride fare items, surcharges, taxes, discounts, and payable total from Uber rows."""
    granular_fare_items: list[BillItem] = []
    addon_fare_items: list[BillItem] = []
    summary_fare_item: BillItem | None = None

    surge_fee = 0.0
    convenience_fee = 0.0
    platform_fee = 0.0
    tip = 0.0
    other_charges = 0.0
    explicit_tax_total: float | None = None
    tax_components: list[float] = []

    coupon_discount = 0.0
    other_discount = 0.0
    cashback = 0.0
    total_candidates: list[tuple[int, float]] = []

    for label, value in pairs:
        low = label.lower()

        if any(k in low for k in ("grand total", "amount charged", "total paid", "fare paid", "net payable")):
            amt = parse_inr_amount(value, allow_bare_number=True)
            if amt is not None and amt >= 0:
                total_candidates.append((4, amt))
            continue

        if low == "total" or low.startswith("total (") or low == "total fare":
            amt = parse_inr_amount(value, allow_bare_number=True)
            if amt is not None and amt >= 0:
                total_candidates.append((3, amt))
            continue

        if any(k in low for k in ("paid via", "charged to", "upi", "visa", "mastercard", "paytm", "uber cash", "cash")):
            amt = parse_inr_amount(value, allow_bare_number=False)
            if amt is not None and amt >= 0 and "promotion" not in low:
                total_candidates.append((2, amt))
            continue

        if "subtotal" in low or low in {"trip fare", "ride fare", "normal fare", "suggested fare", "ticket fare", "fare"}:
            amt = parse_inr_amount(value, allow_bare_number=True)
            if amt is not None and amt > 0:
                summary_fare_item = BillItem(
                    name=f"{vehicle_type} Fare",
                    quantity=1,
                    unit_price=amt,
                    line_total=amt,
                    category="ride_fare",
                )
            continue

        if any(k in low for k in ("wait time", "waiting charge", "waiting fee")):
            amt = parse_inr_amount(value, allow_bare_number=True)
            if amt is not None and amt > 0:
                addon_fare_items.append(
                    BillItem(
                        name=clean_text(label)[:240],
                        quantity=1,
                        unit_price=amt,
                        line_total=amt,
                        category="ride_fare",
                    )
                )
            continue

        if low == "time" or any(
            k in low
            for k in ("base fare", "minimum fare", "distance", "time charge", "ride time")
        ):
            amt = parse_inr_amount(value, allow_bare_number=True)
            if amt is not None and amt > 0:
                granular_fare_items.append(
                    BillItem(
                        name=clean_text(label)[:240],
                        quantity=1,
                        unit_price=amt,
                        line_total=amt,
                        category="ride_fare",
                    )
                )
            continue

        if any(k in low for k in ("surge", "high demand", "dynamic pricing")):
            amt = parse_inr_or_free(value, allow_bare_number=True)
            if amt is not None and amt >= 0:
                surge_fee = round_currency(surge_fee + amt)
            continue

        if any(k in low for k in ("booking fee", "access fee", "convenience fee")):
            amt = parse_inr_or_free(value, allow_bare_number=True)
            if amt is not None and amt >= 0:
                convenience_fee = round_currency(convenience_fee + amt)
            continue

        if "platform fee" in low:
            amt = parse_inr_or_free(value, allow_bare_number=True)
            if amt is not None and amt >= 0:
                platform_fee = round_currency(platform_fee + amt)
            continue

        if any(k in low for k in ("cgst", "sgst", "igst", "gst", "tax")):
            if _INCLUSIVE_TAX_RE.search(low):
                continue
            amt = parse_inr_amount(value, allow_bare_number=True)
            if amt is None or amt < 0:
                continue
            if any(k in low for k in ("cgst", "sgst", "igst")) and not (
                "cgst" in low and "sgst" in low
            ):
                tax_components.append(amt)
            else:
                explicit_tax_total = round_currency((explicit_tax_total or 0.0) + amt)
            continue

        if "tip" in low or "compliment" in low:
            amt = parse_inr_or_free(value, allow_bare_number=True)
            if amt is not None and amt >= 0:
                tip = round_currency(tip + amt)
            continue

        if any(k in low for k in ("toll", "airport", "mcd", "parking", "state tax", "insurance")):
            amt = parse_inr_or_free(value, allow_bare_number=True)
            if amt is not None and amt >= 0:
                other_charges = round_currency(other_charges + amt)
            continue

        if "cashback" in low:
            amt = parse_inr_amount(value, allow_bare_number=True)
            if amt is not None:
                cashback = round_currency(cashback + abs(amt))
            continue

        if any(k in low for k in ("promo", "promotion", "discount", "voucher", "uber one")):
            amt = parse_inr_amount(value, allow_bare_number=True)
            if amt is not None and amt != 0.0:
                if "promo" in low:
                    coupon_discount = round_currency(coupon_discount + abs(amt))
                else:
                    other_discount = round_currency(other_discount + abs(amt))
            continue

        if "round" in low:
            amt = parse_inr_amount(value, allow_bare_number=True)
            if amt is not None and abs(amt) <= 2.0:
                if amt > 0:
                    other_charges = round_currency(other_charges + amt)
                elif amt < 0:
                    other_discount = round_currency(other_discount + abs(amt))
            continue

    total_paid = pick_best_total(total_candidates)
    if total_paid is None:
        total_match = re.search(
            r"\b(?:total|amount\s+charged|trip\s+fare)\b[^₹\n\r]{0,25}((?:₹|rs\.?|inr)\s*[\d,]+(?:\.\d{1,2})?)",
            clean_text(body_text),
            re.IGNORECASE,
        )
        if total_match:
            total_paid = parse_inr_amount(total_match.group(1))
        else:
            amounts = [val for val in extract_all_inr_amounts(body_text) if val > 0]
            if amounts:
                total_paid = amounts[-1]

    if granular_fare_items:
        items = [*granular_fare_items, *addon_fare_items]
    elif summary_fare_item:
        items = [summary_fare_item, *addon_fare_items]
    else:
        items = addon_fare_items
    taxes = resolve_tax_total(explicit_tax_total, tax_components)
    charges = BillCharges(
        platform_fee=platform_fee,
        surge_fee=surge_fee,
        convenience_fee=convenience_fee,
        taxes=taxes,
        tip=tip,
        other_charges=other_charges,
    )
    discounts = BillDiscounts(
        coupon_discount=coupon_discount,
        cashback=cashback,
        other_discount=other_discount,
    )
    return items, charges, discounts, total_paid


class UberEmailParser(BaseEmailParser):
    """HTML email parser for Uber ride receipts."""

    service_name: str = ServiceName.UBER.value
    vertical: str = Vertical.RIDES.value
    parser_version: str = "1.4.0"

    async def can_parse(self, sender: str, subject: str) -> bool:
        """Return True for transactional Uber trip receipts while filtering promos/OTPs."""
        return matches_service_email(
            sender,
            subject,
            exact_senders=_UBER_DEF.known_senders,
            domains=("uber.com",),
            receipt_keywords=_UBER_SUBJECT_KEYWORDS,
        )

    async def parse(
        self,
        html_content: str,
        subject: str,
        received_at: datetime,
    ) -> Bill | None:
        """Extract route metadata, fare breakdown, surge, taxes, tip, and total from Uber HTML."""
        if not html_content or not html_content.strip():
            return None
        if is_non_receipt_subject(subject):
            return None

        soup = build_soup(html_content)
        lines = extract_text_lines(soup, html_content)
        if not lines:
            return None
        body_text = "\n".join(lines)
        if _UBER_PROMO_BODY_RE.search(body_text) and not _UBER_RECEIPT_BODY_RE.search(body_text):
            return None
        pairs = extract_label_value_pairs(soup, html_content)

        vehicle_type = _detect_vehicle_type(body_text, subject, lines)
        order_ref = extract_order_ref(body_text, _UBER_TRIP_REF_PATTERNS) or extract_order_ref(
            subject, _UBER_TRIP_REF_PATTERNS
        )
        order_date, order_date_has_time = extract_datetime_with_precision(
            body_text,
            fallback=received_at,
            label_hints=("trip date", "ride date", "date", "issued on"),
        )
        payment_method = extract_payment_method(body_text, pairs)
        route = _extract_route_details(pairs, lines, body_text)
        map_details = _extract_uber_map_details(soup)

        items, charges, discounts, total_paid = extract_uber_financials(
            pairs, body_text, vehicle_type
        )
        if total_paid is None:
            return None
        if not items and charges.total_charges == 0.0 and total_paid == 0.0:
            return None

        metadata = {
            "trip_id": order_ref,
            "vehicle_type": vehicle_type,
            "pickup": route["pickup"],
            "drop": route["drop"],
            "pickup_time": route["pickup_time"],
            "drop_time": route["drop_time"],
            "distance_km": route["distance_km"],
            "duration_minutes": route["duration_minutes"],
            "license_plate": route["license_plate"],
            "driver_name": route["driver_name"],
            "driver_rating": route["driver_rating"],
            "pickup_lat": map_details["pickup_lat"],
            "pickup_lng": map_details["pickup_lng"],
            "drop_lat": map_details["drop_lat"],
            "drop_lng": map_details["drop_lng"],
            "route_map_url": map_details["route_map_url"],
            "order_date_has_time": order_date_has_time,
        }

        return self.build_bill(
            merchant_name=vehicle_type,
            order_date=order_date,
            total_paid=total_paid,
            order_ref=order_ref,
            items=items,
            charges=charges,
            discounts=discounts,
            payment_method=payment_method,
            metadata=metadata,
        )
