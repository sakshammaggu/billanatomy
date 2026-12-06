"""Base email parser interface and shared HTML/currency/date extraction utilities."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.header import decode_header
from email.utils import parseaddr
import re
from typing import Any, Iterable

from bs4 import BeautifulSoup, Comment, NavigableString, Tag
from dateutil import parser as dateutil_parser

from app.models.bill import Bill, BillCharges, BillDiscounts, BillItem
from app.models.common import ensure_utc, round_currency
from app.models.enums import DetailLevel, SourceType

DEFAULT_VALIDATION_TOLERANCE = 1.0
_IST_TIMEZONE = timezone(timedelta(hours=5, minutes=30))

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200d\ufeff]")
_WHITESPACE_RE = re.compile(r"\s+")
_HTML_TAG_RE = re.compile(r"<(?:html|body|table|tr|td|div|p|span|br|h[1-6]|ul|li)\b", re.IGNORECASE)
_HIDDEN_STYLE_RE = re.compile(
    r"(?:display\s*:\s*none|visibility\s*:\s*hidden|mso-hide\s*:\s*all|font-size\s*:\s*0(?:px|pt|em|%)?(?:\s*;|\s*$))",
    re.IGNORECASE,
)
_STRIKETHROUGH_STYLE_RE = re.compile(r"text-decoration[^;]*line-through", re.IGNORECASE)

# Explicit INR currency expressions: ₹1,234.50, -₹50, (₹ 49.00), Rs. 299/-, INR 1,099
_CURRENCY_AMOUNT_RE = re.compile(
    r"(?P<open_paren>\(\s*)?"
    r"(?P<sign_before>[-−+])?\s*"
    r"(?:₹|rs\.?|inr)\s*"
    r"(?P<sign_after>[-−+])?\s*"
    r"(?P<digits>\d{1,3}(?:,\d{2,3})+|\d+)"
    r"(?P<decimal>\.\d{1,2})?"
    r"(?:\s*/-)?"
    r"(?P<close_paren>\s*\))?",
    re.IGNORECASE,
)

# Bare numbers accepted only in numeric/price table cells where currency prefix was omitted
_BARE_AMOUNT_RE = re.compile(
    r"^\s*(?P<open_paren>\()?\s*(?P<sign>[-−+])?\s*(?P<digits>\d{1,3}(?:,\d{2,3})+|\d{1,5})(?P<decimal>\.\d{1,2})?\s*(?:/-)?\s*(?P<close_paren>\))?\s*$"
)
_FREE_WORD_RE = re.compile(r"\bfree\b", re.IGNORECASE)

_LEADING_QTY_RE = re.compile(r"^\s*(?P<qty>\d{1,3})\s*[x×]\s*(?P<name>.+?)\s*$", re.IGNORECASE)
_TRAILING_QTY_RE = re.compile(r"^\s*(?P<name>.+?)\s*[x×]\s*(?P<qty>\d{1,3})\s*$", re.IGNORECASE)
_PAREN_QTY_RE = re.compile(
    r"^\s*(?P<name>.+?)\s*\(\s*(?:qty\s*[:\-]?\s*)?(?P<qty>\d{1,2})\s*\)\s*$",
    re.IGNORECASE,
)
_UNIT_SUFFIX_RE = re.compile(
    r"^(?:g|gm|gms|kg|ml|l|ltr|litre|litres|pc|pcs|pack|packs|unit|units|tab|tabs|caps|cm|mm|inch|gb|mb|w|mah)\b",
    re.IGNORECASE,
)

_NON_RECEIPT_HARD_RE = re.compile(
    r"(?:\b(?:"
    r"otp|one[\s-]*time\s+password|verification\s+code|verify\s+your\s+(?:email|account|phone)|"
    r"reset\s+(?:your\s+)?password|password\s+reset|login\s+(?:code|alert)"
    r")\b|\b(?:order|booking|trip|ride)\b.{0,24}\b(?:cancelled|canceled)\b)",
    re.IGNORECASE,
)
_PROMO_SUBJECT_RE = re.compile(
    r"\b(?:"
    r"flat\s+\d+%|up\s*to\s+\d+%\s+off|cravings|limited[\s-]*time|"
    r"exclusive\s+offer|unlock\s+offers?|refer\s*(?:&|and)\s*earn|"
    r"membership\s+offer|subscribe\s+now|weekend\s+deal|flash\s+sale"
    r")\b",
    re.IGNORECASE,
)
_FEEDBACK_SUBJECT_RE = re.compile(
    r"\b(?:how\s+was\s+your|rate\s+your|review\s+your|share\s+your\s+feedback)\b",
    re.IGNORECASE,
)
_STRONG_RECEIPT_SUBJECT_RE = re.compile(
    r"\b(?:receipt|invoice|tax\s+invoice|bill|order\s+summary|trip\s+summary|booking\s+confirmed|booking\s+confirmation|ticket\s+confirmation|delivered)\b",
    re.IGNORECASE,
)

_DATE_CANDIDATE_PATTERNS: tuple[tuple[re.Pattern[str], bool], ...] = (
    # ISO 8601: 2026-12-01 20:42:00 or 2026-12-01T20:42:00+05:30
    (
        re.compile(
            r"\b\d{4}-\d{2}-\d{2}(?:[T\s]\d{1,2}:\d{2}(?::\d{2})?(?:\s*(?:AM|PM))?(?:\s*(?:IST|UTC|Z|[+-]\d{2}:?\d{2}))?)?\b",
            re.IGNORECASE,
        ),
        False,
    ),
    # 01 Dec 2026, 08:42 PM IST or 1 December 2026 at 8:42 PM
    (
        re.compile(
            r"\b\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*[\s,]+\d{4}(?:[\s,]*(?:at\s+)?\d{1,2}:\d{2}(?::\d{2})?(?:\s*(?:AM|PM))?(?:\s*(?:IST|UTC|[+-]\d{2}:?\d{2}))?)?\b",
            re.IGNORECASE,
        ),
        True,
    ),
    # Dec 01, 2026 08:42 PM or December 1, 2026 at 8:42 PM
    (
        re.compile(
            r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4}(?:[\s,]*(?:at\s+)?\d{1,2}:\d{2}(?::\d{2})?(?:\s*(?:AM|PM))?(?:\s*(?:IST|UTC|[+-]\d{2}:?\d{2}))?)?\b",
            re.IGNORECASE,
        ),
        False,
    ),
    # 01/12/2026 20:42 or 01-12-2026, 08:42 PM (Indian DD/MM/YYYY)
    (
        re.compile(
            r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}(?:[\s,]*(?:at\s+)?\d{1,2}:\d{2}(?::\d{2})?(?:\s*(?:AM|PM))?(?:\s*(?:IST|UTC))?)?\b",
            re.IGNORECASE,
        ),
        True,
    ),
)

_DATE_CLEAN_AT_RE = re.compile(r"\s+at\s+", re.IGNORECASE)
_IST_SUFFIX_RE = re.compile(r"\bIST\b", re.IGNORECASE)
_COLON_PAIR_RE = re.compile(r"^\s*(?P<label>[^:\n]{2,80}?)\s*:\s*(?P<value>.+?)\s*$")
_SPACED_CURRENCY_PAIR_RE = re.compile(
    r"^\s*(?P<label>.+?)\s+(?P<value>(?:\(\s*)?[-−+]?\s*(?:₹|rs\.?|inr)\s*[-−+]?\s*[\d,]+(?:\.\d{1,2})?(?:\s*/-)?(?:\s*\))?|FREE)\s*$",
    re.IGNORECASE,
)

DEFAULT_RECEIPT_SUBJECT_KEYWORDS: tuple[str, ...] = (
    "order",
    "receipt",
    "invoice",
    "bill",
    "trip",
    "ride",
    "ticket",
    "booking",
    "delivered",
    "payment",
    "summary",
    "tax",
    "statement",
)

NON_ITEM_LABEL_RE = re.compile(
    r"(?:^total(?:\s*\([^)]*\))?$|^(?:invoice|total)\s+(?:value|amount|invoice\s+value)$|\b(?:"
    r"item(?:\(s\)|s)?\s*(?:total|bill|sub[\s-]*total)|food\s*total|cart\s*total|product\s*total|ticket(?:s)?\s*total|"
    r"total\s*mrp|sub[\s-]*total|grand\s*total|bill\s*total|order\s*total|invoice\s*total|total\s*invoice\s*value|"
    r"net\s*(?:amount|payable|total)|total\s*(?:paid|payable|amount|bill|charges?|savings?|discount|tax(?:es)?)|"
    r"amount\s*(?:paid|payable|charged|due)|to\s*pay|paid\s*(?:via|using|with|by)|"
    r"delivery\s*(?:(?:and|&)\s+other\s+)?(?:charges?|fee|partner)|platform\s*(?:fee|charge)|handling\s*(?:fee|charge)|"
    r"small\s*cart|low\s*cart|packaging|packing\s*charge|bag\s*fee|"
    r"surge|rain\s*(?:fee|surge)|high\s*demand|convenience\s*(?:fee|charge)|"
    r"booking\s*fee|internet\s*handling|shipping|gst|cgst|sgst|igst|utgst|vat|"
    r"tax(?:es)?|tip|donation|feeding\s*india|promo(?:tion)?|coupon|discount|"
    r"cashback|you\s*saved|savings|credits|wallet|uber\s*cash|zomato\s*(?:pay|gold|pro|credits)|"
    r"round(?:ing|\s*off)|order\s*(?:id|no|number|date|time)|invoice\s*(?:id|no|number|date)|"
    r"booking\s*(?:id|no|charge)|trip\s*(?:id|no)|transaction\s*id|payment\s*(?:details?|method|mode|status)|"
    r"(?:samsung|google|amazon)\s*pay(?:\s+upi)?|\bgpay\b|\bphonepe\b|\bpaytm\b|\bbhim\s+upi\b|\bupi\b|"
    r"\b(?:credit|debit)\s+card\b|net\s*banking|gstin|fssai|(?:hsn|sac)\s*(?:code|no\.?|number|:)|^(?:hsn|sac)$|"
    r"delivered\s*(?:to|at|from)|ordered\s*(?:from|on|at)|bill\s*to|ship\s*to|customer|phone|mobile|address"
    r")\b)",
    re.IGNORECASE,
)
_ITEM_HEADER_CELL_RE = re.compile(
    r"\b(?:item|particulars|description|product|dish|menu|qty|quantity|rate|price|amount|total)\b",
    re.IGNORECASE,
)
_PURE_INT_RE = re.compile(r"^\d{1,3}$")
_TEXT_ITEM_WITH_QTY_RE = re.compile(
    r"^\s*(?P<qty>\d{1,3})\s*[x×]\s*(?P<name>.+?)\s+(?P<amt>(?:₹|rs\.?|inr)\s*[\d,]+(?:\.\d{1,2})?(?:\s*/-)?)\s*$",
    re.IGNORECASE,
)
_TEXT_ITEM_PLAIN_RE = re.compile(
    r"^\s*(?P<name>[A-Za-z][^|\n]{1,120}?)\s{2,}(?P<amt>(?:₹|rs\.?|inr)\s*[\d,]+(?:\.\d{1,2})?(?:\s*/-)?)\s*$",
    re.IGNORECASE,
)
_SUMMARY_CONTEXT_RE = re.compile(
    r"\b(?:item\s*total|sub[\s-]*total|grand\s*total|delivery\s*(?:fee|charge)|handling\s*(?:fee|charge)|platform\s*fee|taxes|gst|amount\s*paid)\b",
    re.IGNORECASE,
)


def decode_rfc2047(raw_value: str) -> str:
    """Decode RFC 2047 MIME-encoded header text safely."""
    if "=?" not in raw_value:
        return raw_value
    parts: list[str] = []
    for chunk, charset in decode_header(raw_value):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(charset or "utf-8", errors="replace"))
        else:
            parts.append(chunk)
    return "".join(parts)


def extract_sender_email(sender_header: str) -> str:
    """Extract and lowercase the bare email address from a raw From header."""
    decoded = decode_rfc2047(sender_header).strip()
    _, addr = parseaddr(decoded)
    candidate = addr.strip().lower()
    if candidate and "@" in candidate:
        return candidate
    fallback = decoded.strip("<>\"' ").lower()
    if "@" in fallback and " " not in fallback:
        return fallback
    return ""


def sender_matches_service(
    sender: str,
    *,
    exact_senders: Iterable[str],
    domains: Iterable[str],
) -> bool:
    """Return True if a From header matches the service's known senders or domains."""
    addr = extract_sender_email(sender)
    if not addr or "@" not in addr:
        return False
    normalized_senders = {item.strip().lower() for item in exact_senders if item.strip()}
    if addr in normalized_senders:
        return True
    domain = addr.rsplit("@", 1)[1].strip().lower()
    normalized_domains = {d.strip().lower() for d in domains if d.strip()}
    return domain in normalized_domains or any(
        domain.endswith(f".{d}") for d in normalized_domains
    )


def is_non_receipt_subject(subject: str) -> bool:
    """Reject obvious OTP, password reset, cancellation, feedback, and promo subjects."""
    decoded = clean_text(decode_rfc2047(subject))
    if not decoded:
        return False
    if _NON_RECEIPT_HARD_RE.search(decoded):
        return True
    if _STRONG_RECEIPT_SUBJECT_RE.search(decoded):
        return False
    if _PROMO_SUBJECT_RE.search(decoded):
        return True
    if _FEEDBACK_SUBJECT_RE.search(decoded):
        return True
    return False


def matches_service_email(
    sender: str,
    subject: str,
    *,
    exact_senders: Iterable[str],
    domains: Iterable[str],
    receipt_keywords: Iterable[str] = DEFAULT_RECEIPT_SUBJECT_KEYWORDS,
) -> bool:
    """Return True if sender and subject match a service receipt candidate."""
    addr = extract_sender_email(sender)
    if not addr or "@" not in addr:
        return False
    if is_non_receipt_subject(subject):
        return False

    normalized_senders = {item.strip().lower() for item in exact_senders if item.strip()}
    if addr in normalized_senders:
        return True

    if not sender_matches_service(sender, exact_senders=(), domains=domains):
        return False

    lowered_subject = clean_text(decode_rfc2047(subject)).lower()
    return any(keyword.lower() in lowered_subject for keyword in receipt_keywords)


def clean_text(value: str | None) -> str:
    """Normalize NBSP, zero-width characters, and repeated whitespace."""
    if not value:
        return ""
    stripped = value.replace("\xa0", " ")
    stripped = _ZERO_WIDTH_RE.sub("", stripped)
    return _WHITESPACE_RE.sub(" ", stripped).strip()


def looks_like_html(content: str) -> bool:
    """Return True if content contains HTML markup tags."""
    return bool(_HTML_TAG_RE.search(content))


def build_soup(html_content: str) -> BeautifulSoup:
    """Parse HTML safely and strip non-visible script/style/preheader nodes."""
    try:
        soup = BeautifulSoup(html_content, "lxml")
    except Exception:
        soup = BeautifulSoup(html_content, "html.parser")

    for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
        comment.extract()

    for tag in soup.find_all(["script", "style", "noscript", "svg", "meta", "link", "title"]):
        tag.decompose()

    for tag in list(soup.find_all(True)):
        if getattr(tag, "attrs", None) is None:
            continue
        style_attr = str(tag.get("style") or "")
        hidden_attr = tag.has_attr("hidden")
        aria_hidden = str(tag.get("aria-hidden") or "").lower() == "true"
        if hidden_attr or aria_hidden or (style_attr and _HIDDEN_STYLE_RE.search(style_attr)):
            tag.decompose()

    return soup


def visible_text(node: Tag | NavigableString | None, *, skip_strikethrough: bool = True) -> str:
    """Extract normalized visible text from a BeautifulSoup node, optionally dropping struck text."""
    if node is None:
        return ""
    if isinstance(node, NavigableString):
        return clean_text(str(node))

    chunks: list[str] = []

    def _walk(current: Tag | NavigableString) -> None:
        if isinstance(current, NavigableString):
            if isinstance(current, Comment):
                return
            chunks.append(str(current))
            return

        tag_name = (current.name or "").lower()
        if tag_name in {"script", "style", "noscript", "svg"}:
            return
        if skip_strikethrough:
            if tag_name in {"del", "s", "strike"}:
                return
            style_attr = str(current.get("style") or "")
            if style_attr and _STRIKETHROUGH_STYLE_RE.search(style_attr):
                return

        if tag_name == "br":
            chunks.append(" ")
            return

        for child in current.children:
            _walk(child)

        if tag_name in {"p", "div", "li", "tr", "td", "th", "h1", "h2", "h3", "h4"}:
            chunks.append(" ")

    _walk(node)
    return clean_text("".join(chunks))


def extract_all_inr_amounts(
    text: str,
    *,
    allow_bare_number: bool = False,
) -> list[float]:
    """Extract all INR monetary values from text, preserving negative signs."""
    cleaned = clean_text(text)
    if not cleaned:
        return []

    amounts: list[float] = []
    for match in _CURRENCY_AMOUNT_RE.finditer(cleaned):
        digits_raw = match.group("digits").replace(",", "")
        decimal_raw = match.group("decimal") or ""
        try:
            numeric = float(f"{digits_raw}{decimal_raw}")
        except ValueError:
            continue

        is_negative = bool(
            match.group("sign_before") in {"-", "−"}
            or match.group("sign_after") in {"-", "−"}
            or (match.group("open_paren") and match.group("close_paren"))
        )
        if is_negative:
            numeric = -numeric
        amounts.append(round_currency(numeric))

    if amounts or not allow_bare_number:
        return amounts

    bare_match = _BARE_AMOUNT_RE.match(cleaned)
    if bare_match:
        digits_raw = bare_match.group("digits").replace(",", "")
        decimal_raw = bare_match.group("decimal") or ""
        try:
            numeric = float(f"{digits_raw}{decimal_raw}")
        except ValueError:
            return []
        if bare_match.group("sign") in {"-", "−"} or (
            bare_match.group("open_paren") and bare_match.group("close_paren")
        ):
            numeric = -numeric
        return [round_currency(numeric)]

    return []


def parse_inr_amount(
    text: str,
    *,
    allow_bare_number: bool = False,
    prefer_last: bool = True,
) -> float | None:
    """Parse a single INR currency amount from text."""
    amounts = extract_all_inr_amounts(text, allow_bare_number=allow_bare_number)
    if not amounts:
        return None
    return amounts[-1] if prefer_last else amounts[0]


def parse_inr_or_free(
    text: str,
    *,
    allow_bare_number: bool = False,
    prefer_last: bool = True,
) -> float | None:
    """Parse an INR amount, returning 0.0 when the cell explicitly states FREE."""
    amount = parse_inr_amount(
        text,
        allow_bare_number=allow_bare_number,
        prefer_last=prefer_last,
    )
    if amount is not None:
        return amount
    cleaned = clean_text(text)
    if cleaned and _FREE_WORD_RE.search(cleaned):
        return 0.0
    return None


def extract_leaf_table_rows(soup: BeautifulSoup) -> list[list[str]]:
    """Extract non-empty cell lists from innermost HTML table rows (ignoring layout tables)."""
    rows: list[list[str]] = []
    for tr in soup.find_all("tr"):
        # Skip outer layout wrapper rows that contain nested tables
        if tr.find("table") is not None:
            continue
        cells: list[str] = []
        for cell in tr.find_all(["td", "th"]):
            if cell.find_parent("tr") is not tr:
                continue
            text = visible_text(cell, skip_strikethrough=True)
            if text:
                cells.append(text)
        if cells:
            rows.append(cells)
    return rows


def extract_text_lines(soup: BeautifulSoup, raw_content: str) -> list[str]:
    """Return cleaned non-empty lines from HTML soup or plain-text content."""
    if looks_like_html(raw_content):
        raw_lines = soup.get_text(separator="\n").splitlines()
    else:
        raw_lines = raw_content.splitlines()

    lines: list[str] = []
    for line in raw_lines:
        cleaned = clean_text(line)
        if cleaned:
            lines.append(cleaned)
    return lines


def extract_label_value_pairs(
    soup: BeautifulSoup,
    raw_content: str,
) -> list[tuple[str, str]]:
    """Collect ordered (label, value) pairs from tables, flex blocks, and text lines."""
    pairs: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def _add(label: str, value: str) -> None:
        cleaned_label = clean_text(label).strip(":-–— ")
        cleaned_value = clean_text(value)
        if not cleaned_label or not cleaned_value:
            return
        if len(cleaned_label) > 120:
            return
        pair = (cleaned_label, cleaned_value)
        if pair not in seen:
            seen.add(pair)
            pairs.append(pair)

    for cells in extract_leaf_table_rows(soup):
        if len(cells) >= 2:
            # Skip multi-column item-table headers unless clearly key-value
            if len(cells) >= 3 and re.search(r"\bqty\b|\bquantity\b", cells[1], re.IGNORECASE):
                continue
            _add(cells[0], cells[-1])

    # Support modern responsive <div> flex rows with two direct blocks where the second holds an amount/value
    for container in soup.find_all(["div", "li"]):
        if container.find("table") is not None:
            continue
        children = [
            child
            for child in container.find_all(recursive=False)
            if isinstance(child, Tag) and visible_text(child, skip_strikethrough=True)
        ]
        if len(children) == 2:
            left = visible_text(children[0], skip_strikethrough=True)
            right = visible_text(children[1], skip_strikethrough=True)
            if left and right and len(left) <= 80 and len(right) <= 80:
                if parse_inr_or_free(right, allow_bare_number=False) is not None or ":" in left:
                    _add(left, right)

    for line in extract_text_lines(soup, raw_content):
        if len(line) > 160:
            continue
        spaced = _SPACED_CURRENCY_PAIR_RE.match(line)
        if spaced:
            _add(spaced.group("label"), spaced.group("value"))
            continue
        colon = _COLON_PAIR_RE.match(line)
        if colon:
            _add(colon.group("label"), colon.group("value"))

    return pairs


_EXPLICIT_TIME_RE = re.compile(r"\b\d{1,2}:\d{2}\b")
_EXPLICIT_UTC_SUFFIX_RE = re.compile(r"\b(?:UTC|GMT)\b", re.IGNORECASE)


def extract_datetime_with_precision(
    text: str,
    *,
    fallback: datetime,
    label_hints: tuple[str, ...] = (),
    default_timezone: timezone = _IST_TIMEZONE,
) -> tuple[datetime, bool]:
    """Parse an order/booking/trip timestamp to UTC and report whether a clock time was present."""
    normalized_fallback = ensure_utc(fallback)
    lines = [clean_text(line) for line in text.splitlines() if clean_text(line)]

    search_scopes: list[str] = []
    if label_hints:
        lowered_hints = tuple(h.lower() for h in label_hints)
        hinted_lines = [
            line for line in lines if any(hint in line.lower() for hint in lowered_hints)
        ]
        if hinted_lines:
            search_scopes.append("\n".join(hinted_lines))
    search_scopes.append(clean_text(text))

    date_only_fallback: datetime | None = None

    for scope in search_scopes:
        for pattern, dayfirst in _DATE_CANDIDATE_PATTERNS:
            for match in pattern.finditer(scope):
                candidate = match.group(0)
                has_time = bool(_EXPLICIT_TIME_RE.search(candidate))
                has_ist = bool(_IST_SUFFIX_RE.search(candidate))
                has_utc = bool(_EXPLICIT_UTC_SUFFIX_RE.search(candidate))
                cleaned_candidate = _IST_SUFFIX_RE.sub("", candidate)
                cleaned_candidate = _DATE_CLEAN_AT_RE.sub(" ", cleaned_candidate).strip(" ,")
                try:
                    parsed = dateutil_parser.parse(cleaned_candidate, dayfirst=dayfirst)
                except (ValueError, TypeError, OverflowError):
                    continue
                if not (2015 <= parsed.year <= 2035):
                    continue
                if parsed.tzinfo is None:
                    if has_utc:
                        parsed = parsed.replace(tzinfo=timezone.utc)
                    elif has_ist or default_timezone is not None:
                        parsed = parsed.replace(tzinfo=default_timezone)
                utc_dt = ensure_utc(parsed)
                if has_time:
                    return utc_dt, True
                if date_only_fallback is None:
                    date_only_fallback = ensure_utc(
                        parsed.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=default_timezone)
                    )

    if date_only_fallback is not None:
        fallback_ist = normalized_fallback.astimezone(_IST_TIMEZONE)
        target_ist = date_only_fallback.astimezone(_IST_TIMEZONE)
        if (
            fallback_ist.date() == target_ist.date()
            and (fallback_ist.hour != 0 or fallback_ist.minute != 0 or fallback_ist.second != 0)
        ):
            return normalized_fallback, True
        return date_only_fallback, False

    return normalized_fallback, True


def extract_datetime_from_text(
    text: str,
    *,
    fallback: datetime,
    label_hints: tuple[str, ...] = (),
) -> datetime:
    """Parse an order/booking/trip timestamp from receipt text, normalizing naive Indian timestamps to UTC."""
    dt, _ = extract_datetime_with_precision(
        text,
        fallback=fallback,
        label_hints=label_hints,
    )
    return dt


def extract_order_ref(
    text: str,
    patterns: tuple[re.Pattern[str], ...] = (),
) -> str | None:
    """Extract an order/trip/booking reference identifier using ordered regex patterns."""
    cleaned = clean_text(text)
    generic_patterns = (
        re.compile(r"\b(?:order|trip|booking)\s*(?:id|no\.?|number|#)\s*[:\-]?\s*#?([A-Z0-9][A-Z0-9\-]{3,36})\b", re.IGNORECASE),
        re.compile(r"\binvoice\s*(?:no\.?|number|id|#)\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-/]{3,36})\b", re.IGNORECASE),
    )
    for pattern in (*patterns, *generic_patterns):
        match = pattern.search(cleaned)
        if not match:
            continue
        ref = match.group(1).strip(" .,:;#-")
        if ref and len(ref) >= 3 and ref.lower() not in {"id", "no", "number", "date", "total", "ticketing", "platform", "summary", "invoice", "receipt", "details", "confirmed"}:
            return ref
    return None


def extract_payment_method(
    text: str,
    pairs: list[tuple[str, str]],
) -> str | None:
    """Extract normalized payment method string from key-value pairs or body text."""
    for label, value in pairs:
        low_label = label.lower()
        if any(k in low_label for k in ("payment method", "payment mode", "paid via", "paid using", "charged to", "paid by")):
            cleaned_val = clean_text(value)
            # Strip trailing amount if someone wrote "UPI (₹340)" without stripping balanced parens
            cleaned_val = re.sub(
                r"\s*[-–]?\s*(?:₹|rs\.?|inr)\s*[\d,]+(?:\.\d{1,2})?",
                "",
                cleaned_val,
                flags=re.IGNORECASE,
            ).strip(" -")
            if cleaned_val.endswith("()") or cleaned_val.endswith("( )"):
                cleaned_val = cleaned_val[:-2].strip()
            if cleaned_val:
                return cleaned_val[:120]

    patterns = (
        re.compile(r"\bpaid\s+(?:via|using|through|with)\s+([A-Za-z0-9 •*\-()]+?)(?:\s+on\b|\s+for\b|\s+₹|\s+Rs|\.|$)", re.IGNORECASE),
        re.compile(r"\b((?:HDFC|ICICI|SBI|Axis|Kotak|Amex|Visa|Mastercard|RuPay)[^.\n]{0,30}(?:Card|••••\s*\d{4}|\*{2,4}\s*\d{4}))", re.IGNORECASE),
        re.compile(r"\b(Google Pay|GPay|PhonePe|Paytm|Amazon Pay|BHIM UPI|UPI|Cash on Delivery|Cash|Net Banking|Credit Card|Debit Card)\b", re.IGNORECASE),
    )
    cleaned_body = clean_text(text)
    for pattern in patterns:
        match = pattern.search(cleaned_body)
        if match:
            candidate = clean_text(match.group(1)).strip(" .,:;-")
            if candidate and candidate.lower() not in {"online", "order", "the", "a"}:
                return candidate[:120]
    return None


def parse_quantity_and_name(raw_name: str) -> tuple[int, str]:
    """Parse quantity prefix/suffix like '2 x Biryani' or 'Milk (2)' cleanly."""
    cleaned = clean_text(raw_name)
    for pattern in (_LEADING_QTY_RE, _TRAILING_QTY_RE):
        match = pattern.match(cleaned)
        if match:
            qty = int(match.group("qty"))
            name = clean_text(match.group("name"))
            if 1 <= qty <= 500 and name:
                return qty, name

    paren_match = _PAREN_QTY_RE.match(cleaned)
    if paren_match:
        qty = int(paren_match.group("qty"))
        name = clean_text(paren_match.group("name"))
        if 1 <= qty <= 50 and name and not _UNIT_SUFFIX_RE.match(name):
            return qty, name

    return 1, cleaned


def reconcile_item_prices(
    raw_items: list[tuple[str, int, float, str | None]],
    reported_item_total: float | None = None,
) -> list[BillItem]:
    """Build BillItem objects, resolving whether raw amounts represent unit or line totals."""
    if not raw_items:
        return []

    use_unit_price = False
    if reported_item_total is not None and any(qty > 1 for _, qty, _, _ in raw_items):
        sum_as_line = round_currency(sum(amount for _, _, amount, _ in raw_items))
        sum_as_unit = round_currency(sum(qty * amount for _, qty, amount, _ in raw_items))
        if (
            abs(sum_as_line - reported_item_total) > DEFAULT_VALIDATION_TOLERANCE
            and abs(sum_as_unit - reported_item_total) <= DEFAULT_VALIDATION_TOLERANCE
        ):
            use_unit_price = True

    items: list[BillItem] = []
    for name, qty, amount, category in raw_items:
        safe_qty = max(1, qty)
        safe_amount = max(0.0, round_currency(amount))
        if use_unit_price:
            unit_price = safe_amount
            line_total = round_currency(safe_qty * safe_amount)
        else:
            line_total = safe_amount
            unit_price = round_currency(safe_amount / safe_qty)
        items.append(
            BillItem(
                name=name[:240],
                quantity=safe_qty,
                unit_price=unit_price,
                line_total=line_total,
                category=category,
            )
        )
    return items


def resolve_tax_total(
    explicit_tax_total: float | None,
    tax_components: list[float],
) -> float:
    """Resolve tax total without double-counting parent tax rows and CGST/SGST sub-rows."""
    comp_sum = round_currency(sum(max(0.0, val) for val in tax_components))
    if explicit_tax_total is None or explicit_tax_total <= 0.0:
        return comp_sum
    safe_explicit = round_currency(explicit_tax_total)
    if comp_sum <= 0.0:
        return safe_explicit
    # Parent tax summary row equals component sum (within ₹1) -> avoid double-counting
    if abs(safe_explicit - comp_sum) <= DEFAULT_VALIDATION_TOLERANCE:
        return safe_explicit
    # If explicit row is larger than components (e.g., combined tax summary + rounding), prefer it
    if safe_explicit > comp_sum:
        return safe_explicit
    # Disjoint smaller tax line (e.g., CGST+SGST on items plus separate GST on platform fee)
    return round_currency(safe_explicit + comp_sum)


def _is_item_header_row(cells: list[str]) -> bool:
    """Return True when a table row looks like column headers for an itemized bill."""
    if len(cells) < 2:
        return False
    hits = sum(1 for cell in cells if _ITEM_HEADER_CELL_RE.search(cell))
    return hits >= 2


def _parse_qty_cell(text: str) -> int | None:
    """Extract an integer item quantity from a dedicated table cell."""
    cleaned = clean_text(text)
    cleaned = re.sub(r"^(?:qty|quantity)\s*[:\-]?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.rstrip("x×").strip()
    if _PURE_INT_RE.match(cleaned):
        val = int(cleaned)
        if 1 <= val <= 500:
            return val
    return None


def extract_order_items(
    soup: BeautifulSoup,
    raw_content: str,
    *,
    default_category: str | None = None,
    reported_item_total: float | None = None,
    extra_skip_re: re.Pattern[str] | None = None,
) -> list[BillItem]:
    """Extract itemized line items from HTML tables or itemized plain-text receipts."""
    raw_items: list[tuple[str, int, float, str | None]] = []

    def _is_non_item(label: str) -> bool:
        cleaned = clean_text(label)
        if not cleaned or not re.search(r"[A-Za-z]", cleaned):
            return True
        if NON_ITEM_LABEL_RE.search(cleaned):
            return True
        if extra_skip_re is not None and extra_skip_re.search(cleaned):
            return True
        return False

    # Group leaf table rows by direct parent table so header context stays local
    tables_rows: dict[int, list[list[str]]] = {}
    table_order: list[int] = []
    for tr in soup.find_all("tr"):
        if tr.find("table") is not None:
            continue
        cells: list[str] = []
        for cell in tr.find_all(["td", "th"]):
            if cell.find_parent("tr") is not tr:
                continue
            text = visible_text(cell, skip_strikethrough=True)
            if text:
                cells.append(text)
        if not cells:
            continue
        parent_table = tr.find_parent("table")
        key = id(parent_table) if parent_table is not None else 0
        if key not in tables_rows:
            tables_rows[key] = []
            table_order.append(key)
        tables_rows[key].append(cells)

    for table_key in table_order:
        rows = tables_rows[table_key]
        has_header = bool(rows and _is_item_header_row(rows[0]))
        start_idx = 1 if has_header else 0

        for cells in rows[start_idx:]:
            if _is_item_header_row(cells):
                continue

            working = list(cells)
            # Drop leading serial-number column when table uses [#, Item, Qty, Amount]
            if len(working) >= 4 and re.match(r"^\d{1,2}\.?$", working[0]):
                working = working[1:]

            if len(working) >= 4:
                name_raw = working[0]
                if _is_non_item(name_raw):
                    continue
                qty = _parse_qty_cell(working[1]) or 1
                amount = parse_inr_amount(working[-1], allow_bare_number=has_header)
                if amount is not None and amount >= 0.0:
                    _, clean_name = parse_quantity_and_name(name_raw)
                    raw_items.append((clean_name, qty, amount, default_category))
                continue

            if len(working) == 3:
                qty_mid = _parse_qty_cell(working[1])
                qty_left = _parse_qty_cell(working[0])
                amount_right = parse_inr_amount(working[2], allow_bare_number=has_header)
                if amount_right is None or amount_right < 0.0:
                    continue
                if qty_mid is not None and not _is_non_item(working[0]):
                    _, clean_name = parse_quantity_and_name(working[0])
                    raw_items.append((clean_name, qty_mid, amount_right, default_category))
                    continue
                if qty_left is not None and not _is_non_item(working[1]):
                    _, clean_name = parse_quantity_and_name(working[1])
                    raw_items.append((clean_name, qty_left, amount_right, default_category))
                    continue
                if not _is_non_item(working[0]):
                    qty, clean_name = parse_quantity_and_name(working[0])
                    raw_items.append((clean_name, qty, amount_right, default_category))
                continue

            if len(working) == 2:
                left, right = working[0], working[1]
                if _is_non_item(left):
                    continue
                amount = parse_inr_amount(right, allow_bare_number=has_header)
                if amount is None or amount < 0.0:
                    continue
                qty, clean_name = parse_quantity_and_name(left)
                raw_items.append((clean_name, qty, amount, default_category))

    if not raw_items:
        lines = extract_text_lines(soup, raw_content)
        full_text = "\n".join(lines)
        has_summary_context = bool(_SUMMARY_CONTEXT_RE.search(full_text))
        for line in lines:
            qty_match = _TEXT_ITEM_WITH_QTY_RE.match(line)
            if qty_match:
                name_part = clean_text(qty_match.group("name"))
                amount = parse_inr_amount(qty_match.group("amt"))
                if amount is not None and amount >= 0.0 and not _is_non_item(name_part):
                    raw_items.append((name_part, int(qty_match.group("qty")), amount, default_category))
                continue
            if has_summary_context:
                plain_match = _TEXT_ITEM_PLAIN_RE.match(line)
                if plain_match:
                    name_part = clean_text(plain_match.group("name"))
                    amount = parse_inr_amount(plain_match.group("amt"))
                    if amount is not None and amount >= 0.0 and not _is_non_item(name_part):
                        qty, clean_name = parse_quantity_and_name(name_part)
                        raw_items.append((clean_name, qty, amount, default_category))

    return reconcile_item_prices(raw_items, reported_item_total=reported_item_total)


def pick_best_total(candidates: list[tuple[int, float]]) -> float | None:
    """Pick the highest-priority valid payable total from (priority, amount) candidates."""
    valid = [(prio, round_currency(val)) for prio, val in candidates if val >= 0.0]
    if not valid:
        return None
    # Higher priority wins; on tie, prefer the later summary row (often Grand Total near bottom)
    best_prio = max(prio for prio, _ in valid)
    for prio, val in reversed(valid):
        if prio == best_prio:
            return val
    return None


_COUPON_CODE_RE = re.compile(
    r"\(\s*([A-Z0-9]{3,24})\s*\)|(?:promo|coupon|code)\s*[:\-–]+\s*([A-Z0-9]{3,24})\b",
    re.IGNORECASE,
)
_COUPON_STOPWORDS = frozenset({"INR", "FREE", "PROMO", "COUPON", "DISCOUNT", "CODE", "OFF", "APPLIED", "GST"})
_SAVINGS_CALLOUT_RE = re.compile(r"\b(?:you\s+saved|total\s+savings|mrp\s+savings|savings\s+on)\b", re.IGNORECASE)
_INCLUSIVE_TAX_RE = re.compile(r"\b(?:incl\.?|inclusive|included\s+in|includes(?:\s+tax)?|tax\s+breakup|gst\s+breakup|gst\s+summary)\b", re.IGNORECASE)


@dataclass(slots=True)
class RetailFinancials:
    """Extracted charges, discounts, subtotal, and total from retail/food receipt rows."""

    charges: BillCharges
    discounts: BillDiscounts
    total_paid: float | None
    reported_item_total: float | None = None
    savings_callout: float | None = None
    inclusive_tax_breakup: float | None = None


def extract_coupon_code(label: str, value: str = "") -> str | None:
    """Extract a promotional/coupon code from a discount row label or value."""
    for target in (label, value):
        for match in _COUPON_CODE_RE.finditer(clean_text(target)):
            candidate = (match.group(1) or match.group(2) or "").strip().upper()
            if candidate and candidate not in _COUPON_STOPWORDS and not candidate.isdigit():
                return candidate
    return None


_META_SKIP_LABEL_RE = re.compile(
    r"\b(?:taxable\s+value|tax\s+invoice|invoice\s*(?:no|number|id|date)|order\s*(?:no|number|id|date|time)|"
    r"booking\s*(?:no|number|id|date)|trip\s*(?:no|number|id|date)|gstin|fssai|hsn|sac|pin\s*code|phone|mobile)\b",
    re.IGNORECASE,
)


def extract_retail_financials(
    pairs: list[tuple[str, str]],
    body_text: str,
) -> RetailFinancials:
    """Extract normalized charges, discounts, subtotal, and grand total from receipt rows."""
    delivery_fee = 0.0
    delivery_waiver = 0.0
    platform_fee = 0.0
    handling_fee = 0.0
    small_cart_fee = 0.0
    packaging_fee = 0.0
    surge_fee = 0.0
    convenience_fee = 0.0
    shipping_fee = 0.0
    tip = 0.0
    other_charges = 0.0

    explicit_tax_total: float | None = None
    tax_components: list[float] = []
    inclusive_tax_breakup = 0.0

    coupon_code: str | None = None
    coupon_discount = 0.0
    cashback = 0.0
    other_discount = 0.0

    reported_item_total: float | None = None
    savings_callout: float | None = None
    total_candidates: list[tuple[int, float]] = []

    for label, value in pairs:
        low = label.lower()
        if _META_SKIP_LABEL_RE.search(low):
            continue

        if _SAVINGS_CALLOUT_RE.search(low):
            amt = parse_inr_amount(value, allow_bare_number=True)
            if amt is not None and amt > 0:
                savings_callout = round_currency(abs(amt))
            continue

        is_charge_subtotal = any(
            k in low
            for k in (
                "delivery",
                "packaging",
                "packing",
                "handling",
                "platform",
                "convenience",
                "shipping",
                "small cart",
                "low cart",
                "surge",
                "fee",
                "charge",
                "tax",
            )
        )
        if not is_charge_subtotal and any(
            k in low
            for k in (
                "item total",
                "item(s) total",
                "item bill",
                "items total",
                "sub total",
                "subtotal",
                "food total",
                "cart total",
                "product total",
                "ticket total",
                "tickets total",
            )
        ):
            amt = parse_inr_amount(value, allow_bare_number=True)
            if amt is not None and amt >= 0:
                reported_item_total = round_currency(amt)
            continue

        # Grand / payable totals (ordered before partial labels)
        if any(
            k in low
            for k in (
                "grand total",
                "total paid",
                "amount paid",
                "net payable",
                "final total",
                "total invoice value",
                "invoice total",
            )
        ):
            amt = parse_inr_amount(value, allow_bare_number=True)
            if amt is not None and amt >= 0:
                total_candidates.append((4, amt))
            continue

        if any(
            k in low
            for k in (
                "bill total",
                "order total",
                "total bill",
                "to pay",
                "total payable",
                "amount payable",
                "amount charged",
                "invoice value",
                "total amount",
                "net amount",
            )
        ):
            amt = parse_inr_amount(value, allow_bare_number=True)
            if amt is not None and amt >= 0:
                total_candidates.append((3, amt))
            continue

        if low == "total" or low.startswith("total ("):
            amt = parse_inr_amount(value, allow_bare_number=True)
            if amt is not None and amt >= 0:
                total_candidates.append((2, amt))
            continue

        if any(k in low for k in ("paid via", "paid using", "paid by")):
            amt = parse_inr_amount(value, allow_bare_number=False)
            if amt is not None and amt >= 0:
                total_candidates.append((1, amt))
            continue

        # Taxes (check inclusive breakup markers vs additive charges, without catching fee-inclusive rows)
        is_fee_inclusive_label = any(
            fee in low
            for fee in ("convenience", "delivery", "platform", "handling", "packaging", "booking fee", "booking charge", "small cart", "surge", "shipping")
        ) and _INCLUSIVE_TAX_RE.search(low)
        if not is_fee_inclusive_label and any(
            k in low for k in ("cgst", "sgst", "igst", "utgst", "vat", "gst", "tax")
        ):
            amt = parse_inr_amount(value, allow_bare_number=True)
            if amt is None or amt < 0:
                continue
            if _INCLUSIVE_TAX_RE.search(low) or _INCLUSIVE_TAX_RE.search(value.lower()):
                inclusive_tax_breakup = round_currency(inclusive_tax_breakup + amt)
            elif any(k in low for k in ("cgst", "sgst", "igst", "utgst")) and not (
                "cgst" in low and "sgst" in low
            ):
                tax_components.append(amt)
            else:
                explicit_tax_total = round_currency((explicit_tax_total or 0.0) + amt)
            continue

        # Discounts & cashback
        if "cashback" in low:
            amt = parse_inr_amount(value, allow_bare_number=True)
            if amt is not None:
                cashback = round_currency(cashback + abs(amt))
            continue

        if any(k in low for k in ("promo", "coupon", "voucher")):
            amt = parse_inr_amount(value, allow_bare_number=True)
            if coupon_code is None:
                coupon_code = extract_coupon_code(label, value)
            if amt is not None:
                coupon_discount = round_currency(coupon_discount + abs(amt))
            continue

        if "free delivery" in low:
            amt = parse_inr_amount(value, allow_bare_number=True)
            if amt is not None and abs(amt) > 0:
                delivery_waiver = round_currency(delivery_waiver + abs(amt))
            continue

        if any(k in low for k in ("discount", "credits", "gold benefit", "pro discount", "bank offer", "offer")):
            amt = parse_inr_amount(value, allow_bare_number=True)
            if amt is not None and amt != 0.0:
                other_discount = round_currency(other_discount + abs(amt))
            continue

        # Charges & surcharges (tip checked before delivery so "delivery partner tip" maps to tip)
        if "tip" in low:
            amt = parse_inr_or_free(value, allow_bare_number=True)
            if amt is not None and amt >= 0:
                tip = round_currency(tip + amt)
            continue

        if "small cart" in low or "low cart" in low:
            amt = parse_inr_or_free(value, allow_bare_number=True)
            if amt is not None and amt >= 0:
                small_cart_fee = round_currency(small_cart_fee + amt)
            continue

        if "handling" in low and "internet" not in low:
            amt = parse_inr_or_free(value, allow_bare_number=True)
            if amt is not None and amt >= 0:
                handling_fee = round_currency(handling_fee + amt)
            continue

        if "delivery" in low and "address" not in low and "time" not in low:
            amt = parse_inr_or_free(value, allow_bare_number=True)
            if amt is not None and amt >= 0:
                delivery_fee = round_currency(delivery_fee + amt)
            continue

        if "platform" in low:
            amt = parse_inr_or_free(value, allow_bare_number=True)
            if amt is not None and amt >= 0:
                platform_fee = round_currency(platform_fee + amt)
            continue

        if "packaging" in low or "packing" in low or "bag fee" in low:
            amt = parse_inr_or_free(value, allow_bare_number=True)
            if amt is not None and amt >= 0:
                packaging_fee = round_currency(packaging_fee + amt)
            continue

        if any(k in low for k in ("surge", "rain fee", "rain charge", "high demand", "weather")):
            amt = parse_inr_or_free(value, allow_bare_number=True)
            if amt is not None and amt >= 0:
                surge_fee = round_currency(surge_fee + amt)
            continue

        if any(k in low for k in ("convenience", "booking fee", "booking charge", "internet handling")):
            amt = parse_inr_or_free(value, allow_bare_number=True)
            if amt is not None and amt >= 0:
                convenience_fee = round_currency(convenience_fee + amt)
            continue

        if "shipping" in low:
            amt = parse_inr_or_free(value, allow_bare_number=True)
            if amt is not None and amt >= 0:
                shipping_fee = round_currency(shipping_fee + amt)
            continue

        if any(k in low for k in ("donation", "feeding india", "other charge", "service charge", "late night")):
            amt = parse_inr_or_free(value, allow_bare_number=True)
            if amt is not None and amt >= 0:
                other_charges = round_currency(other_charges + amt)
            continue

        if "round" in low:
            amt = parse_inr_amount(value, allow_bare_number=True)
            if amt is not None and abs(amt) <= 2.0:
                if amt > 0:
                    other_charges = round_currency(other_charges + amt)
                elif amt < 0:
                    other_discount = round_currency(other_discount + abs(amt))
            continue

    if delivery_waiver > 0.0:
        delivery_fee = round_currency(max(0.0, delivery_fee - delivery_waiver))

    taxes = resolve_tax_total(explicit_tax_total, tax_components)
    total_paid = pick_best_total(total_candidates)

    if total_paid is None:
        total_match = re.search(
            r"\b(?:grand\s+total|total\s+paid|amount\s+paid|net\s+payable|bill\s+total|total)\b[^₹\n\r]{0,30}((?:₹|rs\.?|inr)\s*[\d,]+(?:\.\d{1,2})?)",
            clean_text(body_text),
            re.IGNORECASE,
        )
        if total_match:
            total_paid = parse_inr_amount(total_match.group(1))
        else:
            fallback_amounts = [val for val in extract_all_inr_amounts(body_text) if val > 0]
            if fallback_amounts:
                total_paid = fallback_amounts[-1]

    charges = BillCharges(
        delivery_fee=delivery_fee,
        platform_fee=platform_fee,
        handling_fee=handling_fee,
        small_cart_fee=small_cart_fee,
        packaging_fee=packaging_fee,
        surge_fee=surge_fee,
        convenience_fee=convenience_fee,
        shipping_fee=shipping_fee,
        taxes=taxes,
        tip=tip,
        other_charges=other_charges,
    )
    discounts = BillDiscounts(
        coupon_code=coupon_code,
        coupon_discount=coupon_discount,
        cashback=cashback,
        other_discount=other_discount,
    )
    return RetailFinancials(
        charges=charges,
        discounts=discounts,
        total_paid=total_paid,
        reported_item_total=reported_item_total,
        savings_callout=savings_callout,
        inclusive_tax_breakup=inclusive_tax_breakup if inclusive_tax_breakup > 0 else None,
    )


class BaseEmailParser(ABC):
    """Abstract base class implemented by all service-specific HTML email parsers."""

    service_name: str
    vertical: str
    parser_version: str = "1.1.0"

    @abstractmethod
    async def can_parse(self, sender: str, subject: str) -> bool:
        """Return whether this parser handles the given email sender and subject."""

    @abstractmethod
    async def parse(
        self,
        html_content: str,
        subject: str,
        received_at: datetime,
    ) -> Bill | None:
        """Extract a structured Bill from email HTML/text, or return None if not a bill."""

    def validate_bill(
        self,
        bill: Bill,
        *,
        tolerance: float = DEFAULT_VALIDATION_TOLERANCE,
    ) -> bool:
        """Return True when items + charges - upfront_discounts ≈ total_paid within tolerance."""
        if not bill.items and bill.charges.total_charges == 0.0:
            return False
        expected = round_currency(
            bill.items_subtotal
            + bill.charges.total_charges
            - bill.discounts.upfront_discount
        )
        return abs(expected - bill.total_paid) <= tolerance

    def determine_detail_level(
        self,
        bill: Bill,
        *,
        tolerance: float = DEFAULT_VALIDATION_TOLERANCE,
    ) -> DetailLevel:
        """Classify extracted bill completeness as FULL, PARSED_NEEDS_CHECK, or TOTALS_ONLY."""
        if not bill.items and bill.charges.total_charges == 0.0:
            return DetailLevel.TOTALS_ONLY
        if self.validate_bill(bill, tolerance=tolerance):
            return DetailLevel.FULL
        return DetailLevel.PARSED_NEEDS_CHECK

    def build_bill(
        self,
        *,
        merchant_name: str,
        order_date: datetime,
        total_paid: float,
        order_ref: str | None = None,
        items: list[BillItem] | None = None,
        charges: BillCharges | None = None,
        discounts: BillDiscounts | None = None,
        payment_method: str | None = None,
        metadata: dict[str, Any] | None = None,
        source_type: SourceType = SourceType.EMAIL,
        tolerance: float = DEFAULT_VALIDATION_TOLERANCE,
    ) -> Bill:
        """Construct a validated Bill document and assign its detail_level automatically."""
        cleaned_meta = {k: v for k, v in (metadata or {}).items() if v is not None}
        bill = Bill(
            source_service=self.service_name,
            vertical=self.vertical,
            order_ref=order_ref,
            merchant_name=clean_text(merchant_name)[:240],
            order_date=ensure_utc(order_date),
            items=items or [],
            charges=charges or BillCharges(),
            discounts=discounts or BillDiscounts(),
            total_paid=round_currency(total_paid),
            currency="INR",
            payment_method=payment_method,
            detail_level=DetailLevel.TOTALS_ONLY,
            source_type=source_type,
            metadata=cleaned_meta,
            parser_version=self.parser_version,
        )
        bill.detail_level = self.determine_detail_level(bill, tolerance=tolerance)
        return bill
