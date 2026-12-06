"""Unit tests for Blinkit email invoice link extraction, SSRF guards, and redirect PDF fetching."""

from __future__ import annotations

import socket

import httpx
import pytest

from app.config import Settings
from app.parsers.blinkit import extract_blinkit_invoice_links
from app.services.blinkit_invoice import (
    BlinkitInvoiceFetchError,
    fetch_blinkit_invoice_pdf_from_email,
    fetch_pdf_from_url,
    validate_public_invoice_url,
)
from tests.pdf_fixtures import make_text_pdf


@pytest.fixture
def fetcher_settings() -> Settings:
    """Return isolated Settings for Blinkit link scraper tests."""
    return Settings(
        _env_file=None,
        environment="development",
        sync_max_retries=1,
        pdf_max_upload_bytes=1024 * 1024,
        blinkit_invoice_max_redirects=5,
        blinkit_invoice_max_candidate_links=4,
    )


def test_extract_blinkit_invoice_links_ranks_and_excludes_noise() -> None:
    """Candidate link extractor prioritizes invoice/PDF links and ignores noise/unsubscribe URLs."""
    html = """
    <html><body>
      <p>Hi there, your Blinkit order is delivered.</p>
      <a href="https://blinkit.com">Shop now</a>
      <a href="https://blinkit.com/unsubscribe?u=123">Unsubscribe</a>
      <a href="https://instagram.com/letsblinkit">Follow us</a>
      <a href="https://blinkit.com/orders/BLK-551">View Order</a>
      <a href="https://trk.blinkit.com/ls/click?upn=invoice-token-1">Download Tax Invoice</a>
      <a href="https://cdn.blinkit.com/invoices/BLK-551.pdf"><img alt="Download PDF Invoice" src="btn.png"/></a>
      <a href="https://blinkit.com/privacy">Privacy Policy</a>
    </body></html>
    """
    links = extract_blinkit_invoice_links(html)
    assert len(links) >= 2
    assert links[0] == "https://cdn.blinkit.com/invoices/BLK-551.pdf"
    assert links[1] == "https://trk.blinkit.com/ls/click?upn=invoice-token-1"
    assert all("unsubscribe" not in url for url in links)
    assert all("instagram.com" not in url for url in links)
    assert all("privacy" not in url for url in links)
    assert "https://blinkit.com" not in links

    plain_text = (
        "Thank you for ordering from Blinkit!\n"
        "Download your invoice here: https://click.blinkit.com/u/998811?sig=abc,\n"
        "Questions? Visit https://blinkit.com/help\n"
    )
    plain_links = extract_blinkit_invoice_links(None, plain_text)
    assert plain_links == ["https://click.blinkit.com/u/998811?sig=abc"]


async def test_ssrf_protection_blocks_private_hosts_ports_and_dns_rebinding(
    fetcher_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SSRF validator rejects loopback, link-local, private IPs, credentials, bad schemes, and private redirects."""
    blocked_urls = [
        "file:///etc/passwd",
        "ftp://blinkit.com/invoice.pdf",
        "https://user:pass@blinkit.com/invoice.pdf",
        "http://localhost:8000/invoice.pdf",
        "http://127.0.0.1/invoice.pdf",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.12/invoice.pdf",
        "http://[::1]/invoice.pdf",
        "http://[::ffff:127.0.0.1]/invoice.pdf",
        "https://blinkit.com:27017/invoice.pdf",
        "http://metadata.google.internal/computeMetadata/v1/",
    ]
    for bad_url in blocked_urls:
        with pytest.raises(BlinkitInvoiceFetchError):
            await validate_public_invoice_url(bad_url, resolve_dns=False)

    # DNS lookup returning private IP must also be rejected
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *_args, **_kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.20.30.40", 443))],
    )
    with pytest.raises(BlinkitInvoiceFetchError, match="non-public IP"):
        await validate_public_invoice_url("https://rebind.blinkit.com/invoice.pdf", resolve_dns=True)

    # Public URL redirecting to internal metadata endpoint must be aborted before hitting target
    seen_urls: list[str] = []

    def _redirect_to_internal(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        return httpx.Response(
            302,
            headers={"Location": "http://169.254.169.254/latest/meta-data/"},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(_redirect_to_internal)) as client:
        with pytest.raises(BlinkitInvoiceFetchError, match="non-public IP"):
            await fetch_pdf_from_url(
                "https://trk.blinkit.com/ls/click?upn=ssrf",
                settings=fetcher_settings,
                http_client=client,
                resolve_dns=False,
            )
    assert seen_urls == ["https://trk.blinkit.com/ls/click?upn=ssrf"]


async def test_fetch_pdf_follows_redirect_chain_and_html_interstitials(
    fetcher_settings: Settings,
) -> None:
    """Fetcher follows 301/302 redirect chains and HTML meta/iframe/script viewers to download PDF bytes."""
    pdf_payload = make_text_pdf(["Blinkit", "Order ID: BLK-RED-1", "Grand Total: ₹199.00"])

    def _redirect_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://trk.blinkit.com/ls/click?upn=step1":
            return httpx.Response(302, headers={"Location": "https://api.blinkit.com/v1/invoice/BLK-RED-1"})
        if url == "https://api.blinkit.com/v1/invoice/BLK-RED-1":
            return httpx.Response(301, headers={"Location": "/files/download?id=BLK-RED-1"})
        if url == "https://api.blinkit.com/files/download?id=BLK-RED-1":
            return httpx.Response(
                200,
                headers={
                    "Content-Type": "application/pdf",
                    "Content-Disposition": 'attachment; filename="Blinkit_Tax_Invoice_BLK-RED-1.pdf"',
                },
                content=pdf_payload,
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(_redirect_handler)) as client:
        fetched = await fetch_pdf_from_url(
            "https://trk.blinkit.com/ls/click?upn=step1",
            settings=fetcher_settings,
            http_client=client,
        )

    assert fetched.redirects_followed == 2
    assert fetched.final_url == "https://api.blinkit.com/files/download?id=BLK-RED-1"
    assert fetched.filename == "Blinkit_Tax_Invoice_BLK-RED-1.pdf"
    assert fetched.pdf_bytes == pdf_payload

    # HTML viewer page using <meta http-equiv="refresh"> and JS JSON URL
    def _interstitial_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://blinkit.com/invoice/view/77":
            return httpx.Response(
                200,
                headers={"Content-Type": "text/html; charset=utf-8"},
                text=(
                    '<html><head><meta http-equiv="refresh" content="0;url=https://cdn.blinkit.com/pdfs/BLK-77.pdf"></head>'
                    "<body>Preparing invoice...</body></html>"
                ),
            )
        if url == "https://cdn.blinkit.com/pdfs/BLK-77.pdf":
            return httpx.Response(
                200,
                headers={"Content-Type": "application/pdf"},
                content=pdf_payload,
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(_interstitial_handler)) as client:
        fetched_interstitial = await fetch_pdf_from_url(
            "https://blinkit.com/invoice/view/77",
            settings=fetcher_settings,
            http_client=client,
        )
    assert fetched_interstitial.final_url == "https://cdn.blinkit.com/pdfs/BLK-77.pdf"
    assert fetched_interstitial.filename == "BLK-77.pdf"
    assert fetched_interstitial.pdf_bytes == pdf_payload

    # HTML viewer page using <script> JSON pdfUrl / window.location.replace and <iframe>
    def _js_iframe_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://blinkit.com/invoice/js-viewer":
            return httpx.Response(
                200,
                headers={"Content-Type": "text/html"},
                text=(
                    '<html><body><script>window.__DATA__ = {"pdfUrl":"https:\\/\\/cdn.blinkit.com\\/pdfs\\/BLK-JS.pdf"};</script>'
                    '<iframe src="/embed/fallback.pdf"></iframe></body></html>'
                ),
            )
        if url == "https://cdn.blinkit.com/pdfs/BLK-JS.pdf":
            return httpx.Response(200, headers={"Content-Type": "application/pdf"}, content=pdf_payload)
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(_js_iframe_handler)) as client:
        fetched_js = await fetch_pdf_from_url(
            "https://blinkit.com/invoice/js-viewer",
            settings=fetcher_settings,
            http_client=client,
        )
    assert fetched_js.final_url == "https://cdn.blinkit.com/pdfs/BLK-JS.pdf"
    assert fetched_js.pdf_bytes == pdf_payload


async def test_fetch_pdf_retries_transient_errors_and_handles_limits(
    fetcher_settings: Settings,
) -> None:
    """Fetcher retries transient 503 responses, stops circular redirects, and enforces size limits."""
    pdf_payload = make_text_pdf(["Blinkit", "Grand Total: ₹125.00"])
    attempts = 0

    def _flaky_handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        url = str(request.url)
        if url == "https://blinkit.com/invoice/flaky":
            attempts += 1
            if attempts == 1:
                return httpx.Response(503, text="Try again")
            return httpx.Response(200, headers={"Content-Type": "application/pdf"}, content=pdf_payload)
        if url == "https://blinkit.com/loop-a":
            return httpx.Response(302, headers={"Location": "https://blinkit.com/loop-b"})
        if url == "https://blinkit.com/loop-b":
            return httpx.Response(302, headers={"Location": "https://blinkit.com/loop-a"})
        if url == "https://blinkit.com/huge.pdf":
            return httpx.Response(
                200,
                headers={"Content-Type": "application/pdf"},
                content=b"%PDF-1.4\n" + (b"x" * (fetcher_settings.pdf_max_upload_bytes + 512)),
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(_flaky_handler)) as client:
        email_html = '<a href="https://blinkit.com/invoice/flaky">Download Invoice</a>'
        fetched, err, retryable = await fetch_blinkit_invoice_pdf_from_email(
            email_html,
            settings=fetcher_settings,
            http_client=client,
        )
        assert err is None
        assert retryable is False
        assert fetched is not None
        assert attempts == 2

        with pytest.raises(BlinkitInvoiceFetchError, match="circular redirect"):
            await fetch_pdf_from_url(
                "https://blinkit.com/loop-a",
                settings=fetcher_settings,
                http_client=client,
            )

        with pytest.raises(BlinkitInvoiceFetchError, match="exceeded"):
            await fetch_pdf_from_url(
                "https://blinkit.com/huge.pdf",
                settings=fetcher_settings,
                http_client=client,
            )


async def test_ssrf_nat64_unwrapping_and_expired_presigned_error(
    fetcher_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RFC 6052 NAT64 public IPv4 is allowed while wrapped private IPs and ExpiredToken responses fail safely."""
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *_args, **_kwargs: [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("64:ff9b::305:9364", 443, 0, 0))],
    )
    validated = await validate_public_invoice_url(
        "https://blinkit-invoicing-service.s3.ap-southeast-1.amazonaws.com/invoice.pdf",
        resolve_dns=True,
    )
    assert validated.startswith("https://blinkit-invoicing-service.s3.ap-southeast-1.amazonaws.com/")

    for private_nat64 in ("64:ff9b::7f00:1", "64:ff9b::a9fe:a9fe", "64:ff9b::a14:1e28"):
        monkeypatch.setattr(
            socket,
            "getaddrinfo",
            lambda *_args, ip=private_nat64, **_kwargs: [
                (socket.AF_INET6, socket.SOCK_STREAM, 6, "", (ip, 443, 0, 0))
            ],
        )
        with pytest.raises(BlinkitInvoiceFetchError, match="non-public IP"):
            await validate_public_invoice_url("https://rebind-nat64.blinkit.com/inv.pdf", resolve_dns=True)

    expired_xml = b'<?xml version="1.0"?><Error><Code>ExpiredToken</Code><Message>Expired</Message></Error>'
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(400, headers={"Content-Type": "application/xml"}, content=expired_xml)
        )
    ) as client:
        with pytest.raises(BlinkitInvoiceFetchError, match="pre-signed URL expired") as exc_info:
            await fetch_pdf_from_url(
                "https://blinkit-invoicing-service.s3.ap-southeast-1.amazonaws.com/expired.pdf",
                settings=fetcher_settings,
                http_client=client,
                resolve_dns=False,
            )
        assert exc_info.value.retryable is False
