"""Tests for Uber email 'Download PDF' link extraction and SSRF-safe resolution."""

from __future__ import annotations

import httpx
import pytest

from app.config import Settings
from app.services.uber_receipt import extract_uber_pdf_links, resolve_uber_receipt_pdf
from tests.pdf_fixtures import make_text_pdf


@pytest.fixture
def uber_settings() -> Settings:
    return Settings(_env_file=None, environment="development")


def test_extract_uber_pdf_links_matches_icon_wrapper_download_pdf() -> None:
    """Real Uber templates place 'Download PDF' on the button cell while <a> wraps only an icon."""
    html = """
    <html><body>
      <table>
        <tr>
          <td>Download the receipt in a PDF format</td>
          <td>
            <span>Download PDF</span>
            <a href="https://click.uber.com/f/a/abc123~~"><img src="icon.png" alt=""></a>
          </td>
        </tr>
        <tr>
          <td><a href="https://click.uber.com/f/a/trips~~">My trips</a></td>
          <td><a href="https://click.uber.com/f/a/privacy~~">Privacy Policy</a></td>
        </tr>
      </table>
    </body></html>
    """
    links = extract_uber_pdf_links(html)
    assert len(links) == 2
    assert links[0].url == "https://click.uber.com/f/a/abc123~~"
    assert links[0].priority == 4
    assert links[1].url == "https://click.uber.com/f/a/trips~~"


async def test_resolve_uber_receipt_pdf_handles_auth_gate_and_direct_pdf(
    uber_settings: Settings,
) -> None:
    """Follows tracker redirects to canonical riders.uber.com PDF URL when auth-gated, or downloads open PDFs."""
    html = """
    <html><body>
      <td>
        <a href="https://click.uber.com/f/a/pdf-btn"></a>
        <span>Download PDF</span>
      </td>
    </body></html>
    """
    direct_trip_url = "https://riders.uber.com/trips/b203d691-d41b-4311-b5df-f31bb77ad8f9/receipt?contentType=PDF"
    auth_url = (
        "https://auth.uber.com/v2/?next_url="
        "https%3A%2F%2Friders.uber.com%2Ftrips%2Fb203d691-d41b-4311-b5df-f31bb77ad8f9%2Freceipt%3FcontentType%3DPDF"
    )

    def _auth_transport(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://click.uber.com/f/a/pdf-btn":
            return httpx.Response(302, headers={"Location": direct_trip_url})
        if url == direct_trip_url:
            return httpx.Response(302, headers={"Location": auth_url})
        return httpx.Response(403, text="Just a moment...")

    async with httpx.AsyncClient(transport=httpx.MockTransport(_auth_transport)) as client:
        res_auth = await resolve_uber_receipt_pdf(
            html,
            settings=uber_settings,
            http_client=client,
            resolve_dns=False,
        )
    assert res_auth is not None
    assert res_auth.requires_auth is True
    assert res_auth.pdf_bytes is None
    assert res_auth.direct_pdf_url == direct_trip_url
    assert res_auth.email_button_url == "https://click.uber.com/f/a/pdf-btn"

    open_pdf = make_text_pdf(["Uber Auto Trip Receipt", "Total ₹168.68"])

    def _pdf_transport(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://click.uber.com/f/a/pdf-btn":
            return httpx.Response(302, headers={"Location": direct_trip_url})
        if str(request.url) == direct_trip_url:
            return httpx.Response(
                200,
                headers={"Content-Type": "application/pdf"},
                content=open_pdf,
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(_pdf_transport)) as client:
        res_open = await resolve_uber_receipt_pdf(
            html,
            settings=uber_settings,
            http_client=client,
            resolve_dns=False,
        )
    assert res_open is not None
    assert res_open.requires_auth is False
    assert res_open.pdf_bytes == open_pdf
    assert res_open.sha256 is not None
    assert res_open.direct_pdf_url == direct_trip_url


async def test_resolve_uber_receipt_pdf_blocks_private_ssrf_targets(
    uber_settings: Settings,
) -> None:
    """Localhost and private IPs embedded in Uber-labeled links are rejected."""
    html = '<a href="http://127.0.0.1/receipt.pdf">Download PDF</a>'
    assert await resolve_uber_receipt_pdf(html, settings=uber_settings, resolve_dns=False) is None
