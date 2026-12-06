"""District (by Zomato) HTML email receipt parser (Events vertical — Wave 1)."""

from __future__ import annotations

from datetime import datetime
import re

from bs4 import BeautifulSoup

from app.models.bill import Bill, BillItem
from app.models.catalog import SERVICE_CATALOG
from app.models.common import round_currency
from app.models.enums import ServiceName, Vertical
from app.parsers.base import (
    DEFAULT_RECEIPT_SUBJECT_KEYWORDS,
    NON_ITEM_LABEL_RE,
    BaseEmailParser,
    build_soup,
    clean_text,
    decode_rfc2047,
    extract_datetime_with_precision,
    extract_label_value_pairs,
    extract_order_items,
    extract_order_ref,
    extract_payment_method,
    extract_retail_financials,
    extract_text_lines,
    is_non_receipt_subject,
    matches_service_email,
    parse_inr_amount,
    visible_text,
)

_DISTRICT_DEF = SERVICE_CATALOG[ServiceName.DISTRICT]
_DISTRICT_SUBJECT_KEYWORDS = DEFAULT_RECEIPT_SUBJECT_KEYWORDS + (
    "district",
    "event",
    "movie",
    "concert",
    "dining",
    "show",
    "pass",
)

_DISTRICT_BOOKING_REF_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bbooking\s*(?:id|no\.?|number|code|#)\s*[:\-]?\s*#?([A-Z0-9][A-Z0-9\-]{3,36})\b", re.IGNORECASE),
    re.compile(r"\bticket\s*(?:id|no\.?|number|#)\s*[:\-]?\s*#?([A-Z0-9][A-Z0-9\-]{3,36})\b", re.IGNORECASE),
    re.compile(r"\border\s*(?:id|no\.?|number|#)\s*[:\-]?\s*#?([A-Z0-9][A-Z0-9\-]{3,36})\b", re.IGNORECASE),
)
_DISTRICT_SUBJECT_EVENT_RE = re.compile(
    r"\b(?:tickets?|booking(?:\s+confirmed|\s+confirmation)?|passes?)\s+(?:for|at)\s+(?P<name>.+?)(?:\s+on\s+|\s+at\s+|\s*\|\s*|\s*$)",
    re.IGNORECASE,
)
_GENERIC_DISTRICT_HEADING_RE = re.compile(
    r"^(?:district|booking\s+(?:confirmed|confirmation|summary|details)|ticket\s+confirmation|order\s+summary|tax\s+invoice)$",
    re.IGNORECASE,
)
_TICKET_QTY_HINT_RE = re.compile(r"\b(?P<qty>\d{1,3})\s*(?:tickets?|passes?|seats?|guests?|x)\b", re.IGNORECASE)
_TICKET_ROW_RE = re.compile(
    r"\b(?:ticket|pass|seat|entry|cover\s*charge|general\s+admission|vip|gold|silver|platinum|imax|3d|2d)\b",
    re.IGNORECASE,
)
_FNB_ROW_RE = re.compile(r"\b(?:popcorn|coke|pepsi|combo|nachos|beverage|snack|meal|food)\b", re.IGNORECASE)


def _infer_event_type(text: str, explicit_type: str | None) -> str:
    """Classify District bookings into movies, concerts, dining, comedy, sports, or events."""
    combined = f"{explicit_type or ''} {text}".lower()
    if any(k in combined for k in ("movie", "cinema", "imax", "pvr", "inox", "cinepolis", "audi", "screen", "film")):
        return "movies"
    if any(k in combined for k in ("dining", "table reservation", "restaurant", "buffet", "dine")):
        return "dining"
    if any(k in combined for k in ("comedy", "standup", "stand-up", "open mic")):
        return "comedy"
    if any(k in combined for k in ("cricket", "match", "ipl", "football", "sports", "kabaddi", "tennis")):
        return "sports"
    if any(k in combined for k in ("concert", "festival", "live music", "music", "gig", "dj", "tour", "standing pass")):
        return "concerts"
    if "stadium" in combined:
        return "sports"
    if "show" in combined:
        return "concerts"
    return "events"


def _extract_event_details(
    soup: BeautifulSoup,
    pairs: list[tuple[str, str]],
    body_text: str,
    subject: str,
) -> dict[str, str | None]:
    """Extract event title, venue, seats, screen, showtime, and category type."""
    event_name: str | None = None
    venue: str | None = None
    seats: str | None = None
    screen: str | None = None
    event_date: str | None = None
    explicit_type: str | None = None

    for label, value in pairs:
        low = label.lower()
        cleaned_val = clean_text(value)
        if not cleaned_val:
            continue
        if low in {"event", "event name", "movie", "movie name", "show", "experience"}:
            event_name = event_name or cleaned_val[:240]
        elif low in {"venue", "cinema", "theatre", "theater", "location", "restaurant"}:
            venue = venue or cleaned_val[:240]
        elif "seat" in low or low in {"section", "tier"}:
            seats = seats or cleaned_val[:120]
        elif "screen" in low or "audi" in low:
            screen = screen or cleaned_val[:120]
        elif any(k in low for k in ("showtime", "show time", "event date", "date & time", "show date")):
            event_date = event_date or cleaned_val[:120]
        elif low in {"category", "event type", "type"}:
            explicit_type = explicit_type or cleaned_val[:60]

    if event_name is None:
        for tag in soup.find_all(["h1", "h2", "h3"]):
            heading = visible_text(tag)
            if (
                heading
                and 2 <= len(heading) <= 100
                and not _GENERIC_DISTRICT_HEADING_RE.match(heading)
                and "₹" not in heading
                and not heading.lower().startswith("booking")
            ):
                event_name = heading[:240]
                break

    if event_name is None:
        decoded_subject = clean_text(decode_rfc2047(subject))
        subj_match = _DISTRICT_SUBJECT_EVENT_RE.search(decoded_subject)
        if subj_match:
            candidate = clean_text(subj_match.group("name"))
            if candidate and not _GENERIC_DISTRICT_HEADING_RE.match(candidate):
                event_name = candidate[:240]

    event_type = _infer_event_type(f"{subject}\n{body_text}", explicit_type)
    return {
        "event_name": event_name,
        "venue": venue,
        "seats": seats,
        "screen": screen,
        "event_date": event_date,
        "event_type": event_type,
    }


def categorize_district_items(items: list[BillItem], event_type: str) -> list[BillItem]:
    """Classify District items into event tickets vs F&B add-ons and refine ticket quantities."""
    adjusted: list[BillItem] = []
    for item in items:
        cat = "food_and_beverage" if _FNB_ROW_RE.search(item.name) else event_type
        qty = item.quantity
        unit_price = item.unit_price
        if qty == 1:
            qty_hint = _TICKET_QTY_HINT_RE.search(item.name)
            if qty_hint:
                parsed_qty = int(qty_hint.group("qty"))
                if 1 <= parsed_qty <= 50:
                    qty = parsed_qty
                    unit_price = round_currency(item.line_total / qty)
        adjusted.append(
            item.model_copy(update={"category": cat, "quantity": qty, "unit_price": unit_price})
        )
    return adjusted


def extract_district_labeled_items(
    pairs: list[tuple[str, str]],
    event_type: str,
) -> list[BillItem]:
    """Extract District ticket/pass and F&B items from labeled key-value pairs."""
    labeled_items: list[BillItem] = []
    for label, value in pairs:
        low = label.lower()
        if NON_ITEM_LABEL_RE.search(low) or "convenience" in low or "booking fee" in low:
            continue
        if not (_TICKET_ROW_RE.search(low) or _FNB_ROW_RE.search(low)):
            continue
        amt = parse_inr_amount(value, allow_bare_number=True)
        if amt is None or amt <= 0:
            continue
        qty_match = _TICKET_QTY_HINT_RE.search(f"{label} {value}")
        qty = int(qty_match.group("qty")) if qty_match else 1
        qty = max(1, min(qty, 50))
        cat = "food_and_beverage" if _FNB_ROW_RE.search(low) else event_type
        labeled_items.append(
            BillItem(
                name=clean_text(label)[:240],
                quantity=qty,
                unit_price=round_currency(amt / qty),
                line_total=round_currency(amt),
                category=cat,
            )
        )
    return labeled_items


def _extract_district_items(
    soup: BeautifulSoup,
    html_content: str,
    pairs: list[tuple[str, str]],
    *,
    event_type: str,
    reported_item_total: float | None,
) -> list[BillItem]:
    """Extract ticket/pass and F&B add-on items from tables or labeled ticket rows."""
    table_items = extract_order_items(
        soup,
        html_content,
        default_category=event_type,
        reported_item_total=reported_item_total,
    )
    if table_items:
        return categorize_district_items(table_items, event_type)
    return extract_district_labeled_items(pairs, event_type)


class DistrictEmailParser(BaseEmailParser):
    """HTML email parser for District (by Zomato) movie, event, and dining bookings."""

    service_name: str = ServiceName.DISTRICT.value
    vertical: str = Vertical.EVENTS.value
    parser_version: str = "1.1.0"

    async def can_parse(self, sender: str, subject: str) -> bool:
        """Return True for transactional District booking/ticket confirmation emails."""
        return matches_service_email(
            sender,
            subject,
            exact_senders=_DISTRICT_DEF.known_senders,
            domains=("district.in",),
            receipt_keywords=_DISTRICT_SUBJECT_KEYWORDS,
        )

    async def parse(
        self,
        html_content: str,
        subject: str,
        received_at: datetime,
    ) -> Bill | None:
        """Extract event/venue metadata, tickets, convenience fees, taxes, and total."""
        if not html_content or not html_content.strip():
            return None
        if is_non_receipt_subject(subject):
            return None

        soup = build_soup(html_content)
        lines = extract_text_lines(soup, html_content)
        if not lines:
            return None
        body_text = "\n".join(lines)

        pairs = extract_label_value_pairs(soup, html_content)
        financials = extract_retail_financials(pairs, body_text)
        if financials.total_paid is None:
            return None

        details = _extract_event_details(soup, pairs, body_text, subject)
        event_type = details["event_type"] or "events"
        items = _extract_district_items(
            soup,
            html_content,
            pairs,
            event_type=event_type,
            reported_item_total=financials.reported_item_total,
        )
        if not items and financials.total_paid == 0.0:
            return None

        merchant_name = details["event_name"] or details["venue"] or "District Booking"
        order_ref = extract_order_ref(body_text, _DISTRICT_BOOKING_REF_PATTERNS) or extract_order_ref(
            subject, _DISTRICT_BOOKING_REF_PATTERNS
        )
        order_date, order_date_has_time = extract_datetime_with_precision(
            body_text,
            fallback=received_at,
            label_hints=("booked on", "booking date", "order date", "purchased on", "date"),
        )
        payment_method = extract_payment_method(body_text, pairs)

        ticket_count = sum(
            item.quantity for item in items if item.category != "food_and_beverage"
        )
        metadata = {
            "booking_id": order_ref,
            "event_name": details["event_name"],
            "venue": details["venue"],
            "event_type": event_type,
            "event_date": details["event_date"],
            "seats": details["seats"],
            "screen": details["screen"],
            "ticket_count": ticket_count if ticket_count > 0 else None,
            "inclusive_tax_breakup": financials.inclusive_tax_breakup,
            "order_date_has_time": order_date_has_time,
        }

        return self.build_bill(
            merchant_name=merchant_name,
            order_date=order_date,
            total_paid=financials.total_paid,
            order_ref=order_ref,
            items=items,
            charges=financials.charges,
            discounts=financials.discounts,
            payment_method=payment_method,
            metadata=metadata,
        )
