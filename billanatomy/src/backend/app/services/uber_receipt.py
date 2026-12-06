"""Uber receipt 'Download PDF' link extraction and SSRF-safe PDF/auth-link resolution."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from html import unescape
import logging
import re
from urllib.parse import parse_qs, urljoin, urlsplit

from bs4 import BeautifulSoup
import httpx

from app.config import Settings, get_settings
from app.parsers.pdf_parser import sanitize_pdf_filename
from app.services.blinkit_invoice import BlinkitInvoiceFetchError, validate_public_invoice_url

logger = logging.getLogger(__name__)

_PDF_MAGIC = b"%PDF-"
_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
_NOISE_LINK_RE = re.compile(
    r"\b(?:unsubscribe|privacy|terms|contact\s+support|lost\s+item|help|cookies|rate\s+or\s+add)\b",
    re.IGNORECASE,
)
_DOWNLOAD_PDF_LABEL_RE = re.compile(
    r"\b(?:download\s+pdf|download\s+(?:the\s+)?receipt|tax\s+invoice)\b",
    re.IGNORECASE,
)
_HTTP_URL_RE = re.compile(r"https?://[^\s<>\"')]+", re.IGNORECASE)
_DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36 BillAnatomy/0.2"
    ),
    "Accept": "application/pdf,application/octet-stream,text/html;q=0.9,*/*;q=0.8",
}


@dataclass(frozen=True, slots=True)
class UberReceiptLink:
    """Candidate receipt or Download PDF link extracted from an Uber email."""

    url: str
    label: str
    priority: int


@dataclass(frozen=True, slots=True)
class UberReceiptResolution:
    """Outcome of resolving an Uber email's 'Download PDF' button URL."""

    email_button_url: str
    direct_pdf_url: str | None = None
    requires_auth: bool = True
    pdf_bytes: bytes | None = None
    sha256: str | None = None
    filename: str | None = None
    redirects_followed: int = 0


def _normalize_url(raw: str) -> str:
    return unescape(raw.strip()).rstrip(").,;\"'")


def _candidate_anchor_text(a_tag: object) -> str:
    """Gather button label from anchor, child img alt, or compact parent wrapper."""
    parts: list[str] = []
    text = " ".join(a_tag.get_text(" ", strip=True).split())  # type: ignore[attr-defined]
    if text:
        parts.append(text)
    for attr in ("aria-label", "title"):
        val = a_tag.get(attr)  # type: ignore[attr-defined]
        if isinstance(val, str) and val.strip():
            parts.append(val.strip())
    for img in a_tag.find_all("img"):  # type: ignore[attr-defined]
        alt = img.get("alt")
        if isinstance(alt, str) and alt.strip():
            parts.append(alt.strip())

    if not parts:
        parent = getattr(a_tag, "parent", None)
        if parent is not None:
            parent_text = " ".join(parent.get_text(" ", strip=True).split())
            if parent_text and len(parent_text) <= 80:
                parts.append(parent_text)
            else:
                gp = getattr(parent, "parent", None)
                if gp is not None:
                    gp_text = " ".join(gp.get_text(" ", strip=True).split())
                    if gp_text and len(gp_text) <= 120:
                        parts.append(gp_text)
    return " ".join(parts).strip()


def extract_uber_pdf_links(
    html_content: str | None,
    text_content: str | None = None,
) -> list[UberReceiptLink]:
    """Extract and rank 'Download PDF' and 'My trips' receipt URLs from an Uber email."""
    best_by_url: dict[str, UberReceiptLink] = {}

    if html_content:
        soup = BeautifulSoup(html_content, "lxml")
        for a in soup.find_all("a", href=True):
            href = _normalize_url(str(a["href"]))
            if not href.lower().startswith(("http://", "https://")):
                continue
            label = _candidate_anchor_text(a)
            if _NOISE_LINK_RE.search(label):
                continue

            low_label = label.lower()
            low_href = href.lower()
            priority = 0
            if _DOWNLOAD_PDF_LABEL_RE.search(low_label) or "contenttype=pdf" in low_href:
                priority = 4
            elif "receipt" in low_label or "/receipt" in low_href:
                priority = 3
            elif "my trips" in low_label or "riders.uber.com/trips/" in low_href:
                priority = 2

            if priority <= 0:
                continue
            prev = best_by_url.get(href)
            if prev is None or priority > prev.priority:
                best_by_url[href] = UberReceiptLink(url=href, label=label[:120], priority=priority)

    if not best_by_url and text_content:
        for line in text_content.splitlines():
            low = line.lower()
            if "pdf" in low or "receipt" in low or "riders.uber.com/trips" in low:
                for m in _HTTP_URL_RE.finditer(line):
                    url = _normalize_url(m.group(0))
                    if url not in best_by_url:
                        best_by_url[url] = UberReceiptLink(url=url, label=line.strip()[:120], priority=1)

    return sorted(best_by_url.values(), key=lambda link: link.priority, reverse=True)


def _extract_riders_receipt_url(url: str) -> str | None:
    """Return canonical Uber trip receipt PDF URL if url is riders.uber.com or auth.uber.com?next_url=..."""
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if host == "riders.uber.com" and "/trips/" in parsed.path:
        return url
    if host.endswith("auth.uber.com"):
        qs = parse_qs(parsed.query)
        for next_val in qs.get("next_url", []):
            candidate = next_val.strip()
            n_parsed = urlsplit(candidate)
            if (n_parsed.hostname or "").lower() == "riders.uber.com" and "/trips/" in n_parsed.path:
                return candidate
    return None


async def _follow_uber_pdf_link(
    button_url: str,
    *,
    settings: Settings,
    http_client: httpx.AsyncClient,
    resolve_dns: bool,
) -> UberReceiptResolution:
    """Walk Uber tracker redirects cleanly, storing PDF bytes if open or canonical auth URL if gated."""
    current_url = button_url
    discovered_direct_url: str | None = _extract_riders_receipt_url(button_url)
    max_redirects = max(1, min(settings.blinkit_invoice_max_redirects, 8))
    max_bytes = settings.pdf_max_upload_bytes

    for hops in range(max_redirects + 1):
        current_url = await validate_public_invoice_url(current_url, resolve_dns=resolve_dns)
        cand = _extract_riders_receipt_url(current_url)
        if cand is not None:
            discovered_direct_url = cand

        if (urlsplit(current_url).hostname or "").lower().endswith("auth.uber.com"):
            return UberReceiptResolution(
                email_button_url=button_url,
                direct_pdf_url=discovered_direct_url or button_url,
                requires_auth=True,
                redirects_followed=hops,
            )

        resp = await http_client.get(current_url, follow_redirects=False)
        if resp.status_code in _REDIRECT_STATUSES:
            location = resp.headers.get("location")
            if not location:
                break
            next_url = urljoin(current_url, location.strip())
            cand_next = _extract_riders_receipt_url(next_url)
            if cand_next is not None:
                discovered_direct_url = cand_next
            if (urlsplit(next_url).hostname or "").lower().endswith("auth.uber.com"):
                return UberReceiptResolution(
                    email_button_url=button_url,
                    direct_pdf_url=discovered_direct_url or button_url,
                    requires_auth=True,
                    redirects_followed=hops + 1,
                )
            current_url = next_url
            continue

        content_type = (resp.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
        body = resp.content
        if (
            resp.status_code == 200
            and body
            and len(body) <= max_bytes
            and (body.lstrip()[:8].startswith(_PDF_MAGIC) or content_type == "application/pdf")
            and body.lstrip()[:8].startswith(_PDF_MAGIC)
        ):
            sha = hashlib.sha256(body).hexdigest().lower()
            raw_fname = urlsplit(current_url).path.rsplit("/", 1)[-1] or "uber_trip_receipt.pdf"
            fname = sanitize_pdf_filename(
                raw_fname if raw_fname.lower().endswith(".pdf") else "uber_trip_receipt.pdf"
            )
            return UberReceiptResolution(
                email_button_url=button_url,
                direct_pdf_url=discovered_direct_url or current_url,
                requires_auth=False,
                pdf_bytes=body,
                sha256=sha,
                filename=fname,
                redirects_followed=hops,
            )

        return UberReceiptResolution(
            email_button_url=button_url,
            direct_pdf_url=discovered_direct_url or button_url,
            requires_auth=True,
            redirects_followed=hops,
        )

    return UberReceiptResolution(
        email_button_url=button_url,
        direct_pdf_url=discovered_direct_url or button_url,
        requires_auth=True,
        redirects_followed=max_redirects,
    )


async def resolve_uber_receipt_pdf(
    html_content: str | None,
    text_content: str | None = None,
    *,
    settings: Settings | None = None,
    http_client: httpx.AsyncClient | None = None,
    resolve_dns: bool | None = None,
) -> UberReceiptResolution | None:
    """Resolve an Uber email's 'Download PDF' link to PDF bytes or a direct authenticated trip URL."""
    candidates = extract_uber_pdf_links(html_content, text_content)
    if not candidates:
        return None

    cfg = settings or get_settings()
    primary = candidates[0]
    dns_flag = True if resolve_dns is None else resolve_dns

    # Validate the email button URL upfront; block private/internal targets
    try:
        safe_button_url = await validate_public_invoice_url(primary.url, resolve_dns=dns_flag)
    except BlinkitInvoiceFetchError as exc:
        logger.warning("Blocked Uber receipt link %r: %s", primary.url[:120], exc)
        return None

    try:
        if http_client is not None:
            return await _follow_uber_pdf_link(
                safe_button_url,
                settings=cfg,
                http_client=http_client,
                resolve_dns=dns_flag,
            )
        timeout = min(10.0, float(cfg.blinkit_invoice_fetch_timeout_seconds))
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(timeout),
            headers=_DEFAULT_HEADERS,
            follow_redirects=False,
        ) as owned_client:
            return await _follow_uber_pdf_link(
                safe_button_url,
                settings=cfg,
                http_client=owned_client,
                resolve_dns=dns_flag,
            )
    except BlinkitInvoiceFetchError:
        return None
    except (httpx.HTTPError, ValueError) as exc:
        logger.debug("Uber receipt link fallback after network error (%s): %s", safe_button_url[:100], exc)
        return UberReceiptResolution(
            email_button_url=safe_button_url,
            direct_pdf_url=safe_button_url,
            requires_auth=True,
        )
