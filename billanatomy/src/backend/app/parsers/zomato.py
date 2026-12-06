"""Zomato HTML email receipt parser (Food vertical — Wave 1)."""

from __future__ import annotations

from datetime import datetime
import re

from bs4 import BeautifulSoup

from app.models.bill import Bill
from app.models.catalog import SERVICE_CATALOG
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
    visible_text,
)

_ZOMATO_DEF = SERVICE_CATALOG[ServiceName.ZOMATO]
_ZOMATO_SUBJECT_KEYWORDS = DEFAULT_RECEIPT_SUBJECT_KEYWORDS + ("zomato", "food")

_ZOMATO_ORDER_REF_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bzomato\s+order\s*(?:id|no\.?|#)\s*[:\-]?\s*#?([A-Z0-9][A-Z0-9\-]{3,36})\b", re.IGNORECASE),
    re.compile(r"\border\s*(?:id|no\.?|number|#)\s*[:\-]?\s*#?([A-Z0-9][A-Z0-9\-]{3,36})\b", re.IGNORECASE),
)
_ZOMATO_SUBJECT_RESTAURANT_RE = re.compile(
    r"\b(?:order|receipt|invoice|summary)\s+(?:from|at)\s+(?P<name>.+?)(?:\s+has\s+been|\s+is\s+|\s+#\S+|\s*\|\s*|\s*$)",
    re.IGNORECASE,
)
_ZOMATO_BODY_RESTAURANT_RE = re.compile(
    r"(?:\b(?:ordered\s+from|order\s+from)\s*[:\-]?\s*|\brestaurant(?:\s+name)?\s*[:\-]\s*)(?P<name>[^\n|]{2,100})",
    re.IGNORECASE,
)
_GENERIC_HEADING_RE = re.compile(
    r"^(?:zomato|order\s+(?:summary|delivered|confirmed|details|receipt)|tax\s+invoice|bill\s+details|your\s+order|receipt)$",
    re.IGNORECASE,
)


def _extract_restaurant_name(
    soup: BeautifulSoup,
    pairs: list[tuple[str, str]],
    lines: list[str],
    subject: str,
) -> str:
    """Resolve the restaurant/merchant name from Zomato receipt HTML or subject."""
    for label, value in pairs:
        low = label.lower()
        if low in {"ordered from", "order from", "restaurant", "restaurant name", "outlet"}:
            cleaned = clean_text(value)
            if cleaned and not _GENERIC_HEADING_RE.match(cleaned) and not NON_ITEM_LABEL_RE.search(cleaned):
                return cleaned[:240]

    for line in lines[:25]:
        body_match = _ZOMATO_BODY_RESTAURANT_RE.search(line)
        if body_match:
            candidate = clean_text(body_match.group("name"))
            if (
                candidate
                and not _GENERIC_HEADING_RE.match(candidate)
                and not NON_ITEM_LABEL_RE.search(candidate)
            ):
                return candidate[:240]

    for tag in soup.find_all(["h1", "h2", "h3"]):
        heading = visible_text(tag)
        if (
            heading
            and 2 <= len(heading) <= 90
            and not _GENERIC_HEADING_RE.match(heading)
            and not NON_ITEM_LABEL_RE.search(heading)
            and "₹" not in heading
            and not heading.lower().startswith("order id")
        ):
            return heading[:240]

    decoded_subject = clean_text(decode_rfc2047(subject))
    subj_match = _ZOMATO_SUBJECT_RESTAURANT_RE.search(decoded_subject)
    if subj_match:
        candidate = clean_text(subj_match.group("name"))
        if candidate and not _GENERIC_HEADING_RE.match(candidate):
            return candidate[:240]

    return "Zomato Order"


class ZomatoEmailParser(BaseEmailParser):
    """HTML email parser for Zomato food delivery orders and invoices."""

    service_name: str = ServiceName.ZOMATO.value
    vertical: str = Vertical.FOOD.value
    parser_version: str = "1.1.0"

    async def can_parse(self, sender: str, subject: str) -> bool:
        """Return True for transactional Zomato order receipts while skipping promos/OTPs."""
        return matches_service_email(
            sender,
            subject,
            exact_senders=_ZOMATO_DEF.known_senders,
            domains=("zomato.com",),
            receipt_keywords=_ZOMATO_SUBJECT_KEYWORDS,
        )

    async def parse(
        self,
        html_content: str,
        subject: str,
        received_at: datetime,
    ) -> Bill | None:
        """Extract restaurant, items, fees, taxes, discounts, and total from a Zomato email."""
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

        items = extract_order_items(
            soup,
            html_content,
            default_category="food",
            reported_item_total=financials.reported_item_total,
        )
        if not items and financials.total_paid == 0.0:
            return None

        merchant_name = _extract_restaurant_name(soup, pairs, lines, subject)
        order_ref = extract_order_ref(body_text, _ZOMATO_ORDER_REF_PATTERNS) or extract_order_ref(
            decode_rfc2047(subject), _ZOMATO_ORDER_REF_PATTERNS
        )
        order_date, order_date_has_time = extract_datetime_with_precision(
            body_text,
            fallback=received_at,
            label_hints=("ordered on", "order time", "order date", "delivered on", "date"),
        )
        payment_method = extract_payment_method(body_text, pairs)

        restaurant_address: str | None = None
        delivery_address: str | None = None
        for label, value in pairs:
            low = label.lower()
            if "restaurant address" in low or "outlet address" in low:
                restaurant_address = clean_text(value)[:240]
            elif "delivered to" in low or "delivery address" in low:
                delivery_address = clean_text(value)[:240]

        metadata = {
            "restaurant_address": restaurant_address,
            "delivery_address": delivery_address,
            "item_total_reported": financials.reported_item_total,
            "savings_callout": financials.savings_callout,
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
