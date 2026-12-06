"""Unit tests for SERVICE_CATALOG sender classification and parser registry."""

from __future__ import annotations

from datetime import datetime

import pytest

from app.models.bill import Bill
from app.parsers.registry import (
    build_gmail_sender_query,
    classify_email,
    extract_sender_email,
    find_parser_for_email,
    get_active_catalog_services,
    get_known_senders,
    get_parser,
    list_registered_services,
    register_default_parsers,
    register_parser,
    unregister_parser,
)


def test_active_senders_exclude_wave2_coming_soon_services() -> None:
    """Active sender lookup includes Wave 1 services only while Wave 2 stays disabled."""
    active_ids = {svc.id.value for svc in get_active_catalog_services()}
    assert active_ids == {"zomato", "uber", "blinkit", "district"}

    active_senders = get_known_senders(active_only=True)
    assert "no-reply@zomato.com" in active_senders
    assert "noreply@uber.com" in active_senders
    assert "no-reply@blinkit.com" in active_senders
    assert "noreply@district.in" in active_senders
    assert "noreply@swiggy.in" not in active_senders
    assert "no-reply@rapido.bike" not in active_senders
    assert "noreply@bookmyshow.com" not in active_senders

    all_senders = get_known_senders(active_only=False)
    assert "noreply@swiggy.in" in all_senders
    assert "no-reply@rapido.bike" in all_senders
    assert "tickets@bookmyshow.com" in all_senders


def test_extract_sender_email_handles_display_names_and_rfc2047() -> None:
    """Sender parser handles display names, quotes, angles, and MIME-encoded names."""
    assert extract_sender_email('"Zomato Orders" <No-Reply@Zomato.com>') == "no-reply@zomato.com"
    assert extract_sender_email("Uber Receipts <uber.india@uber.com>") == "uber.india@uber.com"
    assert extract_sender_email("noreply@blinkit.com") == "noreply@blinkit.com"
    assert (
        extract_sender_email("=?UTF-8?B?Wm9tYXRv?= <order@zomato.com>")
        == "order@zomato.com"
    )
    assert extract_sender_email("not-an-email") == ""


def test_classify_email_distinguishes_active_wave2_and_promos() -> None:
    """Exact known senders, domain receipt subjects, PDF hints, and Wave 2 exclusions behave accurately."""
    zomato = classify_email("Zomato <no-reply@zomato.com>", "Order summary")
    assert zomato is not None
    assert zomato.service == "zomato"
    assert zomato.vertical == "food"
    assert zomato.match_reason == "exact_sender"
    assert zomato.is_active is True

    uber_domain_receipt = classify_email(
        "Uber Receipts <receipts@uber.com>",
        "Your Tuesday evening trip receipt",
    )
    assert uber_domain_receipt is not None
    assert uber_domain_receipt.service == "uber"
    assert uber_domain_receipt.match_reason == "domain_receipt"

    promo = classify_email("Zomato <offers@zomato.com>", "Flat 60% OFF cravings tonight!")
    assert promo is None

    blinkit_subdomain = classify_email(
        "Blinkit Orders <orders@mail.blinkit.com>",
        "Download your Blinkit order invoice",
    )
    assert blinkit_subdomain is not None
    assert blinkit_subdomain.service == "blinkit"
    assert blinkit_subdomain.match_reason == "domain_receipt"

    blinkit_promo = classify_email(
        "Blinkit <offers@blinkit.com>",
        "Flat 50% OFF cravings on Blinkit!",
    )
    assert blinkit_promo is None

    blinkit_via_zomato = classify_email(
        "Zomato <no-reply@zomato.com>",
        "Your Blinkit order invoice #BLK-101",
    )
    assert blinkit_via_zomato is not None
    assert blinkit_via_zomato.service == "blinkit"

    forwarded_blinkit = classify_email(
        "Saksham User <user@example.com>",
        "Blinkit RetailForwardOrder_4208871439_merged.pdf",
    )
    assert forwarded_blinkit is not None
    assert forwarded_blinkit.service == "blinkit"
    assert forwarded_blinkit.match_reason == "subject_receipt"

    assert (
        classify_email(
            "Amazon Pay India <no-reply@amazonpay.in>",
            "Your payment of ₹ 408.0 to Blinkit. was successful",
        )
        is None
    )
    assert (
        classify_email(
            "Internshala <student@mail.internshala.com>",
            "Update: Blinkit posted internships",
        )
        is None
    )

    pdf_hint = classify_email(
        "Billing <billing@district.in>",
        "Confirmation",
        has_pdf=True,
    )
    assert pdf_hint is not None
    assert pdf_hint.service == "district"

    swiggy_active = classify_email("Swiggy <noreply@swiggy.in>", "Your Swiggy order")
    assert swiggy_active is None

    swiggy_all = classify_email(
        "Swiggy <noreply@swiggy.in>",
        "Your Swiggy order",
        active_only=False,
    )
    assert swiggy_all is not None
    assert swiggy_all.service == "swiggy"
    assert swiggy_all.is_active is False


def test_build_gmail_sender_query_formats_wave1_senders_and_overrides() -> None:
    """Gmail query builder includes active Wave 1 addresses and rejects invalid days_back."""
    query = build_gmail_sender_query(days_back=90)
    assert "from:(" in query
    assert "no-reply@zomato.com" in query
    assert "noreply@uber.com" in query
    assert "no-reply@blinkit.com" in query
    assert "subject:(blinkit (" in query
    assert "noreply@district.in" in query
    assert "noreply@swiggy.in" not in query
    assert query.endswith("newer_than:90d")

    assert build_gmail_sender_query(custom_query="from:custom@example.com") == "from:custom@example.com"

    with pytest.raises(ValueError, match="days_back"):
        build_gmail_sender_query(days_back=0)


async def test_parser_registry_registers_wave1_parsers_and_routes_emails() -> None:
    """PR 5 registers all 4 Wave 1 HTML parsers by default and routes transactional emails."""
    assert list_registered_services() == ["blinkit", "district", "uber", "zomato"]

    zomato_parser = await find_parser_for_email(
        "Zomato <no-reply@zomato.com>",
        "Your Zomato order from Biryani Blues",
    )
    assert zomato_parser is not None
    assert zomato_parser.service_name == "zomato"

    # OTP / promo / Wave 2 emails do not route to any Wave 1 parser
    assert (
        await find_parser_for_email(
            "Zomato <no-reply@zomato.com>",
            "Your Zomato verification OTP is 123456",
        )
        is None
    )
    assert (
        await find_parser_for_email(
            "Swiggy <noreply@swiggy.in>",
            "Your Swiggy order summary",
        )
        is None
    )

    class _DummyParser:
        service_name = "zomato"
        vertical = "food"

        async def can_parse(self, sender: str, subject: str) -> bool:
            return "zomato" in sender.lower()

        async def parse(
            self, html_content: str, subject: str, received_at: datetime
        ) -> Bill | None:
            return None

    dummy = _DummyParser()
    register_parser(dummy)
    try:
        assert get_parser("Zomato") is dummy
        unregister_parser("zomato")
        assert list_registered_services() == ["blinkit", "district", "uber"]
    finally:
        register_default_parsers()

    assert list_registered_services() == ["blinkit", "district", "uber", "zomato"]
