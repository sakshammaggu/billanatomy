"""Tests for dynamic /api/status introspection across DB, OAuth, catalog, parsers, and routes."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock

import httpx
import pytest
from beanie import init_beanie
from cryptography.fernet import Fernet

from app.config import Settings
from app.database import DatabaseManager
from app.main import create_app
from app.models import (
    DOCUMENT_MODELS,
    Bill,
    BillCharges,
    BillItem,
    DetailLevel,
    Merchant,
    OAuthCredential,
    ProcessedEmail,
    ProcessedEmailStatus,
    SourceType,
)
from app.services import status_service
from app.utils.crypto import encrypt_secret
from tests.fake_mongo import InMemoryAsyncDatabase


@pytest.fixture
def status_settings() -> Settings:
    """Return isolated Settings for status introspection tests."""
    return Settings(
        _env_file=None,
        environment="development",
        google_client_id="cid-status.apps.googleusercontent.com",
        google_client_secret="csec-status",
        google_redirect_uri="http://localhost:8000/api/auth/google/callback",
        token_encryption_key=Fernet.generate_key().decode("ascii"),
        jwt_secret="status-jwt-secret",
    )


@pytest.fixture
async def initialized_status_db() -> InMemoryAsyncDatabase:
    """Initialize Beanie ODM with an isolated in-memory MongoDB."""
    db = InMemoryAsyncDatabase()
    await init_beanie(database=db, document_models=DOCUMENT_MODELS)  # type: ignore[arg-type]
    return db


@pytest.fixture
async def status_client(
    status_settings: Settings,
    initialized_status_db: InMemoryAsyncDatabase,
) -> tuple[httpx.AsyncClient, DatabaseManager]:
    """Yield an async httpx client bound to FastAPI with initialized fake DB."""
    manager = DatabaseManager()
    manager._database = initialized_status_db  # type: ignore[assignment]
    manager._beanie_initialized = True
    manager.connect = AsyncMock(return_value=initialized_status_db)  # type: ignore[method-assign]
    manager.disconnect = AsyncMock(return_value=None)  # type: ignore[method-assign]
    manager.ping = AsyncMock(return_value=True)  # type: ignore[method-assign]

    app = create_app(status_settings, manager=manager)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        yield client, manager


async def test_status_reports_live_catalog_features_and_empty_db_counts(
    status_client: tuple[httpx.AsyncClient, DatabaseManager],
) -> None:
    """GET /api/status dynamically inspects routes, parsers, catalog, and empty DB counts."""
    client, _ = status_client
    resp = await client.get("/api/status")
    assert resp.status_code == 200
    data = resp.json()

    assert data["overall_status"] == "healthy"
    assert data["summary"]["verticals_total"] == 8
    assert data["summary"]["services_total"] == 8
    assert data["summary"]["services_parsers_ready"] == 4
    assert data["database_collections"]["bills"] == 0

    services_by_id = {item["id"]: item for item in data["services"]}
    assert services_by_id["zomato"]["rollout_status"] == "active"
    assert services_by_id["zomato"]["parser_ready"] is True
    assert services_by_id["zomato"]["operational_status"] == "awaiting_sync"
    assert services_by_id["swiggy"]["rollout_status"] == "coming_soon"
    assert services_by_id["swiggy"]["operational_status"] == "coming_soon"

    features_by_id = {item["id"]: item for item in data["features"]}
    assert features_by_id["core_health"]["status"] == "live"
    assert features_by_id["gmail_oauth"]["status"] == "live"
    assert features_by_id["live_system_status"]["status"] == "live"
    assert features_by_id["email_sync_engine"]["status"] == "partial"
    assert features_by_id["html_email_parsers"]["status"] == "live"
    assert features_by_id["pdf_parser"]["status"] == "live"
    assert "active" in features_by_id["pdf_parser"]["summary"].lower()
    assert features_by_id["bills_crud_api"]["status"] == "live"
    assert features_by_id["hidden_costs"]["status"] == "live"
    assert features_by_id["hidden_costs"]["href"] == "/hidden-costs"
    assert features_by_id["user_reviews_ratings"]["status"] == "live"
    assert features_by_id["filtering_search"]["status"] == "live"

    verticals_by_id = {item["id"]: item for item in data["verticals"]}
    assert verticals_by_id["food"]["operational_status"] == "operational"
    assert verticals_by_id["food"]["api_ready"] is True


async def test_status_reflects_live_bills_emails_merchants_and_gmail_connection(
    status_client: tuple[httpx.AsyncClient, DatabaseManager],
    status_settings: Settings,
) -> None:
    """Live DB writes to bills, emails, merchants, and OAuthCredential update /api/status immediately."""
    client, _ = status_client

    await OAuthCredential(
        provider="google_gmail",
        account_email="live.user@gmail.com",
        encrypted_refresh_token=encrypt_secret("refresh-live", status_settings),
        scopes=["https://www.googleapis.com/auth/gmail.readonly"],
    ).insert()

    await Merchant(
        raw_name="Biryani Blues",
        canonical_name="Biryani Blues",
        service="zomato",
        vertical="food",
    ).insert()

    await ProcessedEmail(
        gmail_message_id="msg-1",
        sender="no-reply@zomato.com",
        subject="Your Zomato order",
        received_at=datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc),
        service_detected="zomato",
        status=ProcessedEmailStatus.PROCESSED,
    ).insert()

    await Bill(
        source_service="zomato",
        vertical="food",
        order_ref="Z1",
        merchant_name="Biryani Blues",
        order_date=datetime(2026, 12, 1, 13, 0, tzinfo=timezone.utc),
        items=[BillItem(name="Biryani", quantity=1, unit_price=300.0, line_total=300.0)],
        charges=BillCharges(delivery_fee=30.0),
        total_paid=330.0,
        detail_level=DetailLevel.FULL,
        source_type=SourceType.EMAIL,
        source_email_id="msg-1",
        is_reviewed=True,
        user_rating=5,
    ).insert()
    await Bill(
        source_service="uber",
        vertical="rides",
        order_ref="U1",
        merchant_name="Uber Auto",
        order_date=datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc),
        total_paid=145.5,
        detail_level=DetailLevel.TOTALS_ONLY,
        source_type=SourceType.MANUAL,
    ).insert()

    resp = await client.get("/api/status")
    assert resp.status_code == 200
    data = resp.json()

    assert data["database_collections"]["bills"] == 2
    assert data["database_collections"]["reviewed_bills"] == 1
    assert data["database_collections"]["processed_emails"] == 1
    assert data["database_collections"]["merchants"] == 1
    assert data["database_collections"]["oauth_credentials"] == 1
    assert data["summary"]["verticals_with_data"] == 2

    infra_by_id = {item["id"]: item for item in data["infrastructure"]}
    assert infra_by_id["gmail_oauth"]["status"] == "operational"
    assert "live.user@gmail.com" in infra_by_id["gmail_oauth"]["summary"]

    detail_by_id = {item["id"]: item["bill_count"] for item in data["detail_levels"]}
    assert detail_by_id == {"full": 1, "totals_only": 1, "parsed_needs_check": 0}

    services_by_id = {item["id"]: item for item in data["services"]}
    assert services_by_id["zomato"]["bill_count"] == 1
    assert services_by_id["zomato"]["total_spend"] == 330.0
    assert services_by_id["zomato"]["processed_email_count"] == 1
    assert services_by_id["uber"]["bill_count"] == 1
    assert services_by_id["uber"]["total_spend"] == 145.5

    features_by_id = {item["id"]: item for item in data["features"]}
    assert features_by_id["email_sync_engine"]["status"] == "live"


async def test_status_introspects_newly_added_parsers_and_routes_dynamically(
    status_settings: Settings,
    initialized_status_db: InMemoryAsyncDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When parsers and routes are mounted, status transitions automatically without static flags."""
    manager = DatabaseManager()
    manager._database = initialized_status_db  # type: ignore[assignment]
    manager._beanie_initialized = True
    manager.ping = AsyncMock(return_value=True)  # type: ignore[method-assign]

    await OAuthCredential(
        provider="google_gmail",
        account_email="ready@gmail.com",
        encrypted_refresh_token=encrypt_secret("refresh-ready", status_settings),
        scopes=["https://www.googleapis.com/auth/gmail.readonly"],
    ).insert()

    monkeypatch.setattr(status_service, "_detect_registered_parsers", lambda: ({"zomato"}, True))

    result = await status_service.get_system_status(
        status_settings,
        manager,
        registered_routes={
            "/api/health",
            "/api/status",
            "/api/auth/google/url",
            "/api/auth/google/callback",
            "/api/auth/status",
            "/api/auth/disconnect",
            "/api/sync/trigger",
            "/api/sync/status",
            "/api/sync/progress",
            "/api/bills",
            "/api/bills/{bill_id}",
            "/api/bills/stats/overview",
            "/api/bills/stats/food",
            "/api/bills/stats/fees",
        },
    )

    services_by_id = {item.id: item for item in result.services}
    assert services_by_id["zomato"].parser_ready is True
    assert services_by_id["zomato"].sync_ready is True
    assert services_by_id["zomato"].operational_status == "operational"

    verticals_by_id = {item.id: item for item in result.verticals}
    assert verticals_by_id["food"].operational_status == "operational"
    assert verticals_by_id["food"].parsers_ready == 1

    features_by_id = {item.id: item for item in result.features}
    assert features_by_id["bills_crud_api"].status == "live"
    assert features_by_id["hidden_costs"].status == "live"
    assert features_by_id["manual_sync"].status == "live"
    assert features_by_id["html_email_parsers"].status == "partial"


async def test_status_degrades_gracefully_when_mongodb_offline(
    status_client: tuple[httpx.AsyncClient, DatabaseManager],
) -> None:
    """When MongoDB is unreachable, /api/status returns 200 degraded telemetry without crashing."""
    client, manager = status_client
    manager.ping = AsyncMock(return_value=False)  # type: ignore[method-assign]

    resp = await client.get("/api/status")
    assert resp.status_code == 200
    data = resp.json()

    assert data["overall_status"] == "degraded"
    assert data["database_collections"]["bills"] is None
    infra_by_id = {item["id"]: item for item in data["infrastructure"]}
    assert infra_by_id["mongodb"]["status"] == "unavailable"
    assert infra_by_id["gmail_oauth"]["status"] == "unavailable"
