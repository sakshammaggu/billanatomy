"""Blinkit HTML email receipt parser (Quick Commerce vertical — Wave 1)."""

from __future__ import annotations

from datetime import datetime
import re

from app.models.bill import Bill
from app.models.catalog import SERVICE_CATALOG
from app.models.enums import ServiceName, Vertical
from app.parsers.base import (
    DEFAULT_RECEIPT_SUBJECT_KEYWORDS,
    BaseEmailParser,
    build_soup,
    clean_text,
    extract_datetime_from_text,
    extract_label_value_pairs,
    extract_order_items,
    extract_order_ref,
    extract_payment_method,
    extract_retail_financials,
    extract_text_lines,
    is_non_receipt_subject,
    matches_service_email,
)

_BLINKIT_DEF = SERVICE_CATALOG[ServiceName.BLINKIT]
_BLINKIT_SUBJECT_KEYWORDS = DEFAULT_RECEIPT_SUBJECT_KEYWORDS + ("blinkit", "groceries", "delivery")

_BLINKIT_ORDER_REF_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bblinkit\s+order\s*(?:id|no\.?|#)\s*[:\-]?\s*#?([A-Z0-9][A-Z0-9\-]{3,36})\b", re.IGNORECASE),
    re.compile(r"\border\s*(?:id|no\.?|number|#)\s*[:\-]?\s*#?([A-Z0-9][A-Z0-9\-]{3,36})\b", re.IGNORECASE),
    re.compile(r"\btax\s+invoice\s*(?:no\.?|number|id|#)\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-/]{3,36})\b", re.IGNORECASE),
)


def _extract_store_name(pairs: list[tuple[str, str]]) -> str:
    """Resolve the Blinkit dark store or seller name when present in receipt metadata."""
    for label, value in pairs:
        low = label.lower()
        if any(k in low for k in ("dark store", "store name", "fulfilled by", "delivered from", "seller")):
            cleaned = clean_text(value)
            if cleaned:
                if "blinkit" in cleaned.lower():
                    return cleaned[:240]
                return f"Blinkit - {cleaned}"[:240]
    return "Blinkit"


class BlinkitEmailParser(BaseEmailParser):
    """HTML email parser for Blinkit quick-commerce order confirmations and invoices."""

    service_name: str = ServiceName.BLINKIT.value
    vertical: str = Vertical.QUICK_COMMERCE.value
    parser_version: str = "1.0.0"

    async def can_parse(self, sender: str, subject: str) -> bool:
        """Return True for Blinkit transactional receipt/invoice emails."""
        return matches_service_email(
            sender,
            subject,
            exact_senders=_BLINKIT_DEF.known_senders,
            domains=("blinkit.com",),
            receipt_keywords=_BLINKIT_SUBJECT_KEYWORDS,
        )

    async def parse(
        self,
        html_content: str,
        subject: str,
        received_at: datetime,
    ) -> Bill | None:
        """Extract grocery items, handling/delivery/small-cart fees, discounts, and total."""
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
            default_category="groceries",
            reported_item_total=financials.reported_item_total,
        )
        if not items and financials.total_paid == 0.0:
            return None

        merchant_name = _extract_store_name(pairs)
        order_ref = extract_order_ref(body_text, _BLINKIT_ORDER_REF_PATTERNS) or extract_order_ref(
            subject, _BLINKIT_ORDER_REF_PATTERNS
        )
        order_date = extract_datetime_from_text(
            body_text,
            fallback=received_at,
            label_hints=("order date", "ordered on", "invoice date", "delivered on", "date"),
        )
        payment_method = extract_payment_method(body_text, pairs)

        delivery_address: str | None = None
        for label, value in pairs:
            low = label.lower()
            if "delivered to" in low or "delivery address" in low:
                delivery_address = clean_text(value)[:240]
                break

        metadata = {
            "store_name": merchant_name if merchant_name != "Blinkit" else None,
            "delivery_address": delivery_address,
            "item_total_reported": financials.reported_item_total,
            "mrp_savings": financials.savings_callout,
            "inclusive_tax_breakup": financials.inclusive_tax_breakup,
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
