"""SSRF-safe HTTP redirect & PDF invoice scraper/fetcher for Blinkit order emails."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from html import unescape
import hashlib
import ipaddress
import logging
import re
import socket
from urllib.parse import unquote, urljoin, urlsplit

from bs4 import BeautifulSoup
import httpx

from app.config import Settings, get_settings
from app.parsers.base import visible_text
from app.parsers.blinkit import extract_blinkit_invoice_links
from app.parsers.pdf_parser import sanitize_pdf_filename

logger = logging.getLogger(__name__)

_PDF_MAGIC = b"%PDF-"
_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
_RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504})
_BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "ip6-localhost",
        "ip6-loopback",
        "metadata.google.internal",
        "metadata",
    }
)
_BLOCKED_HOST_SUFFIXES = (".localhost", ".local", ".internal", ".localdomain")

_CONTENT_DISPOSITION_STAR_RE = re.compile(
    r"filename\*\s*=\s*(?:UTF-8''|utf-8'')?\"?([^\";]+)\"?",
    re.IGNORECASE,
)
_CONTENT_DISPOSITION_PLAIN_RE = re.compile(
    r'filename\s*=\s*"?([^";]+)"?',
    re.IGNORECASE,
)
_META_REFRESH_URL_RE = re.compile(
    r"url\s*=\s*[\"']?([^\"'\s;>]+)",
    re.IGNORECASE,
)
_JS_REDIRECT_RE = re.compile(
    r"(?:window\.)?location(?:\.href)?\s*=\s*[\"']([^\"']+)[\"']|"
    r"(?:window\.)?location\.(?:replace|assign)\(\s*[\"']([^\"']+)[\"']\s*\)",
    re.IGNORECASE,
)
_SCRIPT_PDF_URL_RE = re.compile(
    r"[\"'](https?:\\?/\\?/[^\"'\s<>]+?\.pdf(?:\?[^\"'\s<>]*)?)[\"']",
    re.IGNORECASE,
)
_DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36 BillAnatomy/0.2"
    ),
    "Accept": "application/pdf,application/octet-stream,text/html;q=0.9,*/*;q=0.8",
}


class BlinkitInvoiceFetchError(Exception):
    """Raised when resolving or downloading a Blinkit linked invoice PDF fails."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


@dataclass(frozen=True, slots=True)
class FetchedBlinkitPDF:
    """Downloaded PDF payload and redirect telemetry from a Blinkit email link."""

    source_url: str
    final_url: str
    filename: str
    pdf_bytes: bytes
    sha256: str
    redirects_followed: int = 0


_NAT64_WELL_KNOWN_NETWORK = ipaddress.IPv6Network("64:ff9b::/96")


def _unwrap_embedded_ipv4(
    ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address,
) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    """Unwrap IPv4-mapped (::ffff:0:0/96) or RFC 6052 NAT64 (64:ff9b::/96) IPv6 addresses."""
    if isinstance(ip_obj, ipaddress.IPv6Address):
        if ip_obj.ipv4_mapped is not None:
            return ip_obj.ipv4_mapped
        if ip_obj in _NAT64_WELL_KNOWN_NETWORK:
            return ipaddress.IPv4Address(int(ip_obj) & 0xFFFFFFFF)
    return ip_obj


def _ensure_public_ip(ip_str: str) -> None:
    """Reject loopback, private, link-local, multicast, reserved, or unspecified IPs."""
    cleaned_ip = ip_str.split("%", 1)[0].strip("[]")
    ip_obj = ipaddress.ip_address(cleaned_ip)
    target = _unwrap_embedded_ipv4(ip_obj)
    if (
        target.is_private
        or target.is_loopback
        or target.is_link_local
        or target.is_multicast
        or target.is_reserved
        or target.is_unspecified
        or not target.is_global
    ):
        raise BlinkitInvoiceFetchError(
            f"Blocked non-public IP address '{ip_obj}' while resolving invoice link.",
            retryable=False,
        )


def _resolve_and_validate_host_ips(hostname: str, port: int) -> None:
    """Resolve DNS records for a hostname and ensure every address is globally routable."""
    try:
        addr_infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise BlinkitInvoiceFetchError(
            f"Unable to resolve invoice host '{hostname}': {exc}",
            retryable=True,
        ) from exc

    if not addr_infos:
        raise BlinkitInvoiceFetchError(
            f"DNS lookup returned no addresses for '{hostname}'.",
            retryable=True,
        )

    for info in addr_infos:
        sockaddr = info[4]
        if not sockaddr:
            continue
        _ensure_public_ip(str(sockaddr[0]))


async def validate_public_invoice_url(
    url: str,
    *,
    resolve_dns: bool = True,
) -> str:
    """Validate scheme, hostname, port, and public IP routing to prevent SSRF."""
    cleaned = url.strip()
    parsed = urlsplit(cleaned)
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"}:
        raise BlinkitInvoiceFetchError(
            f"Unsupported invoice URL scheme '{scheme or 'missing'}'.",
            retryable=False,
        )
    if parsed.username or parsed.password:
        raise BlinkitInvoiceFetchError(
            "Invoice URL must not contain embedded credentials.",
            retryable=False,
        )

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise BlinkitInvoiceFetchError("Invoice URL is missing a hostname.", retryable=False)

    if hostname in _BLOCKED_HOSTNAMES or hostname.endswith(_BLOCKED_HOST_SUFFIXES):
        raise BlinkitInvoiceFetchError(
            f"Blocked internal hostname '{hostname}' while resolving invoice link.",
            retryable=False,
        )

    try:
        port = parsed.port
    except ValueError as exc:
        raise BlinkitInvoiceFetchError("Invoice URL contains an invalid port.", retryable=False) from exc

    effective_port = port or (443 if scheme == "https" else 80)
    if effective_port not in {80, 443, 8080, 8443}:
        raise BlinkitInvoiceFetchError(
            f"Blocked non-standard port '{effective_port}' on invoice URL.",
            retryable=False,
        )

    try:
        _ensure_public_ip(hostname)
    except ValueError:
        # Hostname is a DNS name rather than an IP literal.
        if resolve_dns:
            await asyncio.to_thread(_resolve_and_validate_host_ips, hostname, effective_port)

    return cleaned


def _extract_filename_from_response(
    headers: httpx.Headers,
    final_url: str,
) -> str:
    """Derive a safe PDF filename from Content-Disposition header or URL path."""
    content_disposition = headers.get("content-disposition") or ""
    if content_disposition:
        star_match = _CONTENT_DISPOSITION_STAR_RE.search(content_disposition)
        if star_match:
            candidate = unquote(star_match.group(1)).strip()
            if candidate:
                return sanitize_pdf_filename(candidate)
        plain_match = _CONTENT_DISPOSITION_PLAIN_RE.search(content_disposition)
        if plain_match:
            candidate = unquote(plain_match.group(1)).strip()
            if candidate:
                return sanitize_pdf_filename(candidate)

    path = urlsplit(final_url).path
    basename = unquote(path.rsplit("/", 1)[-1]).strip() if path else ""
    if basename and basename.lower().endswith(".pdf"):
        return sanitize_pdf_filename(basename)
    return "blinkit_invoice.pdf"


def _extract_interstitial_pdf_urls(html_content: str, *, base_url: str) -> list[str]:
    """Extract PDF or redirect URLs from an intermediate HTML invoice viewer page."""
    urls: list[str] = []
    seen: set[str] = set()

    def _add(raw_target: str | None) -> None:
        if not raw_target:
            return
        candidate = unescape(raw_target).strip()
        if not candidate or candidate.startswith(("#", "javascript:", "mailto:", "tel:")):
            return
        resolved = urljoin(base_url, candidate)
        parsed = urlsplit(resolved)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
            return
        if resolved not in seen:
            seen.add(resolved)
            urls.append(resolved)

    soup = BeautifulSoup(html_content, "lxml")

    for meta in soup.find_all("meta"):
        http_equiv = str(meta.get("http-equiv") or "").strip().lower()
        if http_equiv == "refresh":
            content_val = str(meta.get("content") or "")
            refresh_match = _META_REFRESH_URL_RE.search(content_val)
            if refresh_match:
                _add(refresh_match.group(1))

    for tag in soup.find_all(["iframe", "embed", "object"]):
        src = tag.get("src") or tag.get("data")
        if src:
            _add(str(src))

    for script in soup.find_all("script"):
        script_text = script.string or script.get_text() or ""
        for js_match in _JS_REDIRECT_RE.finditer(script_text):
            target = js_match.group(1) or js_match.group(2)
            if target:
                _add(target)
        for pdf_match in _SCRIPT_PDF_URL_RE.finditer(script_text):
            raw_pdf = pdf_match.group(1).replace("\\/", "/")
            _add(raw_pdf)

    for anchor in soup.find_all("a", href=True):
        href = str(anchor.get("href") or "")
        text = visible_text(anchor, skip_strikethrough=False).lower()
        href_lower = href.lower()
        if (
            ".pdf" in href_lower
            or "invoice" in href_lower
            or "download" in text
            or "invoice" in text
            or "pdf" in text
        ):
            _add(href)

    return urls[:3]


async def _stream_bounded_get(
    client: httpx.AsyncClient,
    url: str,
    *,
    max_bytes: int,
) -> tuple[int, httpx.Headers, bytes]:
    """Perform a single GET without auto-redirects while capping response bytes."""
    async with client.stream(
        "GET",
        url,
        follow_redirects=False,
        headers=_DEFAULT_HEADERS,
    ) as response:
        if response.status_code in _REDIRECT_STATUSES:
            return response.status_code, response.headers, b""

        chunks: list[bytes] = []
        total = 0
        async for chunk in response.aiter_bytes():
            if not chunk:
                continue
            total += len(chunk)
            if total > max_bytes:
                raise BlinkitInvoiceFetchError(
                    f"Remote invoice payload exceeded {max_bytes // (1024 * 1024)} MB limit.",
                    retryable=False,
                )
            chunks.append(chunk)
        return response.status_code, response.headers, b"".join(chunks)


async def _fetch_single_url_with_retries(
    client: httpx.AsyncClient,
    url: str,
    *,
    max_bytes: int,
    max_retries: int,
) -> tuple[int, httpx.Headers, bytes]:
    """Fetch a single URL with exponential backoff on transient HTTP/network failures."""
    for attempt in range(max_retries + 1):
        try:
            status_code, headers, body = await _stream_bounded_get(
                client,
                url,
                max_bytes=max_bytes,
            )
        except (httpx.TimeoutException, httpx.ConnectError, httpx.RemoteProtocolError) as exc:
            if attempt >= max_retries:
                raise BlinkitInvoiceFetchError(
                    f"Timed out or failed connecting while downloading Blinkit invoice: {exc}",
                    retryable=True,
                ) from exc
            await asyncio.sleep(min(0.4 * (2**attempt), 4.0))
            continue
        except httpx.HTTPError as exc:
            raise BlinkitInvoiceFetchError(
                f"HTTP error while downloading Blinkit invoice: {exc}",
                retryable=False,
            ) from exc

        if status_code in _RETRYABLE_STATUSES:
            if attempt >= max_retries:
                raise BlinkitInvoiceFetchError(
                    f"Blinkit invoice link returned transient HTTP {status_code}.",
                    retryable=True,
                )
            await asyncio.sleep(min(0.4 * (2**attempt), 4.0))
            continue

        return status_code, headers, body

    raise BlinkitInvoiceFetchError("Exhausted retries downloading Blinkit invoice.", retryable=True)


async def fetch_pdf_from_url(
    url: str,
    *,
    settings: Settings | None = None,
    http_client: httpx.AsyncClient | None = None,
    resolve_dns: bool | None = None,
    _allow_interstitial: bool = True,
) -> FetchedBlinkitPDF:
    """Resolve HTTP redirects (and 1-hop HTML interstitials) to download a PDF invoice."""
    cfg = settings or get_settings()
    should_resolve_dns = (http_client is None) if resolve_dns is None else resolve_dns
    max_bytes = cfg.pdf_max_upload_bytes
    max_redirects = cfg.blinkit_invoice_max_redirects
    max_retries = min(cfg.sync_max_retries, 3)

    current_url = url.strip()
    visited: set[str] = set()
    redirects_followed = 0

    async def _run(client: httpx.AsyncClient) -> FetchedBlinkitPDF:
        nonlocal current_url, redirects_followed
        while True:
            validated_url = await validate_public_invoice_url(
                current_url,
                resolve_dns=should_resolve_dns,
            )
            if validated_url in visited:
                raise BlinkitInvoiceFetchError(
                    "Detected circular redirect while resolving Blinkit invoice link.",
                    retryable=False,
                )
            visited.add(validated_url)

            status_code, headers, payload = await _fetch_single_url_with_retries(
                client,
                validated_url,
                max_bytes=max_bytes,
                max_retries=max_retries,
            )

            if status_code in _REDIRECT_STATUSES:
                location = headers.get("location")
                if not location:
                    raise BlinkitInvoiceFetchError(
                        f"Redirect HTTP {status_code} missing Location header.",
                        retryable=False,
                    )
                redirects_followed += 1
                if redirects_followed > max_redirects:
                    raise BlinkitInvoiceFetchError(
                        f"Exceeded maximum {max_redirects} redirects resolving Blinkit invoice.",
                        retryable=False,
                    )
                current_url = urljoin(validated_url, location.strip())
                continue

            if status_code >= 400:
                body_hint = payload[:1024].decode("utf-8", errors="ignore")
                if "ExpiredToken" in body_hint or "Request has expired" in body_hint:
                    raise BlinkitInvoiceFetchError(
                        f"Blinkit invoice link returned HTTP {status_code} (pre-signed URL expired).",
                        retryable=False,
                    )
                raise BlinkitInvoiceFetchError(
                    f"Blinkit invoice URL returned HTTP {status_code}.",
                    retryable=False,
                )

            if _PDF_MAGIC in payload[:1024]:
                filename = _extract_filename_from_response(headers, validated_url)
                sha256 = hashlib.sha256(payload).hexdigest()
                return FetchedBlinkitPDF(
                    source_url=url.strip(),
                    final_url=validated_url,
                    filename=filename,
                    pdf_bytes=payload,
                    sha256=sha256,
                    redirects_followed=redirects_followed,
                )

            content_type = (headers.get("content-type") or "").lower()
            is_html = "html" in content_type or b"<html" in payload[:1024].lower() or b"<meta" in payload[:1024].lower()
            if _allow_interstitial and is_html and payload:
                html_text = payload[:512_000].decode("utf-8", errors="replace")
                nested_urls = _extract_interstitial_pdf_urls(html_text, base_url=validated_url)
                for nested in nested_urls:
                    if nested in visited:
                        continue
                    try:
                        fetched = await fetch_pdf_from_url(
                            nested,
                            settings=cfg,
                            http_client=client,
                            resolve_dns=should_resolve_dns,
                            _allow_interstitial=False,
                        )
                        return FetchedBlinkitPDF(
                            source_url=url.strip(),
                            final_url=fetched.final_url,
                            filename=fetched.filename,
                            pdf_bytes=fetched.pdf_bytes,
                            sha256=fetched.sha256,
                            redirects_followed=redirects_followed + 1 + fetched.redirects_followed,
                        )
                    except BlinkitInvoiceFetchError:
                        continue

            raise BlinkitInvoiceFetchError(
                "Blinkit invoice link did not resolve to a PDF document.",
                retryable=False,
            )

    if http_client is not None:
        return await _run(http_client)

    timeout = httpx.Timeout(cfg.blinkit_invoice_fetch_timeout_seconds)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as owned_client:
        return await _run(owned_client)


async def fetch_blinkit_invoice_pdf_from_email(
    html_content: str | None,
    text_content: str | None = None,
    *,
    settings: Settings | None = None,
    http_client: httpx.AsyncClient | None = None,
    resolve_dns: bool | None = None,
) -> tuple[FetchedBlinkitPDF | None, str | None, bool]:
    """Extract Blinkit email invoice links and fetch the first valid redirected PDF.

    Returns ``(fetched_pdf, error_message, retryable)``.
    """
    cfg = settings or get_settings()
    if not cfg.blinkit_fetch_invoice_links:
        return None, None, False

    candidates = extract_blinkit_invoice_links(
        html_content,
        text_content,
        max_links=cfg.blinkit_invoice_max_candidate_links,
    )
    if not candidates:
        return None, None, False

    last_error: str | None = None
    any_retryable = False
    should_resolve_dns = (http_client is None) if resolve_dns is None else resolve_dns

    async def _try_candidates(client: httpx.AsyncClient) -> tuple[FetchedBlinkitPDF | None, str | None, bool]:
        nonlocal last_error, any_retryable
        for candidate_url in candidates:
            try:
                fetched = await fetch_pdf_from_url(
                    candidate_url,
                    settings=cfg,
                    http_client=client,
                    resolve_dns=should_resolve_dns,
                )
                return fetched, None, False
            except BlinkitInvoiceFetchError as exc:
                last_error = str(exc)
                any_retryable = any_retryable or exc.retryable
                logger.warning(
                    "Failed fetching Blinkit invoice PDF from link '%s': %s",
                    candidate_url[:180],
                    exc,
                )
        return None, last_error, any_retryable

    if http_client is not None:
        return await _try_candidates(http_client)

    timeout = httpx.Timeout(cfg.blinkit_invoice_fetch_timeout_seconds)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as owned_client:
        return await _try_candidates(owned_client)
