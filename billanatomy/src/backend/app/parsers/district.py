"""District (by Zomato) HTML email receipt parser (Events vertical — Wave 1)."""

from __future__ import annotations

from datetime import datetime
import re
from typing import Iterable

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
_DISTRICT_ORDER_ID_RE = re.compile(
    r"\border\s*(?:id|no\.?|number|#)\s*[:\-]?(?:\s*\n|\s)*#?(\d{6,20})\b",
    re.IGNORECASE,
)
_DISTRICT_MULTILINE_HEADER_ORDER_ID_RE = re.compile(
    r"\bORDER\s+ID\b[^\n]*\n\s*(\d{8,20})\b",
    re.IGNORECASE,
)
_DISTRICT_FILENAME_ORDER_ID_RE = re.compile(
    r"(?:bill[-_\s]?summary[-_\s]?|order[-_\s]+)(\d{8,20})\b",
    re.IGNORECASE,
)
_DISTRICT_BOOKING_ID_ONLY_RE = re.compile(
    r"\bbooking\s*(?:id|no\.?|number|code|#)\s*[:\-]?\s*#?([A-Z0-9][A-Z0-9\-]{3,36})\b",
    re.IGNORECASE,
)
_DISTRICT_SUBJECT_EVENT_RE = re.compile(
    r"\b(?:tickets?|booking(?:\s+confirmed|\s+confirmation)?|passes?)\s+(?:for|at)\s+(?P<name>.+?)"
    r"(?:\s+(?:is|are|has\s+been)\s+confirmed\b|\s+confirmed\b|\s+on\s+|\s+at\s+|\s*\|\s*|\s*$)",
    re.IGNORECASE,
)
_TRAILING_CONFIRMED_RE = re.compile(
    r"\s+(?:(?:is|are|has\s+been)\s+confirmed|confirmed)$",
    re.IGNORECASE,
)
_MOVIE_CERT_FORMAT_RE = re.compile(
    r"^\s*\([UA/+\d]{1,5}\)\s*(?:\||$)|^\s*(?:U|UA|A|S)\s*\|\s*(?:Hindi|English|Tamil|Telugu|Kannada|Malayalam|Bengali|Marathi)",
    re.IGNORECASE,
)
_DISTRICT_ITEM_SKIP_RE = re.compile(
    r"^(?:payment(?:\s+(?:details|method|mode))?|transaction\s*id)$|"
    r"\b(?:samsung|google|amazon)\s*pay(?:\s+upi)?|\b(?:gpay|phonepe|paytm|bhim\s+upi|upi)\b",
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


def extract_district_identifiers(
    text: str,
    subject: str = "",
    filenames: Iterable[str] = (),
) -> tuple[str | None, str | None]:
    """Return ``(district_order_id, booking_id)`` from District body, subject, and PDF names."""
    district_order_id: str | None = None
    booking_id: str | None = None

    for candidate_src in (text, subject):
        if not candidate_src:
            continue
        if district_order_id is None:
            m = _DISTRICT_ORDER_ID_RE.search(candidate_src) or _DISTRICT_MULTILINE_HEADER_ORDER_ID_RE.search(candidate_src)
            if m:
                district_order_id = m.group(1).strip()
        if booking_id is None:
            bm = _DISTRICT_BOOKING_ID_ONLY_RE.search(clean_text(candidate_src))
            if bm:
                val = bm.group(1).strip(" .,:;#-")
                if val.lower() not in {"id", "no", "number", "date", "confirmed", "details"}:
                    booking_id = val

    if district_order_id is None:
        for fname in filenames:
            if not fname:
                continue
            fm = _DISTRICT_FILENAME_ORDER_ID_RE.search(fname)
            if fm:
                district_order_id = fm.group(1).strip()
                break

    return district_order_id, booking_id


def _clean_event_title(raw: str | None) -> str | None:
    """Strip confirmation phrasing and movie certification noise from event titles."""
    if not raw:
        return None
    cleaned = clean_text(raw)
    cleaned = _TRAILING_CONFIRMED_RE.sub("", cleaned).strip(" -|:,.")
    cleaned = re.sub(r"\s*\([UA/+\d]{1,5}\s*(?:·|\||\?).*$", "", cleaned).strip()
    if not cleaned or _GENERIC_DISTRICT_HEADING_RE.match(cleaned):
        return None
    return cleaned[:240]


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
            event_name = event_name or _clean_event_title(cleaned_val)
        elif low in {"venue", "cinema", "theatre", "theater", "location", "restaurant", "cinema name", "movie theatre"}:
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
        lines = [clean_text(ln) for ln in body_text.splitlines() if clean_text(ln)]
        for idx, line in enumerate(lines):
            if line.lower().startswith("movie & showtime") and idx + 1 < len(lines):
                cand = _clean_event_title(lines[idx + 1])
                if cand:
                    event_name = cand
                    break
            if idx > 0 and _MOVIE_CERT_FORMAT_RE.match(line):
                prev = _clean_event_title(lines[idx - 1])
                if prev and not prev.lower().startswith(("order id", "booking", "scan this")):
                    event_name = prev
                    break

    # Extract whitespace-separated or stacked two-line District metadata rows
    lines_clean = [clean_text(raw_line) for raw_line in body_text.splitlines() if clean_text(raw_line)]
    for idx, cleaned_line in enumerate(lines_clean):
        low_ln = cleaned_line.lower().rstrip(": ")
        next_ln = lines_clean[idx + 1] if idx + 1 < len(lines_clean) else None
        if venue is None:
            if low_ln in {"theatre", "theater", "cinema", "venue", "movie theatre"} and next_ln:
                venue = next_ln[:240]
            else:
                m_venue = re.match(
                    r"^(?:cinema|movie\s+theatre|theatre|theater|venue)(?:\s+name(?:\s*(?:&|and)\s*address)?)?\s*[:\-]+\s*(.{3,200})$|"
                    r"^(?:theatre|theater|venue)\s+(.{3,200})$",
                    cleaned_line,
                    re.IGNORECASE,
                )
                cand_v = (m_venue.group(1) or m_venue.group(2)) if m_venue else None
                if cand_v and cand_v.strip().lower() not in {"&", "name", "location", "name & address"}:
                    venue = cand_v.strip()[:240]
        if screen is None:
            if low_ln in {"screen", "audi"} and next_ln:
                screen = next_ln[:120]
            else:
                m_screen = re.match(r"^screen\s*[:\-]?\s+(.{2,100})$|^audi\s*[:\-]+\s*(.{2,100})$", cleaned_line, re.IGNORECASE)
                cand_s = (m_screen.group(1) or m_screen.group(2)) if m_screen else None
                if cand_s:
                    screen = cand_s.strip()[:120]
        if seats is None:
            if low_ln in {"seat", "seats"} and next_ln:
                seats = next_ln[:120]
            else:
                m_seats = re.match(r"^seats?\s*[:\-]?\s+(.{1,100})$", cleaned_line, re.IGNORECASE)
                if m_seats:
                    seats = m_seats.group(1).strip()[:120]
        if event_date is None:
            if low_ln in {"date & time", "showtime", "show time", "show date"} and next_ln:
                event_date = next_ln[:120]
            else:
                m_dt = re.match(r"^(?:date\s*&\s*time|showtime|show\s*date)\s*[:\-]?\s+(.{6,100})$", cleaned_line, re.IGNORECASE)
                if m_dt:
                    event_date = m_dt.group(1).strip()[:120]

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
                event_name = _clean_event_title(heading)
                if event_name:
                    break

    if event_name is None:
        decoded_subject = clean_text(decode_rfc2047(subject))
        subj_match = _DISTRICT_SUBJECT_EVENT_RE.search(decoded_subject)
        if subj_match:
            event_name = _clean_event_title(subj_match.group("name"))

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
        extra_skip_re=_DISTRICT_ITEM_SKIP_RE,
    )
    if table_items:
        categorized = categorize_district_items(table_items, event_type)
        # Drop bare "Tickets" section-subtotal row when specific ticket rows equal its amount
        bare_tickets = [i for i in categorized if i.name.strip().lower() in {"ticket", "tickets"}]
        specific_tickets = [
            i
            for i in categorized
            if i.name.strip().lower() not in {"ticket", "tickets"} and i.category == event_type
        ]
        if bare_tickets and specific_tickets:
            bare_sum = round_currency(sum(i.line_total for i in bare_tickets))
            specific_sum = round_currency(sum(i.line_total for i in specific_tickets))
            if abs(bare_sum - specific_sum) <= 1.0:
                categorized = [
                    i for i in categorized if i.name.strip().lower() not in {"ticket", "tickets"}
                ]
        return categorized
    return extract_district_labeled_items(pairs, event_type)


class DistrictEmailParser(BaseEmailParser):
    """HTML email parser for District (by Zomato) movie, event, and dining bookings."""

    service_name: str = ServiceName.DISTRICT.value
    vertical: str = Vertical.EVENTS.value
    parser_version: str = "1.2.0"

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
        district_order_id, booking_id = extract_district_identifiers(
            body_text, decode_rfc2047(subject)
        )
        order_ref = (
            booking_id
            or extract_order_ref(body_text, _DISTRICT_BOOKING_REF_PATTERNS)
            or extract_order_ref(subject, _DISTRICT_BOOKING_REF_PATTERNS)
            or district_order_id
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
            "booking_id": booking_id or order_ref,
            "district_order_id": district_order_id,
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
