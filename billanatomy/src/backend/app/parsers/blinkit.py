"""Blinkit HTML email receipt parser & invoice link extractor (Quick Commerce — Wave 1)."""

from __future__ import annotations

from datetime import datetime
from html import unescape
import re
from urllib.parse import urlsplit

from app.models.bill import Bill
from app.models.catalog import SERVICE_CATALOG
from app.models.enums import ServiceName, Vertical
from app.parsers.base import (
    DEFAULT_RECEIPT_SUBJECT_KEYWORDS,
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
    extract_sender_email,
    extract_text_lines,
    is_non_receipt_subject,
    looks_like_html,
    matches_service_email,
    visible_text,
)

_BLINKIT_DEF = SERVICE_CATALOG[ServiceName.BLINKIT]
_BLINKIT_SUBJECT_KEYWORDS = DEFAULT_RECEIPT_SUBJECT_KEYWORDS + (
    "blinkit",
    "groceries",
    "delivery",
    "e-bill",
    "ebill",
)

_BLINKIT_ORDER_REF_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bblinkit\s+order\s*(?:id|no\.?|#)\s*[:\-]?\s*#?([A-Z0-9][A-Z0-9\-]{3,36})\b", re.IGNORECASE),
    re.compile(r"\border\s*(?:id|no\.?|number|#)\s*[:\-]?\s*#?([A-Z0-9][A-Z0-9\-]{3,36})\b", re.IGNORECASE),
    re.compile(r"\bretailforwardorder[_\-\s]*([A-Z0-9]{4,36})\b", re.IGNORECASE),
    re.compile(r"\btax\s+invoice\s*(?:no\.?|number|id|#)\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-/]{3,36})\b", re.IGNORECASE),
)

_BLINKIT_SUBJECT_BRAND_RE = re.compile(r"\bblinkit\b", re.IGNORECASE)
_BLINKIT_SUBJECT_DOC_RE = re.compile(
    r"(?:\binvoice\b|tax[\s_-]*invoice|\breceipt\b|\be-?bill\b|retailforwardorder|merged[\._\s-]*pdf|\.pdf\b|\border\b|\bsummary\b)",
    re.IGNORECASE,
)
_BLINKIT_THIRD_PARTY_PAYMENT_SUBJECT_RE = re.compile(
    r"(?:\bpayment\s+of\b|\bpaid\s+to\s+blinkit\b|\bwas\s+successful\b|\bhiring\b|\binternships?\b|\bposted\s+internships?\b)",
    re.IGNORECASE,
)
_BLINKIT_NON_ORDER_SENDERS = (
    "amazonpay.in",
    "paytm.com",
    "phonepe.com",
    "internshala.com",
    "linkedin.com",
    "icicibank.com",
    "icicisecurities.com",
    "hdfcbank.net",
    "hdfcbank.com",
    "sbi.co.in",
    "axisbank.com",
)


def is_blinkit_subject_receipt(
    sender: str,
    subject: str,
    *,
    has_pdf: bool = False,
) -> bool:
    """Match forwarded or user-sent Blinkit order/invoice subject emails while blocking third-party alerts."""
    decoded = clean_text(decode_rfc2047(subject))
    if not decoded or not _BLINKIT_SUBJECT_BRAND_RE.search(decoded):
        return False
    if is_non_receipt_subject(decoded):
        return False
    if _BLINKIT_THIRD_PARTY_PAYMENT_SUBJECT_RE.search(decoded):
        return False

    sender_email = extract_sender_email(sender)
    if sender_email and "@" in sender_email:
        domain = sender_email.rsplit("@", 1)[1].strip().lower()
        if any(domain == blocked or domain.endswith(f".{blocked}") for blocked in _BLINKIT_NON_ORDER_SENDERS):
            return False

    return has_pdf or bool(_BLINKIT_SUBJECT_DOC_RE.search(decoded))

_STRONG_INVOICE_LINK_TEXT_RE = re.compile(
    r"\b(?:download\s+(?:tax\s+)?invoice|tax\s+invoice|view\s+(?:tax\s+)?invoice|get\s+invoice|download\s+pdf|invoice\s+pdf|download\s+bill|view\s+bill|e-?invoice)\b",
    re.IGNORECASE,
)
_INVOICE_LINK_TEXT_RE = re.compile(
    r"\b(?:invoice|receipt|e-?bill|pdf|bill\s+summary)\b",
    re.IGNORECASE,
)
_WEAK_DOWNLOAD_CONTEXT_RE = re.compile(
    r"\b(?:download|view\s+order|order\s+details|get\s+bill|click\s+here)\b",
    re.IGNORECASE,
)
_INVOICE_URL_HINT_RE = re.compile(
    r"(?:\.pdf\b|invoice|tax[-_]?invoice|e-?bill|receipt|download[-_]?bill)",
    re.IGNORECASE,
)
_EXCLUDED_LINK_RE = re.compile(
    r"(?:unsubscribe|opt[\s_-]*out|preferences|privacy|terms|conditions|facebook\.com|instagram\.com|twitter\.com|x\.com|linkedin\.com|youtube\.com|play\.google\.com|apps\.apple\.com|mailto:|tel:|javascript:)",
    re.IGNORECASE,
)
_EXCLUDED_ANCHOR_TEXT_RE = re.compile(
    r"\b(?:unsubscribe|privacy\s+policy|terms\s+(?:of|&)|help\s+center|contact\s+us|rate\s+your|feedback|refer\s*(?:&|and)\s*earn|track\s+(?:your\s+)?order)\b",
    re.IGNORECASE,
)
_TRUSTED_BLINKIT_LINK_HOST_RE = re.compile(
    r"(?:^|\.)(?:blinkit\.com|grofers\.com|blinkcommerce\.com|amazonaws\.com|cloudfront\.net|googleapis\.com|sendgrid\.net|mailgun\.org|mandrillapp\.com|clevertap\w*\.\w+|moengage\w*\.\w+|webengage\w*\.\w+)$",
    re.IGNORECASE,
)
_PLAIN_URL_RE = re.compile(r"https?://[^\s<>\"'\]\)]+", re.IGNORECASE)


def extract_blinkit_invoice_links(
    html_content: str | None,
    text_content: str | None = None,
    *,
    max_links: int = 5,
) -> list[str]:
    """Extract and rank candidate Blinkit invoice/PDF URLs from email HTML or plain text."""
    if max_links < 1:
        return []

    scored_urls: dict[str, tuple[int, int]] = {}
    order_counter = 0

    def _record_candidate(raw_url: str, score: int) -> None:
        nonlocal order_counter
        cleaned = unescape(raw_url).strip().rstrip(".,;)>]\"'")
        if not cleaned or score < 5:
            return
        parsed = urlsplit(cleaned)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
            return
        existing = scored_urls.get(cleaned)
        if existing is None:
            scored_urls[cleaned] = (score, order_counter)
            order_counter += 1
        elif score > existing[0]:
            scored_urls[cleaned] = (score, existing[1])

    if html_content and html_content.strip() and looks_like_html(html_content):
        soup = build_soup(html_content)
        for anchor in soup.find_all("a", href=True):
            href = unescape(str(anchor.get("href") or "")).strip()
            if not href:
                continue
            parsed = urlsplit(href)
            if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
                continue

            anchor_text = visible_text(anchor, skip_strikethrough=False)
            title_attr = clean_text(str(anchor.get("title") or ""))
            aria_attr = clean_text(str(anchor.get("aria-label") or ""))
            img_alts = " ".join(
                clean_text(str(img.get("alt") or ""))
                for img in anchor.find_all("img")
                if img.get("alt")
            )
            link_label = clean_text(" ".join(p for p in (anchor_text, title_attr, aria_attr, img_alts) if p))

            if _EXCLUDED_ANCHOR_TEXT_RE.search(link_label):
                continue
            if _EXCLUDED_LINK_RE.search(href) and not (
                _STRONG_INVOICE_LINK_TEXT_RE.search(link_label)
                or _INVOICE_LINK_TEXT_RE.search(link_label)
            ):
                continue

            parent = anchor.find_parent(["p", "td", "div", "li"])
            parent_text = visible_text(parent, skip_strikethrough=False)[:220] if parent else ""
            host = (parsed.hostname or "").lower()
            url_lower = href.lower()

            score = 0
            if _STRONG_INVOICE_LINK_TEXT_RE.search(link_label):
                score += 12
            elif _INVOICE_LINK_TEXT_RE.search(link_label):
                score += 8

            if _INVOICE_URL_HINT_RE.search(url_lower):
                score += 8
            if re.search(r"\.pdf(?:\?|$)", url_lower):
                score += 4

            if _STRONG_INVOICE_LINK_TEXT_RE.search(parent_text) or _INVOICE_LINK_TEXT_RE.search(parent_text):
                score += 5

            is_trusted_host = bool(
                _TRUSTED_BLINKIT_LINK_HOST_RE.search(host)
                or host.startswith(("trk.", "click.", "links.", "email."))
            )
            if is_trusted_host:
                score += 3

            if _WEAK_DOWNLOAD_CONTEXT_RE.search(link_label) and (is_trusted_host or _INVOICE_URL_HINT_RE.search(url_lower)):
                score += 3

            _record_candidate(href, score)

    for source_text in (text_content, html_content if (html_content and not looks_like_html(html_content)) else None):
        if not source_text or not source_text.strip():
            continue
        for line in source_text.splitlines():
            cleaned_line = clean_text(line)
            if not cleaned_line:
                continue
            for match in _PLAIN_URL_RE.finditer(cleaned_line):
                raw_url = match.group(0).rstrip(".,;)>]\"'")
                parsed = urlsplit(raw_url)
                host = (parsed.hostname or "").lower()
                if _EXCLUDED_LINK_RE.search(raw_url) and not _INVOICE_URL_HINT_RE.search(raw_url):
                    continue
                score = 0
                if _INVOICE_URL_HINT_RE.search(raw_url):
                    score += 8
                if _STRONG_INVOICE_LINK_TEXT_RE.search(cleaned_line):
                    score += 10
                elif _INVOICE_LINK_TEXT_RE.search(cleaned_line):
                    score += 6
                if _TRUSTED_BLINKIT_LINK_HOST_RE.search(host):
                    score += 3
                _record_candidate(raw_url, score)

    ordered = sorted(
        scored_urls.items(),
        key=lambda item: (-item[1][0], item[1][1]),
    )
    return [url for url, _ in ordered[:max_links]]


def _extract_store_name(pairs: list[tuple[str, str]]) -> str:
    """Resolve the Blinkit dark store or seller name when present in receipt metadata."""
    fallback_seller: str | None = None
    for label, value in pairs:
        low = label.lower()
        cleaned = clean_text(value)
        if not cleaned:
            continue
        if any(k in low for k in ("dark store", "store name", "fulfilled by", "delivered from")):
            if "blinkit" in cleaned.lower():
                return cleaned[:240]
            return f"Blinkit - {cleaned}"[:240]
        if any(k in low for k in ("seller", "sold by")) and fallback_seller is None:
            if "blink commerce" not in cleaned.lower():
                fallback_seller = (
                    cleaned[:240]
                    if "blinkit" in cleaned.lower()
                    else f"Blinkit - {cleaned}"[:240]
                )
    return fallback_seller or "Blinkit"


class BlinkitEmailParser(BaseEmailParser):
    """HTML email parser for Blinkit quick-commerce order confirmations and invoices."""

    service_name: str = ServiceName.BLINKIT.value
    vertical: str = Vertical.QUICK_COMMERCE.value
    parser_version: str = "1.1.0"

    async def can_parse(self, sender: str, subject: str) -> bool:
        """Return True for Blinkit transactional receipt/invoice emails or forwarded Blinkit invoice subjects."""
        if matches_service_email(
            sender,
            subject,
            exact_senders=_BLINKIT_DEF.known_senders,
            domains=("blinkit.com", "grofers.com", "blinkcommerce.com"),
            receipt_keywords=_BLINKIT_SUBJECT_KEYWORDS,
        ):
            return True
        return is_blinkit_subject_receipt(sender, subject)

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
        order_date, order_date_has_time = extract_datetime_with_precision(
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
