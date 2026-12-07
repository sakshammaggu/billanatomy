"""End-to-end integration tests for Gmail sync engine and /api/sync endpoints."""

from __future__ import annotations

import asyncio
import base64
from datetime import datetime, timedelta, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock

from beanie import init_beanie
from cryptography.fernet import Fernet
from googleapiclient.errors import HttpError
import httplib2
import httpx
import pytest

from app.config import Settings
from app.database import DatabaseManager
from app.main import create_app
from app.models import (
    DOCUMENT_MODELS,
    Bill,
    BillCharges,
    BillDiscounts,
    BillItem,
    DetailLevel,
    OAuthCredential,
    ProcessedEmail,
    ProcessedEmailStatus,
    SourceType,
    StoredPDF,
    SyncState,
    SyncStatus,
)
from app.parsers.registry import register_default_parsers, register_parser, unregister_parser
from app.services import gmail as gmail_service
from app.services import sync_engine
from app.utils.crypto import encrypt_secret
from tests.fake_mongo import InMemoryAsyncDatabase
from tests.pdf_fixtures import PDFPageSpec, PDFTableSpec, build_pdf_bytes, make_text_pdf


def _b64url(data: str | bytes) -> str:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _http_404() -> HttpError:
    return HttpError(
        resp=httplib2.Response({"status": "404"}),
        content=b'{"error": {"code": 404, "errors": [{"reason": "notFound"}]}}',
    )


class FakeGmailResource:
    """In-memory fake matching the googleapiclient Gmail v1 Resource surface."""

    def __init__(
        self,
        *,
        profile_history_id: str = "1000",
        initial_ids: list[str] | None = None,
        history_entries: list[dict[str, Any]] | None = None,
        history_latest_id: str | None = None,
        history_expired: bool = False,
        messages: dict[str, dict[str, Any]] | None = None,
        attachments: dict[tuple[str, str], bytes] | None = None,
        error_on_message: dict[str, Exception] | None = None,
    ) -> None:
        self.profile_history_id = profile_history_id
        self.initial_ids = list(initial_ids or [])
        self.history_entries = list(history_entries or [])
        self.history_latest_id = history_latest_id or profile_history_id
        self.history_expired = history_expired
        self.messages = dict(messages or {})
        self.attachments = dict(attachments or {})
        self.error_on_message = dict(error_on_message or {})
        self.list_queries: list[str] = []
        self.history_calls: list[str] = []
        self.get_calls: list[tuple[str, str]] = []

    def users(self) -> _FakeUsersNamespace:
        return _FakeUsersNamespace(self)


class _FakeReq:
    def __init__(self, fn: Any) -> None:
        self._fn = fn

    def execute(self) -> Any:
        return self._fn()


class _FakeUsersNamespace:
    def __init__(self, root: FakeGmailResource) -> None:
        self._root = root

    def getProfile(self, userId: str = "me") -> _FakeReq:
        return _FakeReq(
            lambda: {
                "emailAddress": "shopper@gmail.com",
                "historyId": self._root.profile_history_id,
            }
        )

    def messages(self) -> _FakeMessagesNamespace:
        return _FakeMessagesNamespace(self._root)

    def history(self) -> _FakeHistoryNamespace:
        return _FakeHistoryNamespace(self._root)


class _FakeMessagesNamespace:
    def __init__(self, root: FakeGmailResource) -> None:
        self._root = root

    def list(self, **kwargs: Any) -> _FakeReq:
        self._root.list_queries.append(str(kwargs.get("q", "")))
        max_results = int(kwargs.get("maxResults") or 100)
        return _FakeReq(
            lambda: {
                "messages": [{"id": mid} for mid in self._root.initial_ids[:max_results]]
            }
        )

    def get(self, *, id: str, format: str = "full", **_: Any) -> _FakeReq:
        self._root.get_calls.append((id, format))

        def _fetch() -> dict[str, Any]:
            if id in self._root.error_on_message:
                raise self._root.error_on_message[id]
            if id not in self._root.messages:
                raise _http_404()
            msg = dict(self._root.messages[id])
            if format == "metadata":
                payload = msg.get("payload") or {}
                return {
                    "id": msg["id"],
                    "threadId": msg.get("threadId"),
                    "historyId": msg.get("historyId"),
                    "internalDate": msg.get("internalDate"),
                    "payload": {"headers": payload.get("headers", [])},
                }
            return msg

        return _FakeReq(_fetch)

    def attachments(self) -> _FakeAttachmentsNamespace:
        return _FakeAttachmentsNamespace(self._root)


class _FakeAttachmentsNamespace:
    def __init__(self, root: FakeGmailResource) -> None:
        self._root = root

    def get(self, *, messageId: str, id: str, **_: Any) -> _FakeReq:
        def _fetch() -> dict[str, Any]:
            raw = self._root.attachments.get((messageId, id), b"")
            return {"data": _b64url(raw), "size": len(raw)}

        return _FakeReq(_fetch)


class _FakeHistoryNamespace:
    def __init__(self, root: FakeGmailResource) -> None:
        self._root = root

    def list(self, *, startHistoryId: str, **_: Any) -> _FakeReq:
        self._root.history_calls.append(startHistoryId)

        def _fetch() -> dict[str, Any]:
            if self._root.history_expired:
                raise _http_404()
            return {
                "historyId": self._root.history_latest_id,
                "history": self._root.history_entries,
            }

        return _FakeReq(_fetch)


def _make_message(
    msg_id: str,
    *,
    sender: str,
    subject: str,
    html: str | None = None,
    text: str | None = None,
    pdf_filename: str | None = None,
    pdf_attachment_id: str | None = None,
    snippet: str = "Order summary snippet",
    history_id: str = "1001",
    received_at: str = "Tue, 01 Dec 2026 14:00:00 +0000",
) -> dict[str, Any]:
    parts: list[dict[str, Any]] = []
    if text:
        parts.append(
            {
                "mimeType": "text/plain",
                "headers": [{"name": "Content-Type", "value": "text/plain; charset=utf-8"}],
                "body": {"data": _b64url(text)},
            }
        )
    if html:
        parts.append(
            {
                "mimeType": "text/html",
                "headers": [{"name": "Content-Type", "value": "text/html; charset=utf-8"}],
                "body": {"data": _b64url(html)},
            }
        )
    if pdf_filename:
        parts.append(
            {
                "mimeType": "application/pdf",
                "filename": pdf_filename,
                "headers": [
                    {
                        "name": "Content-Disposition",
                        "value": f'attachment; filename="{pdf_filename}"',
                    }
                ],
                "body": {"attachmentId": pdf_attachment_id or "att-1", "size": 42},
            }
        )

    return {
        "id": msg_id,
        "threadId": f"thread-{msg_id}",
        "historyId": history_id,
        "snippet": snippet,
        "internalDate": "1764595200000",
        "payload": {
            "mimeType": "multipart/mixed",
            "headers": [
                {"name": "From", "value": sender},
                {"name": "Subject", "value": subject},
                {"name": "Date", "value": received_at},
            ],
            "parts": parts,
        },
    }


@pytest.fixture
def sync_settings() -> Settings:
    """Return isolated Settings with zero retry/batch sleep for fast sync tests."""
    return Settings(
        _env_file=None,
        environment="development",
        google_client_id="sync-cid.apps.googleusercontent.com",
        google_client_secret="sync-csec",
        google_redirect_uri="http://localhost:8000/api/auth/google/callback",
        token_encryption_key=Fernet.generate_key().decode("ascii"),
        jwt_secret="sync-jwt-secret",
        sync_gmail_batch_delay_seconds=0.0,
        sync_max_retries=1,
    )


@pytest.fixture
async def sync_db() -> InMemoryAsyncDatabase:
    """Initialize Beanie ODM against an isolated in-memory database."""
    db = InMemoryAsyncDatabase()
    await init_beanie(database=db, document_models=DOCUMENT_MODELS)  # type: ignore[arg-type]
    return db


@pytest.fixture
async def sync_client(
    sync_settings: Settings,
    sync_db: InMemoryAsyncDatabase,
) -> tuple[httpx.AsyncClient, DatabaseManager]:
    """Yield an async httpx client bound to FastAPI with initialized Beanie ODM."""
    manager = DatabaseManager()
    manager._database = sync_db  # type: ignore[assignment]
    manager._beanie_initialized = True
    manager.connect = AsyncMock(return_value=sync_db)  # type: ignore[method-assign]
    manager.disconnect = AsyncMock(return_value=None)  # type: ignore[method-assign]
    manager.ping = AsyncMock(return_value=True)  # type: ignore[method-assign]

    app = create_app(sync_settings, manager=manager)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        yield client, manager


async def _connect_gmail_in_db(settings: Settings, email: str = "shopper@gmail.com") -> None:
    await OAuthCredential(
        provider="google_gmail",
        account_email=email,
        encrypted_refresh_token=encrypt_secret("refresh-sync-tok", settings),
        encrypted_access_token=encrypt_secret("access-sync-tok", settings),
        token_expiry=datetime.now(timezone.utc) + timedelta(hours=1),
        scopes=[gmail_service.GMAIL_READONLY_SCOPE],
    ).insert()
    await SyncState(source="gmail", account_email=email).insert()


async def test_sync_requires_db_and_gmail_connection(
    sync_client: tuple[httpx.AsyncClient, DatabaseManager],
) -> None:
    """POST /api/sync/trigger rejects disconnected Gmail (400) and offline MongoDB (503)."""
    client, manager = sync_client

    status_resp = await client.get("/api/sync/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["gmail_connected"] is False
    assert status_resp.json()["active_services"] == ["zomato", "uber", "blinkit", "district"]

    unconnected = await client.post("/api/sync/trigger")
    assert unconnected.status_code == 400
    assert "not connected" in unconnected.json()["detail"].lower()

    manager.ping = AsyncMock(return_value=False)  # type: ignore[method-assign]
    db_down = await client.post("/api/sync/trigger")
    assert db_down.status_code == 503


async def test_initial_backfill_and_incremental_history_sync(
    sync_client: tuple[httpx.AsyncClient, DatabaseManager],
    sync_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Initial sync stores HTML/PDF metadata and historyId; incremental sync skips non-receipts and Wave 2."""
    client, _ = sync_client
    await _connect_gmail_in_db(sync_settings)

    zomato_html = "<html><body><p>Biryani Blues ₹420</p></body></html>"
    uber_pdf = b"%PDF-1.4 uber invoice"
    fake_gmail = FakeGmailResource(
        profile_history_id="5000",
        initial_ids=["msg-zom-1", "msg-uber-1"],
        messages={
            "msg-zom-1": _make_message(
                "msg-zom-1",
                sender="Zomato <no-reply@zomato.com>",
                subject="Your Zomato order from Biryani Blues",
                html=zomato_html,
                text="Biryani Blues 420",
            ),
            "msg-uber-1": _make_message(
                "msg-uber-1",
                sender="Uber Receipts <noreply@uber.com>",
                subject="Your Wednesday morning trip with Uber",
                html="<html><body>Trip ₹245</body></html>",
                pdf_filename="uber_trip_receipt.pdf",
                pdf_attachment_id="att-uber-1",
            ),
        },
        attachments={("msg-uber-1", "att-uber-1"): uber_pdf},
    )
    monkeypatch.setattr(
        sync_engine,
        "build_gmail_service",
        AsyncMock(return_value=fake_gmail),
    )

    resp = await client.post("/api/sync/trigger", json={"max_results": 50, "days_back": 180})
    assert resp.status_code == 200
    body = resp.json()
    assert body["summary"]["mode"] == "initial"
    assert body["summary"]["total"] == 2
    assert body["summary"]["processed"] == 2
    assert body["summary"]["pending_parse"] == 0
    assert body["summary"]["bills_created"] == 2
    assert body["summary"]["failed"] == 0
    assert body["summary"]["skipped"] == 0
    assert body["sync_state"]["last_history_id"] == "5000"
    assert body["sync_state"]["total_emails_processed"] == 2
    assert body["sync_state"]["status"] == "idle"
    assert "no-reply@zomato.com" in fake_gmail.list_queries[0]
    assert "newer_than:180d" in fake_gmail.list_queries[0]

    # When pdf_parser is present (PR 6+), PDFs are downloaded and SHA-256 hashed;
    # in PR 4/5 without pdf_parser, attachment metadata is recorded without extra PDF download calls.
    monkeypatch.setattr(sync_engine, "_is_pdf_parser_available", lambda: True)
    re_backfill = await client.post(
        "/api/sync/trigger",
        json={"force_full_backfill": True, "max_results": 50},
    )
    assert re_backfill.status_code == 200
    assert re_backfill.json()["summary"]["already_synced_skipped"] == 2

    # List endpoint omits heavy raw_html; detail endpoint includes raw_html and attachment metadata
    list_resp = await client.get("/api/sync/emails", params={"has_pdf": True})
    assert list_resp.status_code == 200
    list_data = list_resp.json()
    assert list_data["total"] == 1
    uber_item = list_data["items"][0]
    assert uber_item["gmail_message_id"] == "msg-uber-1"
    assert uber_item["has_pdf_attachment"] is True
    assert uber_item["has_html"] is True
    assert "raw_html" not in uber_item
    assert uber_item["attachments"][0]["filename"] == "uber_trip_receipt.pdf"

    detail_resp = await client.get("/api/sync/emails/msg-zom-1")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["raw_html"] == zomato_html
    assert detail_resp.json()["status"] == "processed"
    assert detail_resp.json()["bill_id"] is not None

    # Second run uses incremental historyId=5000:
    # - ignores already-synced msg-zom-1 (idempotency)
    # - skips personal email without storing HTML/snippet
    # - skips Wave 2 Swiggy email (service_detected="swiggy")
    # - ingests and parses new Blinkit receipt & updates historyId=5042
    fake_gmail.history_latest_id = "5042"
    fake_gmail.history_entries = [
        {
            "messagesAdded": [
                {"message": {"id": "msg-zom-1", "labelIds": ["INBOX"]}},
                {"message": {"id": "msg-personal-1", "labelIds": ["INBOX"]}},
                {"message": {"id": "msg-swiggy-1", "labelIds": ["INBOX"]}},
                {"message": {"id": "msg-blinkit-1", "labelIds": ["INBOX"]}},
            ]
        }
    ]
    fake_gmail.messages["msg-personal-1"] = _make_message(
        "msg-personal-1",
        sender="Alice <alice@example.com>",
        subject="Dinner plans?",
        html="<html>Private message</html>",
        snippet="Private personal snippet",
    )
    fake_gmail.messages["msg-swiggy-1"] = _make_message(
        "msg-swiggy-1",
        sender="Swiggy <noreply@swiggy.in>",
        subject="Your Swiggy order is delivered",
        html="<html>Swiggy HTML</html>",
    )
    fake_gmail.messages["msg-blinkit-1"] = _make_message(
        "msg-blinkit-1",
        sender="Blinkit <no-reply@blinkit.com>",
        subject="Your Blinkit order invoice",
        html="<html>Blinkit groceries ₹310</html>",
    )

    inc_resp = await client.post("/api/sync/trigger")
    assert inc_resp.status_code == 200
    inc_data = inc_resp.json()
    assert inc_data["summary"]["mode"] == "incremental"
    assert inc_data["summary"]["total"] == 4
    assert inc_data["summary"]["processed"] == 1
    assert inc_data["summary"]["bills_created"] == 1
    assert inc_data["summary"]["skipped"] == 3
    assert inc_data["summary"]["already_synced_skipped"] == 1
    assert inc_data["sync_state"]["last_history_id"] == "5042"
    assert inc_data["sync_state"]["total_emails_processed"] == 3
    assert fake_gmail.history_calls == ["5000"]

    created_bills = await Bill.find_all().to_list()
    assert {b.source_service: b.total_paid for b in created_bills} == {
        "zomato": 420.0,
        "uber": 245.0,
        "blinkit": 310.0,
    }

    # Personal email never leaked raw_html or raw_snippet into MongoDB
    personal_doc = await ProcessedEmail.find_one(ProcessedEmail.gmail_message_id == "msg-personal-1")
    assert personal_doc is not None
    assert personal_doc.status == ProcessedEmailStatus.SKIPPED
    assert personal_doc.raw_html is None
    assert personal_doc.raw_snippet is None

    swiggy_doc = await ProcessedEmail.find_one(ProcessedEmail.gmail_message_id == "msg-swiggy-1")
    assert swiggy_doc is not None
    assert swiggy_doc.status == ProcessedEmailStatus.SKIPPED
    assert swiggy_doc.service_detected == "swiggy"
    assert swiggy_doc.raw_html is None


async def test_expired_history_falls_back_to_backfill_and_errors_do_not_halt_sync(
    sync_client: tuple[httpx.AsyncClient, DatabaseManager],
    sync_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stale historyId falls back cleanly; per-email failures are logged/retried without halting."""
    client, _ = sync_client
    await _connect_gmail_in_db(sync_settings)

    sync_doc = await SyncState.find_one(SyncState.source == "gmail")
    assert sync_doc is not None
    sync_doc.last_history_id = "100"
    await sync_doc.save()

    fake_gmail = FakeGmailResource(
        profile_history_id="9001",
        initial_ids=["msg-bad", "msg-vanished", "msg-good"],
        history_expired=True,
        messages={
            "msg-good": _make_message(
                "msg-good",
                sender="District <noreply@district.in>",
                subject="Your District booking confirmation",
                html="<html>Ticket ₹650</html>",
            )
        },
        error_on_message={"msg-bad": RuntimeError("Corrupted MIME stream")},
    )
    monkeypatch.setattr(
        sync_engine,
        "build_gmail_service",
        AsyncMock(return_value=fake_gmail),
    )

    resp = await client.post("/api/sync/trigger")
    assert resp.status_code == 200
    summary = resp.json()["summary"]
    assert summary["mode"] == "fallback_backfill"
    assert summary["total"] == 3
    assert summary["processed"] == 1
    assert summary["failed"] == 1
    assert summary["skipped"] == 1
    assert resp.json()["sync_state"]["last_history_id"] == "9001"

    failed_doc = await ProcessedEmail.find_one(ProcessedEmail.gmail_message_id == "msg-bad")
    assert failed_doc is not None
    assert failed_doc.status == ProcessedEmailStatus.FAILED
    assert "Corrupted MIME stream" in (failed_doc.error or "")

    # Next incremental run doesn't fail on msg-bad if retry_failed retries via force_full_backfill
    fake_gmail.history_expired = False
    fake_gmail.history_entries = [
        {"messagesAdded": [{"message": {"id": "msg-bad", "labelIds": ["INBOX"]}}]}
    ]
    fake_gmail.history_latest_id = "9002"
    fake_gmail.error_on_message.pop("msg-bad")
    fake_gmail.messages["msg-bad"] = _make_message(
        "msg-bad",
        sender="Zomato <order@zomato.com>",
        subject="Recovered Zomato receipt",
        html="<html>Recovered ₹199</html>",
    )

    retry_resp = await client.post("/api/sync/trigger", json={"retry_failed": True})
    assert retry_resp.status_code == 200
    assert retry_resp.json()["summary"]["processed"] == 1
    assert retry_resp.json()["summary"]["bills_created"] == 1
    recovered = await ProcessedEmail.find_one(ProcessedEmail.gmail_message_id == "msg-bad")
    assert recovered is not None
    assert recovered.status == ProcessedEmailStatus.PROCESSED
    assert recovered.bill_id is not None
    assert recovered.raw_html == "<html>Recovered ₹199</html>"


async def test_registered_parser_creates_bill_and_marks_processed(
    sync_client: tuple[httpx.AsyncClient, DatabaseManager],
    sync_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When a parser is registered in PARSER_REGISTRY, sync creates Bill and marks email PROCESSED."""
    client, _ = sync_client
    await _connect_gmail_in_db(sync_settings)

    class _MockZomatoParser:
        service_name = "zomato"
        vertical = "food"

        async def can_parse(self, sender: str, subject: str) -> bool:
            return True

        async def parse(
            self, html_content: str, subject: str, received_at: datetime
        ) -> Bill | None:
            return Bill(
                source_service="zomato",
                vertical="food",
                order_ref="ZOM-9988",
                merchant_name="Biryani Blues",
                order_date=received_at,
                items=[BillItem(name="Biryani", quantity=1, unit_price=350.0, line_total=350.0)],
                total_paid=350.0,
                detail_level=DetailLevel.FULL,
                source_type=SourceType.EMAIL,
            )

    register_parser(_MockZomatoParser())
    try:
        fake_gmail = FakeGmailResource(
            profile_history_id="3001",
            initial_ids=["msg-parse-1"],
            messages={
                "msg-parse-1": _make_message(
                    "msg-parse-1",
                    sender="Zomato <no-reply@zomato.com>",
                    subject="Your Zomato order #ZOM-9988",
                    html="<html>Biryani ₹350</html>",
                )
            },
        )
        monkeypatch.setattr(
            sync_engine,
            "build_gmail_service",
            AsyncMock(return_value=fake_gmail),
        )

        resp = await client.post("/api/sync/trigger")
        assert resp.status_code == 200
        data = resp.json()
        assert data["summary"]["processed"] == 1
        assert data["summary"]["bills_created"] == 1
        assert data["summary"]["pending_parse"] == 0

        stored_email = await ProcessedEmail.find_one(ProcessedEmail.gmail_message_id == "msg-parse-1")
        assert stored_email is not None
        assert stored_email.status == ProcessedEmailStatus.PROCESSED
        assert stored_email.bill_id is not None

        bills = await Bill.find_all().to_list()
        assert len(bills) == 1
        assert bills[0].order_ref == "ZOM-9988"
        assert bills[0].source_email_id == "msg-parse-1"
    finally:
        unregister_parser("zomato")
        register_default_parsers()


async def test_concurrent_sync_lock_and_background_execution(
    sync_client: tuple[httpx.AsyncClient, DatabaseManager],
    sync_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Active sync lock returns 409 Conflict; stale lock recovers; background mode returns 202."""
    client, _ = sync_client
    await _connect_gmail_in_db(sync_settings)

    sync_doc = await SyncState.find_one(SyncState.source == "gmail")
    assert sync_doc is not None
    sync_doc.status = SyncStatus.SYNCING
    await sync_doc.save()

    fake_gmail = FakeGmailResource(profile_history_id="4001", initial_ids=[])
    monkeypatch.setattr(
        sync_engine,
        "build_gmail_service",
        AsyncMock(return_value=fake_gmail),
    )

    conflict = await client.post("/api/sync/trigger")
    assert conflict.status_code == 409

    # Mark lock stale beyond sync_stale_lock_seconds -> reclaimed cleanly
    sync_doc.updated_at = datetime.now(timezone.utc) - timedelta(hours=1)
    await SyncState.get_pymongo_collection().update_one(
        {"_id": sync_doc.id},
        {"$set": {"updated_at": sync_doc.updated_at}},
    )

    bg_resp = await client.post("/api/sync/trigger", json={"background": True})
    assert bg_resp.status_code == 202
    assert bg_resp.json()["summary"]["mode"] == "background"

    # Let background task finish cleanly
    await asyncio.sleep(0.05)
    await sync_engine.shutdown_sync_tasks()

    status_after = await client.get("/api/sync/status")
    assert status_after.status_code == 200
    assert status_after.json()["is_syncing"] is False
    assert status_after.json()["sync_state"]["last_history_id"] == "4001"


async def test_cancelled_sync_resets_sync_state_lock(
    sync_db: InMemoryAsyncDatabase,
    sync_settings: Settings,
) -> None:
    """Cancelling an in-flight sync releases SyncState.status back to IDLE."""
    await _connect_gmail_in_db(sync_settings)

    class _SlowGmail(FakeGmailResource):
        def users(self) -> Any:
            raise asyncio.CancelledError()

    with pytest.raises(asyncio.CancelledError):
        await sync_engine.run_sync(sync_settings, gmail_service=_SlowGmail())

    state_after = await SyncState.find_one(SyncState.source == "gmail")
    assert state_after is not None
    assert state_after.status == SyncStatus.IDLE
    assert "interrupted" in (state_after.last_error or "").lower()


async def test_pending_backlog_drained_on_sync_and_offline_reparse_endpoint(
    sync_client: tuple[httpx.AsyncClient, DatabaseManager],
    sync_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stored PENDING emails drain automatically on sync and via POST /api/sync/reparse."""
    client, _ = sync_client
    await _connect_gmail_in_db(sync_settings)

    await ProcessedEmail(
        gmail_message_id="msg-pending-zom",
        sender="Zomato <no-reply@zomato.com>",
        subject="Your Zomato order from Biryani Blues",
        received_at=datetime(2026, 12, 1, 14, 0, tzinfo=timezone.utc),
        status=ProcessedEmailStatus.PENDING,
        service_detected="zomato",
        raw_html="<html><body><p>Biryani Blues</p><p>Order ID: ZOM-5551</p><p>Grand Total ₹420</p></body></html>",
    ).insert()
    await ProcessedEmail(
        gmail_message_id="msg-pending-promo",
        sender="Zomato <no-reply@zomato.com>",
        subject="Flat 60% OFF cravings tonight!",
        received_at=datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc),
        status=ProcessedEmailStatus.PENDING,
        service_detected="zomato",
        raw_html="<html><body><p>Use code CRAVE60</p></body></html>",
    ).insert()

    # Offline /api/sync/reparse parses stored pending emails without Gmail calls
    reparse_resp = await client.post("/api/sync/reparse", json={"service": "zomato"})
    assert reparse_resp.status_code == 200
    reparse_data = reparse_resp.json()
    assert reparse_data["evaluated"] == 2
    assert reparse_data["processed"] == 1
    assert reparse_data["bills_created"] == 1
    assert reparse_data["skipped"] == 1

    bills = await Bill.find_all().to_list()
    assert len(bills) == 1
    assert bills[0].order_ref == "ZOM-5551"
    assert bills[0].detail_level == DetailLevel.TOTALS_ONLY

    # Insert another PENDING email and verify normal incremental sync drains it + upgrades order_ref if FULL
    await ProcessedEmail(
        gmail_message_id="msg-pending-zom-full",
        sender="Zomato <order@zomato.com>",
        subject="Invoice for your Zomato order from Biryani Blues",
        received_at=datetime(2026, 12, 1, 14, 5, tzinfo=timezone.utc),
        status=ProcessedEmailStatus.PENDING,
        service_detected="zomato",
        raw_html=(
            "<html><body><h2>Biryani Blues</h2><p>Order ID: ZOM-5551</p>"
            "<table><tr><th>Item</th><th>Qty</th><th>Amount</th></tr>"
            "<tr><td>Hyderabadi Biryani</td><td>1</td><td>₹380.00</td></tr>"
            "<tr><td>Delivery Fee</td><td>₹25.00</td></tr>"
            "<tr><td>Taxes</td><td>₹15.00</td></tr>"
            "<tr><td>Grand Total</td><td>₹420.00</td></tr></table></body></html>"
        ),
    ).insert()

    sync_doc = await SyncState.find_one(SyncState.source == "gmail")
    assert sync_doc is not None
    sync_doc.last_history_id = "6000"
    await sync_doc.save()

    fake_gmail = FakeGmailResource(profile_history_id="6001", history_entries=[], history_latest_id="6001")
    monkeypatch.setattr(sync_engine, "build_gmail_service", AsyncMock(return_value=fake_gmail))

    inc_resp = await client.post("/api/sync/trigger")
    assert inc_resp.status_code == 200
    assert inc_resp.json()["summary"]["total"] == 1
    assert inc_resp.json()["summary"]["processed"] == 1
    assert inc_resp.json()["summary"]["bills_created"] == 0  # upgraded existing ZOM-5551

    upgraded_bills = await Bill.find_all().to_list()
    assert len(upgraded_bills) == 1
    assert upgraded_bills[0].detail_level == DetailLevel.FULL
    assert len(upgraded_bills[0].items) == 1
    assert upgraded_bills[0].charges.delivery_fee == 25.0


async def test_sync_prefers_pdf_over_html_handles_pdf_only_and_drains_pending_pdfs(
    sync_client: tuple[httpx.AsyncClient, DatabaseManager],
    sync_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sync prefers valid PDF over HTML body, parses PDF-only emails, and drains PR4 pending PDFs."""
    client, _ = sync_client
    await _connect_gmail_in_db(sync_settings)

    # 1. Pre-existing PR 4 PENDING email with PDF attachment and no body
    await ProcessedEmail(
        gmail_message_id="msg-pending-pdf",
        sender="Uber Receipts <noreply@uber.com>",
        subject="Your Friday evening Uber trip receipt",
        received_at=datetime(2026, 12, 2, 18, 0, tzinfo=timezone.utc),
        status=ProcessedEmailStatus.PENDING,
        service_detected="uber",
        has_pdf_attachment=True,
    ).insert()

    # Real PDF with itemized Zomato dishes alongside a minimal TOTALS_ONLY HTML body -> PDF wins!
    zomato_pdf_bytes = make_text_pdf(
        [
            "Zomato Limited - Tax Invoice",
            "Ordered from: Saravana Bhavan",
            "Order ID: ZOM-SYNC-PDF-1",
            "Ordered on: 03 Dec 2026, 01:00 PM IST",
            "2 x Masala Dosa           ₹240.00",
            "Delivery Charge            ₹30.00",
            "Taxes                      ₹12.00",
            "Grand Total               ₹282.00",
        ]
    )
    uber_pdf_bytes = make_text_pdf(
        [
            "Uber India Systems",
            "Uber Auto",
            "Trip ID: UBR-SYNC-PDF-2",
            "Base Fare                  ₹40.00",
            "Distance (4.5 km)          ₹55.00",
            "Total                      ₹95.00",
        ]
    )
    pdf_only_blinkit_bytes = make_text_pdf(
        [
            "Blinkit",
            "Order ID: BLK-SYNC-PDF-3",
            "1 x Amul Butter 500g       ₹275.00",
            "Handling Charge             ₹10.00",
            "Grand Total                ₹285.00",
        ]
    )

    fake_gmail = FakeGmailResource(
        profile_history_id="7001",
        initial_ids=["msg-both-pdf-html", "msg-pdf-only"],
        messages={
            "msg-both-pdf-html": _make_message(
                "msg-both-pdf-html",
                sender="Zomato <no-reply@zomato.com>",
                subject="Your Zomato order #ZOM-SYNC-PDF-1",
                html="<html><body><p>Summary only ₹282</p></body></html>",
                pdf_filename="zomato_tax_invoice.pdf",
                pdf_attachment_id="att-zom-pdf",
            ),
            "msg-pdf-only": _make_message(
                "msg-pdf-only",
                sender="Blinkit <no-reply@blinkit.com>",
                subject="Your Blinkit invoice",
                html=None,
                text=None,
                pdf_filename="blinkit_invoice.pdf",
                pdf_attachment_id="att-blk-pdf",
            ),
            "msg-pending-pdf": _make_message(
                "msg-pending-pdf",
                sender="Uber Receipts <noreply@uber.com>",
                subject="Your Friday evening Uber trip receipt",
                html=None,
                text=None,
                pdf_filename="uber_trip.pdf",
                pdf_attachment_id="att-uber-pending",
            ),
        },
        attachments={
            ("msg-both-pdf-html", "att-zom-pdf"): zomato_pdf_bytes,
            ("msg-pdf-only", "att-blk-pdf"): pdf_only_blinkit_bytes,
            ("msg-pending-pdf", "att-uber-pending"): uber_pdf_bytes,
        },
    )
    monkeypatch.setattr(sync_engine, "build_gmail_service", AsyncMock(return_value=fake_gmail))

    resp = await client.post("/api/sync/trigger")
    assert resp.status_code == 200
    summary = resp.json()["summary"]
    assert summary["total"] == 3
    assert summary["processed"] == 3
    assert summary["bills_created"] == 3

    bills = await Bill.find_all().to_list()
    by_service = {b.source_service: b for b in bills}
    assert set(by_service.keys()) == {"zomato", "blinkit", "uber"}

    zom_bill = by_service["zomato"]
    assert zom_bill.source_type == SourceType.PDF
    assert zom_bill.detail_level == DetailLevel.FULL
    assert zom_bill.merchant_name == "Saravana Bhavan"
    assert zom_bill.items[0].name == "Masala Dosa"
    assert zom_bill.items[0].quantity == 2
    assert zom_bill.source_file_path == "zomato_tax_invoice.pdf"

    blk_bill = by_service["blinkit"]
    assert blk_bill.source_type == SourceType.PDF
    assert blk_bill.detail_level == DetailLevel.FULL
    assert blk_bill.total_paid == 285.0

    uber_bill = by_service["uber"]
    assert uber_bill.source_type == SourceType.PDF
    assert uber_bill.detail_level == DetailLevel.FULL
    assert uber_bill.merchant_name == "Uber Auto"
    assert uber_bill.total_paid == 95.0

    pending_doc = await ProcessedEmail.find_one(ProcessedEmail.gmail_message_id == "msg-pending-pdf")
    assert pending_doc is not None
    assert pending_doc.status == ProcessedEmailStatus.PROCESSED
    assert pending_doc.attachments[0].sha256 is not None


async def test_sync_picks_richest_bill_from_multiple_pdf_attachments(
    sync_client: tuple[httpx.AsyncClient, DatabaseManager],
    sync_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When an email contains multiple PDF attachments (brochure + summary + itemized invoice), the richest FULL PDF wins."""
    client, _ = sync_client
    await _connect_gmail_in_db(sync_settings)

    brochure_pdf = make_text_pdf(["Zomato Gold Membership Benefits", "Enjoy free deliveries!"])
    summary_pdf = make_text_pdf(["Zomato Order #ZOM-MULTI-1", "Grand Total: ₹390.00"])
    itemized_pdf = make_text_pdf(
        [
            "Zomato Limited",
            "Ordered from: Punjab Grill",
            "Order ID: ZOM-MULTI-1",
            "1 x Dal Makhani           ₹350.00",
            "Delivery Charge            ₹40.00",
            "Grand Total               ₹390.00",
        ]
    )

    msg = _make_message(
        "msg-multi-pdf",
        sender="Zomato <no-reply@zomato.com>",
        subject="Your Zomato order #ZOM-MULTI-1",
        html="<html><body><p>Summary ₹390</p></body></html>",
        pdf_filename="terms.pdf",
        pdf_attachment_id="att-1",
    )
    msg["payload"]["parts"].extend(
        [
            {
                "mimeType": "application/pdf",
                "filename": "summary.pdf",
                "headers": [{"name": "Content-Disposition", "value": 'attachment; filename="summary.pdf"'}],
                "body": {"attachmentId": "att-2", "size": len(summary_pdf)},
            },
            {
                "mimeType": "application/pdf",
                "filename": "tax_invoice.pdf",
                "headers": [{"name": "Content-Disposition", "value": 'attachment; filename="tax_invoice.pdf"'}],
                "body": {"attachmentId": "att-3", "size": len(itemized_pdf)},
            },
        ]
    )

    fake_gmail = FakeGmailResource(
        profile_history_id="8001",
        initial_ids=["msg-multi-pdf"],
        messages={"msg-multi-pdf": msg},
        attachments={
            ("msg-multi-pdf", "att-1"): brochure_pdf,
            ("msg-multi-pdf", "att-2"): summary_pdf,
            ("msg-multi-pdf", "att-3"): itemized_pdf,
        },
    )
    monkeypatch.setattr(sync_engine, "build_gmail_service", AsyncMock(return_value=fake_gmail))

    resp = await client.post("/api/sync/trigger")
    assert resp.status_code == 200
    assert resp.json()["summary"]["bills_created"] == 1

    bills = await Bill.find_all().to_list()
    assert len(bills) == 1
    assert bills[0].source_type == SourceType.PDF
    assert bills[0].detail_level == DetailLevel.FULL
    assert bills[0].source_file_path == "tax_invoice.pdf"
    assert bills[0].merchant_name == "Punjab Grill"
    assert bills[0].items[0].name == "Dal Makhani"


async def test_sync_fetches_blinkit_invoice_link_redirects_and_upgrades(
    sync_client: tuple[httpx.AsyncClient, DatabaseManager],
    sync_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sync follows Blinkit invoice links in emails (without PDF attachment), downloads PDF, and populates DB."""
    client, _ = sync_client
    await _connect_gmail_in_db(sync_settings)

    blinkit_pdf_full = build_pdf_bytes(
        [
            PDFPageSpec(
                text_lines=[
                    (40, 755, "Blink Commerce Private Limited (Blinkit)"),
                    (40, 735, "Dark Store: HSR Sector 2 Hub"),
                    (40, 715, "Order ID: BLK-LINK-901    Order Date: 04 Dec 2026, 07:30 PM IST"),
                    (40, 695, "Paid via: Google Pay (UPI)"),
                ],
                tables=[
                    PDFTableSpec(
                        top_y=660,
                        col_widths=[240, 50, 80, 90],
                        rows=[
                            ["Item", "Qty", "Rate", "Amount"],
                            ["Amul Gold Milk 500ml", "2", "34.00", "68.00"],
                            ["Brown Bread", "1", "50.00", "50.00"],
                            ["Handling Charge", "", "", "9.00"],
                            ["Small Cart Fee", "", "", "15.00"],
                            ["Delivery Charge", "", "", "25.00"],
                            ["Coupon (BLINK20)", "", "", "-20.00"],
                            ["Grand Total", "", "", "₹147.00"],
                        ],
                    )
                ],
            )
        ]
    )

    blinkit_upgrade_pdf = make_text_pdf(
        [
            "Blinkit Tax Invoice",
            "Dark Store: Indiranagar Hub",
            "Order ID: BLK-UPG-902",
            "1 x Cold Coffee 250ml      ₹95.00",
            "Handling Charge             ₹5.00",
            "Grand Total               ₹100.00",
        ]
    )

    # Pre-existing SKIPPED Blinkit link email from before link-fetching + TOTALS_ONLY email awaiting upgrade
    await ProcessedEmail(
        gmail_message_id="msg-blk-old-skipped",
        sender="Blinkit <no-reply@blinkit.com>",
        subject="Your Blinkit order invoice #BLK-LINK-901",
        received_at=datetime(2026, 12, 4, 14, 0, tzinfo=timezone.utc),
        status=ProcessedEmailStatus.SKIPPED,
        service_detected="blinkit",
        error="No bill data extracted by 'blinkit' parser.",
        raw_html=(
            "<html><body><p>Your Blinkit order has been delivered.</p>"
            '<a href="https://trk.blinkit.com/ls/click?upn=inv901">Download Invoice</a>'
            '<a href="https://blinkit.com/unsubscribe">Unsubscribe</a></body></html>'
        ),
    ).insert()

    from app.services import blinkit_invoice as blinkit_invoice_mod

    def _mock_transport(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://trk.blinkit.com/ls/click?upn=inv901":
            return httpx.Response(302, headers={"Location": "https://cdn.blinkit.com/invoices/BLK-LINK-901.pdf"})
        if url == "https://cdn.blinkit.com/invoices/BLK-LINK-901.pdf":
            return httpx.Response(
                200,
                headers={"Content-Type": "application/pdf"},
                content=blinkit_pdf_full,
            )
        if url == "https://trk.blinkit.com/ls/click?upn=inv902":
            return httpx.Response(
                200,
                headers={"Content-Type": "application/pdf"},
                content=blinkit_upgrade_pdf,
            )
        return httpx.Response(404, text="Not Found")

    async def _patched_fetch(
        html_content: str | None,
        text_content: str | None = None,
        *,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
        resolve_dns: bool | None = None,
    ):
        async with httpx.AsyncClient(transport=httpx.MockTransport(_mock_transport)) as client:
            return await _orig_fetch(
                html_content,
                text_content,
                settings=settings,
                http_client=client,
                resolve_dns=False,
            )

    _orig_fetch = blinkit_invoice_mod.fetch_blinkit_invoice_pdf_from_email
    monkeypatch.setattr(sync_engine, "fetch_blinkit_invoice_pdf_from_email", _patched_fetch)

    fake_gmail = FakeGmailResource(
        profile_history_id="9500",
        initial_ids=["msg-blk-upg", "msg-blk-badlink"],
        messages={
            "msg-blk-upg": _make_message(
                "msg-blk-upg",
                sender="Blinkit <orders@mail.blinkit.com>",
                subject="Download your Blinkit order invoice #BLK-UPG-902",
                html=(
                    "<html><body><p>Order ID: BLK-UPG-902</p><p>Grand Total ₹100.00</p>"
                    '<a href="https://trk.blinkit.com/ls/click?upn=inv902">Download Tax Invoice</a>'
                    "</body></html>"
                ),
            ),
            "msg-blk-badlink": _make_message(
                "msg-blk-badlink",
                sender="Blinkit <no-reply@blinkit.com>",
                subject="Your Blinkit order invoice #BLK-404",
                html=(
                    "<html><body><p>Click below to download your PDF invoice.</p>"
                    '<a href="https://cdn.blinkit.com/invoices/missing.pdf">Download Invoice</a>'
                    "</body></html>"
                ),
            ),
        },
    )
    monkeypatch.setattr(sync_engine, "build_gmail_service", AsyncMock(return_value=fake_gmail))

    resp = await client.post("/api/sync/trigger")
    assert resp.status_code == 200
    summary = resp.json()["summary"]
    assert summary["total"] == 3  # 2 from Gmail + 1 drained old SKIPPED Blinkit link email
    assert summary["processed"] == 2
    assert summary["failed"] == 1
    assert summary["bills_created"] == 2

    bills = await Bill.find(Bill.source_service == "blinkit").to_list()
    by_ref = {b.order_ref: b for b in bills}
    assert set(by_ref.keys()) == {"BLK-LINK-901", "BLK-UPG-902"}

    b1 = by_ref["BLK-LINK-901"]
    assert b1.source_type == SourceType.PDF
    assert b1.detail_level == DetailLevel.FULL
    assert b1.merchant_name == "Blinkit - HSR Sector 2 Hub"
    assert len(b1.items) == 2
    assert b1.charges.handling_fee == 9.0
    assert b1.charges.small_cart_fee == 15.0
    assert b1.charges.delivery_fee == 25.0
    assert b1.discounts.coupon_code == "BLINK20"
    assert b1.discounts.coupon_discount == 20.0
    assert b1.total_paid == 147.0
    assert b1.payment_method == "Google Pay (UPI)"
    assert b1.metadata["invoice_source"] == "email_link"
    assert b1.metadata["invoice_link_url"] == "https://trk.blinkit.com/ls/click?upn=inv901"
    assert b1.metadata["invoice_final_url"] == "https://cdn.blinkit.com/invoices/BLK-LINK-901.pdf"

    email_doc = await ProcessedEmail.find_one(ProcessedEmail.gmail_message_id == "msg-blk-old-skipped")
    assert email_doc is not None
    assert email_doc.status == ProcessedEmailStatus.PROCESSED
    assert email_doc.bill_id == str(b1.id)
    assert email_doc.invoice_link_url == "https://trk.blinkit.com/ls/click?upn=inv901"
    assert email_doc.fetched_pdf_sha256 is not None

    failed_doc = await ProcessedEmail.find_one(ProcessedEmail.gmail_message_id == "msg-blk-badlink")
    assert failed_doc is not None
    assert failed_doc.status == ProcessedEmailStatus.FAILED
    assert "404" in (failed_doc.error or "")

    # Verify /api/sync/emails DTO includes invoice_link_url and fetched_pdf_sha256
    emails_api = await client.get("/api/sync/emails", params={"service": "blinkit"})
    assert emails_api.status_code == 200
    items_by_id = {row["gmail_message_id"]: row for row in emails_api.json()["items"]}
    assert items_by_id["msg-blk-old-skipped"]["invoice_link_url"] == "https://trk.blinkit.com/ls/click?upn=inv901"
    assert items_by_id["msg-blk-old-skipped"]["fetched_pdf_sha256"] == email_doc.fetched_pdf_sha256

    # Verify offline POST /api/sync/reparse retries failed Blinkit link email when link recovers
    recovered_pdf = make_text_pdf(["Blinkit", "Order ID: BLK-404", "1 x Oat Milk ₹180.00", "Grand Total ₹180.00"])

    # Also test upgrading an existing TOTALS_ONLY Blinkit bill when an email with invoice link is reparsed
    existing_totals_bill = await Bill(
        source_service="blinkit",
        vertical="quick_commerce",
        order_ref="BLK-UPGRADE-505",
        merchant_name="Blinkit",
        order_date=datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc),
        total_paid=215.0,
        detail_level=DetailLevel.TOTALS_ONLY,
        source_type=SourceType.EMAIL,
    ).insert()
    await ProcessedEmail(
        gmail_message_id="msg-blk-upgrade-505",
        sender="Blinkit <no-reply@blinkit.com>",
        subject="Your Blinkit order invoice #BLK-UPGRADE-505",
        received_at=datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc),
        status=ProcessedEmailStatus.PENDING,
        service_detected="blinkit",
        raw_html=(
            "<html><body><p>Order ID: BLK-UPGRADE-505</p><p>Grand Total ₹215.00</p>"
            '<a href="https://trk.blinkit.com/ls/click?upn=upg505">Download Invoice</a>'
            "</body></html>"
        ),
    ).insert()
    upgrade_full_pdf = make_text_pdf(
        [
            "Blinkit Tax Invoice",
            "Dark Store: Whitefield Hub",
            "Order ID: BLK-UPGRADE-505",
            "2 x Greek Yogurt          ₹190.00",
            "Handling Charge            ₹10.00",
            "Delivery Charge            ₹15.00",
            "Grand Total               ₹215.00",
        ]
    )

    def _recovered_transport(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://cdn.blinkit.com/invoices/missing.pdf":
            return httpx.Response(200, headers={"Content-Type": "application/pdf"}, content=recovered_pdf)
        if str(request.url) == "https://trk.blinkit.com/ls/click?upn=upg505":
            return httpx.Response(302, headers={"Location": "https://cdn.blinkit.com/invoices/BLK-UPGRADE-505.pdf"})
        if str(request.url) == "https://cdn.blinkit.com/invoices/BLK-UPGRADE-505.pdf":
            return httpx.Response(200, headers={"Content-Type": "application/pdf"}, content=upgrade_full_pdf)
        return httpx.Response(404)

    async def _patched_fetch_recovered(
        html_content: str | None,
        text_content: str | None = None,
        *,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
        resolve_dns: bool | None = None,
    ):
        async with httpx.AsyncClient(transport=httpx.MockTransport(_recovered_transport)) as client:
            return await _orig_fetch(
                html_content,
                text_content,
                settings=settings,
                http_client=client,
                resolve_dns=False,
            )

    monkeypatch.setattr(sync_engine, "fetch_blinkit_invoice_pdf_from_email", _patched_fetch_recovered)
    reparse_resp = await client.post("/api/sync/reparse", json={"service": "blinkit", "include_failed": True})
    assert reparse_resp.status_code == 200
    reparse_data = reparse_resp.json()
    assert reparse_data["evaluated"] == 2
    assert reparse_data["processed"] == 2
    assert reparse_data["bills_created"] == 1
    assert reparse_data["bills_upgraded"] == 1
    recovered_bill = await Bill.find_one({"source_service": "blinkit", "order_ref": "BLK-404"})
    assert recovered_bill is not None
    assert recovered_bill.total_paid == 180.0
    assert recovered_bill.detail_level == DetailLevel.FULL

    upgraded_bill = await Bill.get(existing_totals_bill.id)
    assert upgraded_bill is not None
    assert upgraded_bill.detail_level == DetailLevel.FULL
    assert upgraded_bill.source_type == SourceType.PDF
    assert upgraded_bill.merchant_name == "Blinkit - Whitefield Hub"
    assert len(upgraded_bill.items) == 1
    assert upgraded_bill.items[0].name == "Greek Yogurt"
    assert upgraded_bill.charges.handling_fee == 10.0
    assert upgraded_bill.charges.delivery_fee == 15.0
    assert upgraded_bill.metadata["invoice_source"] == "email_link"


async def test_sync_prefers_itemized_zomato_over_fee_invoice_upgrades_and_drains_forwarded_blinkit(
    sync_client: tuple[httpx.AsyncClient, DatabaseManager],
    sync_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sync never picks 0-item Zomato fee PDF over itemized Order_ID PDF, upgrades incomplete bills, and drains forwarded Blinkit subjects."""
    client, _ = sync_client
    await _connect_gmail_in_db(sync_settings)

    summary_pdf_1 = build_pdf_bytes(
        [
            PDFPageSpec(
                text_lines=[
                    (40, 760, "Zomato Food Order: Summary and Receipt"),
                    (40, 740, "Order ID: 8914588037"),
                    (40, 725, "Restaurant Name: Anand Sweets And Savouries"),
                    (40, 695, "Item"),
                    (250, 695, "Quantity"),
                    (330, 695, "Unit Price"),
                    (420, 695, "Total Price"),
                    (40, 678, "Dal Makhani"),
                    (260, 678, "1"),
                    (335, 678, "₹330"),
                    (425, 678, "₹330"),
                    (320, 650, "Taxes"),
                    (425, 650, "₹16.50"),
                    (240, 632, "Restaurant Packaging Charges"),
                    (425, 618, "₹15"),
                    (330, 595, "Total"),
                    (420, 595, "₹361.50"),
                ]
            )
        ]
    )
    summary_pdf_2 = build_pdf_bytes(
        [
            PDFPageSpec(
                text_lines=[
                    (40, 760, "Zomato Food Order: Summary and Receipt"),
                    (40, 740, "Order ID: 8919773448"),
                    (40, 725, "Restaurant Name: SALT - Indian Restaurant"),
                    (40, 695, "Item"),
                    (250, 695, "Quantity"),
                    (330, 695, "Unit Price"),
                    (420, 695, "Total Price"),
                    (40, 678, "Lachcha Paratha"),
                    (260, 678, "1"),
                    (335, 678, "₹95"),
                    (425, 678, "₹95"),
                    (40, 660, "Saag Paneer"),
                    (260, 660, "1"),
                    (335, 660, "₹420"),
                    (425, 660, "₹420"),
                    (320, 638, "Taxes"),
                    (425, 638, "₹23.59"),
                    (240, 622, "Restaurant Packaging Charges"),
                    (425, 608, "₹28"),
                    (250, 590, "Delivery charge subtotal"),
                    (425, 590, "₹55"),
                    (250, 574, "Donate ₹4 to Feeding India"),
                    (425, 574, "₹4"),
                    (300, 558, "Platform fee"),
                    (425, 558, "₹14.99"),
                    (245, 542, "Free Delivery with Gold"),
                    (422, 542, "(₹55)"),
                    (260, 526, "Coupon - (ENJOY125ON499)"),
                    (422, 526, "(₹125)"),
                    (330, 504, "Total"),
                    (420, 504, "₹460.59"),
                ]
            )
        ]
    )
    user_charge_pdf = make_text_pdf(
        [
            "Tax Invoice",
            "ETERNAL LIMITED (FORMERLY KNOWN AS ZOMATO LIMITED)",
            "Order id 8919773448",
            "1 Platform fee 14.99 1.35 1.35 17.69",
            "Total 17.69",
        ]
    )
    forwarded_blinkit_pdf = make_text_pdf(
        [
            "Tax Invoice",
            "Blink Commerce Private Limited",
            "Dark Store: Indiranagar Hub",
            "Order ID: 4208871439",
            "1 x Farm Fresh Banana   ₹49.00",
            "Handling Charge   ₹5.00",
            "Grand Total   ₹54.00",
        ]
    )

    # 1) Legacy PR 5 TOTALS_ONLY email-sourced Zomato bill with unread PDF attachment
    legacy_bill = await Bill(
        source_service="zomato",
        vertical="food",
        order_ref="8914588037",
        merchant_name="Anand Sweets And Savouries",
        order_date=datetime(2026, 12, 3, 15, 0, tzinfo=timezone.utc),
        total_paid=361.50,
        detail_level=DetailLevel.TOTALS_ONLY,
        source_type=SourceType.EMAIL,
        source_email_id="msg-zom-legacy",
        parser_version="1.0.0",
    ).insert()
    await ProcessedEmail(
        gmail_message_id="msg-zom-legacy",
        sender="Zomato Order <noreply@zomato.com>",
        subject="Your Zomato order from Anand Sweets And Savouries",
        received_at=datetime(2026, 12, 3, 15, 0, tzinfo=timezone.utc),
        status=ProcessedEmailStatus.PROCESSED,
        service_detected="zomato",
        bill_id=str(legacy_bill.id),
        has_pdf_attachment=True,
    ).insert()

    # 2) Zomato bill previously poisoned by 0-item User_Charge_Invoice (FULL, ₹17.69, 0 items)
    poisoned_bill = await Bill(
        source_service="zomato",
        vertical="food",
        order_ref="8919773448",
        merchant_name="Zomato Order",
        order_date=datetime(2026, 12, 4, 16, 0, tzinfo=timezone.utc),
        charges=BillCharges(platform_fee=17.69),
        total_paid=17.69,
        detail_level=DetailLevel.FULL,
        source_type=SourceType.PDF,
        source_email_id="msg-zom-salt",
        source_file_path="User_Charge_Invoice8919773448.pdf",
        parser_version="pdf:1.0.0",
    ).insert()
    await ProcessedEmail(
        gmail_message_id="msg-zom-salt",
        sender="Zomato Order <noreply@zomato.com>",
        subject="Your Zomato order from SALT - Indian Restaurant",
        received_at=datetime(2026, 12, 4, 16, 0, tzinfo=timezone.utc),
        status=ProcessedEmailStatus.PROCESSED,
        service_detected="zomato",
        bill_id=str(poisoned_bill.id),
        has_pdf_attachment=True,
    ).insert()

    # 3) Previously SKIPPED forwarded Blinkit email from user's own Gmail address
    await ProcessedEmail(
        gmail_message_id="msg-blk-fwd",
        sender="Saksham <user@gmail.com>",
        subject="Blinkit RetailForwardOrder_4208871439_merged.pdf",
        received_at=datetime(2026, 12, 5, 18, 30, tzinfo=timezone.utc),
        status=ProcessedEmailStatus.SKIPPED,
        service_detected=None,
    ).insert()

    def _blinkit_s3_transport(request: httpx.Request) -> httpx.Response:
        if "RetailForwardOrder_4208871439_merged.pdf" in str(request.url):
            return httpx.Response(
                200,
                headers={"Content-Type": "application/pdf"},
                content=forwarded_blinkit_pdf,
            )
        return httpx.Response(404)

    from app.services import blinkit_invoice as blinkit_invoice_mod

    _orig_fetch = blinkit_invoice_mod.fetch_blinkit_invoice_pdf_from_email

    async def _patched_fetch(
        html_content: str | None,
        text_content: str | None = None,
        *,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
        resolve_dns: bool | None = None,
    ):
        async with httpx.AsyncClient(transport=httpx.MockTransport(_blinkit_s3_transport)) as http:
            return await _orig_fetch(
                html_content,
                text_content,
                settings=settings,
                http_client=http,
                resolve_dns=False,
            )

    monkeypatch.setattr(sync_engine, "fetch_blinkit_invoice_pdf_from_email", _patched_fetch)

    fake_gmail = FakeGmailResource(
        profile_history_id="9800",
        initial_ids=["msg-zom-legacy", "msg-zom-salt", "msg-blk-fwd"],
        messages={
            "msg-zom-legacy": _make_message(
                "msg-zom-legacy",
                sender="Zomato Order <noreply@zomato.com>",
                subject="Your Zomato order from Anand Sweets And Savouries",
                html="<html><body>Anand Sweets Total ₹361.50</body></html>",
                pdf_filename="Order_ID_8914588037.pdf",
                pdf_attachment_id="att-leg-1",
            ),
            "msg-zom-salt": {
                "id": "msg-zom-salt",
                "threadId": "thr-salt",
                "historyId": "9700",
                "internalDate": str(int(datetime(2026, 12, 4, 16, 0, tzinfo=timezone.utc).timestamp() * 1000)),
                "snippet": "Your Zomato order",
                "payload": {
                    "headers": [
                        {"name": "From", "value": "Zomato Order <noreply@zomato.com>"},
                        {"name": "Subject", "value": "Your Zomato order from SALT - Indian Restaurant"},
                        {"name": "Date", "value": "Fri, 04 Dec 2026 16:00:00 +0000"},
                    ],
                    "parts": [
                        {
                            "mimeType": "text/html",
                            "body": {
                                "data": base64.urlsafe_b64encode(
                                    b"<html><body>SALT Order</body></html>"
                                ).decode("ascii")
                            },
                        },
                        {
                            "filename": "User_Charge_Invoice8919773448.pdf",
                            "mimeType": "application/pdf",
                            "body": {"attachmentId": "att-fee-only", "size": len(user_charge_pdf)},
                        },
                        {
                            "filename": "Order_ID_8919773448.pdf",
                            "mimeType": "application/pdf",
                            "body": {"attachmentId": "att-salt-summary", "size": len(summary_pdf_2)},
                        },
                    ],
                },
            },
            "msg-blk-fwd": _make_message(
                "msg-blk-fwd",
                sender="Saksham <user@gmail.com>",
                subject="Blinkit RetailForwardOrder_4208871439_merged.pdf",
                html=(
                    '<html><body><a href="https://blinkit-invoicing-service.s3.ap-southeast-1.amazonaws.com/'
                    'invoicing-service/order-merged-invoices/2026-12-05/RetailForwardOrder_4208871439_merged.pdf">'
                    "https://blinkit-invoicing-service.s3.ap-southeast-1.amazonaws.com/...</a></body></html>"
                ),
            ),
        },
        attachments={
            ("msg-zom-legacy", "att-leg-1"): summary_pdf_1,
            ("msg-zom-salt", "att-fee-only"): user_charge_pdf,
            ("msg-zom-salt", "att-salt-summary"): summary_pdf_2,
        },
    )
    monkeypatch.setattr(sync_engine, "build_gmail_service", AsyncMock(return_value=fake_gmail))

    resp = await client.post(
        "/api/sync/trigger",
        json={"force_full_backfill": True, "upgrade_incomplete": True, "max_results": 50},
    )
    assert resp.status_code == 200
    summary = resp.json()["summary"]
    assert summary["processed"] == 3
    assert summary["bills_upgraded"] == 2
    assert summary["bills_created"] == 1

    upgraded_legacy = await Bill.get(legacy_bill.id)
    assert upgraded_legacy is not None
    assert upgraded_legacy.detail_level == DetailLevel.FULL
    assert [i.name for i in upgraded_legacy.items] == ["Dal Makhani"]
    assert upgraded_legacy.charges.packaging_fee == 15.0

    upgraded_salt = await Bill.get(poisoned_bill.id)
    assert upgraded_salt is not None
    assert upgraded_salt.merchant_name == "SALT - Indian Restaurant"
    assert upgraded_salt.detail_level == DetailLevel.FULL
    assert upgraded_salt.total_paid == 460.59
    assert [i.name for i in upgraded_salt.items] == ["Lachcha Paratha", "Saag Paneer"]
    assert upgraded_salt.charges.packaging_fee == 28.0
    assert upgraded_salt.charges.delivery_fee == 0.0

    blinkit_bill = await Bill.find_one({"source_service": "blinkit", "order_ref": "4208871439"})
    assert blinkit_bill is not None
    assert blinkit_bill.detail_level == DetailLevel.FULL
    assert blinkit_bill.total_paid == 54.0
    assert [i.name for i in blinkit_bill.items] == ["Farm Fresh Banana"]


async def test_sync_prefers_order_id_over_higher_pre_coupon_order_invoice_and_stores_all_pdfs(
    sync_client: tuple[httpx.AsyncClient, DatabaseManager],
    sync_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sync upgrades Order_Invoice (pre-coupon, no time) to Order_ID (IST time, post-coupon) and stores all PDFs."""
    client, _ = sync_client
    await _connect_gmail_in_db(sync_settings)

    order_invoice_pdf = make_text_pdf(
        [
            "Tax Invoice",
            "Restaurant Name: BLR Brewing Co.",
            "Order ID: 8905928892",
            "Invoice Date: 01/12/2026",
            "1 x Classic Fries    ₹250.00",
            "1 x Brewed Ginger Ale    ₹200.00",
            "Taxes    ₹22.50",
            "Total    ₹472.50",
        ]
    )
    order_summary_pdf = make_text_pdf(
        [
            "Zomato Limited",
            "Order Summary",
            "Restaurant Name: BLR Brewing Co.",
            "Order ID: 8905928892",
            "Order Time: 01 December 2026, 07:55 PM",
            "1 x Classic Fries    ₹250.00",
            "1 x Brewed Ginger Ale    ₹200.00",
            "Taxes    ₹22.50",
            "Platform fee    ₹10.00",
            "Coupon - (BREW50)    (₹50.00)",
            "Total    ₹432.50",
        ]
    )
    fee_invoice_pdf = make_text_pdf(
        [
            "Zomato Limited",
            "Tax Invoice (User Charges)",
            "Order ID: 8905928892",
            "Platform fee    ₹10.00",
            "Grand Total    ₹10.00",
        ]
    )

    # Seed an older bill poisoned by Order_Invoice (higher pre-coupon total_paid, 00:00 IST date-only)
    legacy_invoice_bill = await Bill(
        source_service="zomato",
        vertical="food",
        order_ref="8905928892",
        merchant_name="BLR Brewing Co.",
        order_date=datetime(2026, 11, 30, 18, 30, tzinfo=timezone.utc),
        items=[
            BillItem(name="Classic Fries", quantity=1, unit_price=250.0, line_total=250.0),
            BillItem(name="Brewed Ginger Ale", quantity=1, unit_price=200.0, line_total=200.0),
        ],
        charges=BillCharges(taxes=22.5),
        total_paid=472.5,
        detail_level=DetailLevel.FULL,
        source_type=SourceType.PDF,
        source_email_id="msg-blr-multi",
        source_file_path="Order_Invoice8905928892.pdf",
        parser_version="pdf:1.0.0",
    ).insert()
    await ProcessedEmail(
        gmail_message_id="msg-blr-multi",
        sender="Zomato Order <noreply@zomato.com>",
        subject="Your Zomato order from BLR Brewing Co.",
        received_at=datetime(2026, 12, 1, 14, 28, tzinfo=timezone.utc),
        status=ProcessedEmailStatus.PROCESSED,
        service_detected="zomato",
        bill_id=str(legacy_invoice_bill.id),
        has_pdf_attachment=True,
    ).insert()

    msg = {
        "id": "msg-blr-multi",
        "threadId": "thr-blr",
        "historyId": "9900",
        "internalDate": str(int(datetime(2026, 12, 1, 14, 28, tzinfo=timezone.utc).timestamp() * 1000)),
        "snippet": "Your Zomato order",
        "payload": {
            "headers": [
                {"name": "From", "value": "Zomato Order <noreply@zomato.com>"},
                {"name": "Subject", "value": "Your Zomato order from BLR Brewing Co."},
                {"name": "Date", "value": "Tue, 01 Dec 2026 14:28:00 +0000"},
            ],
            "parts": [
                {
                    "mimeType": "text/html",
                    "body": {"data": base64.urlsafe_b64encode(b"<html><body>BLR</body></html>").decode("ascii")},
                },
                {
                    "filename": "Order_Invoice8905928892.pdf",
                    "mimeType": "application/pdf",
                    "body": {"attachmentId": "att-blr-inv", "size": len(order_invoice_pdf)},
                },
                {
                    "filename": "User_Charge_Invoice8905928892.pdf",
                    "mimeType": "application/pdf",
                    "body": {"attachmentId": "att-blr-fee", "size": len(fee_invoice_pdf)},
                },
                {
                    "filename": "Order_ID_8905928892.pdf",
                    "mimeType": "application/pdf",
                    "body": {"attachmentId": "att-blr-sum", "size": len(order_summary_pdf)},
                },
            ],
        },
    }
    fake_gmail = FakeGmailResource(
        profile_history_id="9910",
        initial_ids=["msg-blr-multi"],
        messages={"msg-blr-multi": msg},
        attachments={
            ("msg-blr-multi", "att-blr-inv"): order_invoice_pdf,
            ("msg-blr-multi", "att-blr-fee"): fee_invoice_pdf,
            ("msg-blr-multi", "att-blr-sum"): order_summary_pdf,
        },
    )
    monkeypatch.setattr(sync_engine, "build_gmail_service", AsyncMock(return_value=fake_gmail))

    resp = await client.post(
        "/api/sync/trigger",
        json={"force_full_backfill": True, "upgrade_incomplete": True, "max_results": 20},
    )
    assert resp.status_code == 200
    assert resp.json()["summary"]["bills_upgraded"] == 1

    upgraded = await Bill.get(legacy_invoice_bill.id)
    assert upgraded is not None
    assert upgraded.total_paid == 432.5
    assert upgraded.discounts.coupon_code == "BREW50"
    assert upgraded.discounts.coupon_discount == 50.0
    # 07:55 PM IST == 14:25 UTC
    assert upgraded.order_date == datetime(2026, 12, 1, 14, 25, tzinfo=timezone.utc)
    assert upgraded.metadata.get("order_date_has_time") is True
    assert len(upgraded.source_pdfs) == 3
    assert [p.filename for p in upgraded.source_pdfs] == [
        "Zomato_BLR_Brewing_Co_Order_Summary_8905928892.pdf",
        "Zomato_BLR_Brewing_Co_Restaurant_Invoice_8905928892.pdf",
        "Zomato_BLR_Brewing_Co_Platform_Fee_Invoice_8905928892.pdf",
    ]
    assert await StoredPDF.count() == 3


async def test_sync_bundles_three_district_emails_and_resolves_uber_download_pdf_link(
    sync_client: tuple[httpx.AsyncClient, DatabaseManager],
    sync_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """District's 3 simultaneous emails merge into one FULL bill with 2 stored PDFs, and Uber captures Download PDF link."""
    client, _ = sync_client
    await _connect_gmail_in_db(sync_settings)

    dist_summary_pdf = make_text_pdf(
        [
            "Order Summary and Receipt",
            "ORDER ID 10000088485596",
            "Ramayana (U · Hindi · IMAX 3D)",
            "Movie Ticket    ₹1500.00",
            "Booking Fee    ₹88.50",
            "Total    ₹1588.50",
            "Includes Tax    ₹13.50",
            "feedback@district.in",
        ]
    )
    dist_charges_pdf = make_text_pdf(
        [
            "Tax Invoice",
            "ORBGEN TECHNOLOGIES PRIVATE LIMITED",
            "Order ID: 10000088485596",
            "Booking ID: TUAUDVV",
            "Cinema Name & Address: PVR Nexus, Bengaluru",
            "Booking Charge    ₹75.00",
            "IGST @18%    ₹13.50",
            "Grand Total    ₹88.50",
        ]
    )

    ticket_html = """
    <html><body>
      <p>Order ID : 10000088485596</p>
      <p>Ramayana</p><p>(U) | Hindi | IMAX 3D</p>
      <table>
        <tr><td>Booking ID</td><td>TUAUDVV</td></tr>
        <tr><td>Date &amp; Time</td><td>Sunday, 15 November 2026 | 6:25 PM</td></tr>
        <tr><td>Theatre</td><td>PVR Nexus, Bengaluru</td></tr>
        <tr><td>Screen</td><td>AUDI 1 IMAX</td></tr>
        <tr><td>Seats</td><td>QR - P21</td></tr>
      </table>
      <table><tr><td>Tickets</td><td>₹1500</td></tr></table>
      <table><tr><td>1 x Classic tickets @ ₹1500 each</td><td>₹1500</td></tr></table>
      <table><tr><td>Taxes &amp; Fees</td><td>₹88.50</td></tr></table>
      <table><tr><td>Total Amount Paid</td><td>₹1588.50</td></tr></table>
      <table><tr><td colspan="2">Payment</td></tr><tr><td>Samsung Pay UPI</td><td>₹1588.50</td></tr></table>
    </body></html>
    """

    # Seed legacy partial/needs-check District ticket bill + 2 previously SKIPPED companion emails
    legacy_dist = await Bill(
        source_service="district",
        vertical="events",
        order_ref="TUAUDVV",
        merchant_name="Ramayana is confirmed",
        order_date=datetime(2026, 11, 9, 20, 32, tzinfo=timezone.utc),
        total_paid=1588.5,
        detail_level=DetailLevel.PARSED_NEEDS_CHECK,
        source_type=SourceType.EMAIL,
        source_email_id="msg-dist-ticket",
        parser_version="1.1.0",
    ).insert()
    await ProcessedEmail(
        gmail_message_id="msg-dist-ticket",
        sender="District <noreply@district.in>",
        subject="It’s Showtime! Your movie ticket for Ramayana is confirmed",
        received_at=datetime(2026, 11, 9, 20, 32, 31, tzinfo=timezone.utc),
        status=ProcessedEmailStatus.PROCESSED,
        service_detected="district",
        bill_id=str(legacy_dist.id),
        raw_html=ticket_html,
    ).insert()
    await ProcessedEmail(
        gmail_message_id="msg-dist-summary",
        sender="District <noreply@district.in>",
        subject="Bill summary for your movie booking",
        received_at=datetime(2026, 11, 9, 20, 32, 30, tzinfo=timezone.utc),
        status=ProcessedEmailStatus.SKIPPED,
        service_detected="district",
        has_pdf_attachment=True,
    ).insert()
    await ProcessedEmail(
        gmail_message_id="msg-dist-invoice",
        sender="District <noreply@district.in>",
        subject="Invoice for your movie booking",
        received_at=datetime(2026, 11, 9, 20, 32, 28, tzinfo=timezone.utc),
        status=ProcessedEmailStatus.SKIPPED,
        service_detected="district",
        has_pdf_attachment=True,
    ).insert()

    uber_html = """
    <html><body>
      <h2>Total ₹168.68</h2>
      <p>Uber Auto</p>
      <p>Pickup: Indiranagar</p>
      <p>Drop: Koramangala</p>
      <table>
        <tr><td>Download the receipt in a PDF format</td><td><a href="https://click.uber.com/f/a/receipt-btn"></a><span>Download PDF</span></td></tr>
      </table>
    </body></html>
    """
    from app.services import uber_receipt as uber_receipt_mod

    _orig_uber_resolve = uber_receipt_mod.resolve_uber_receipt_pdf
    direct_uber_pdf_url = "https://riders.uber.com/trips/b203d691-d41b-4311-b5df-f31bb77ad8f9/receipt?contentType=PDF"

    def _uber_transport(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://click.uber.com/f/a/receipt-btn":
            return httpx.Response(302, headers={"Location": direct_uber_pdf_url})
        if url == direct_uber_pdf_url:
            return httpx.Response(
                302,
                headers={"Location": f"https://auth.uber.com/v2/?next_url={direct_uber_pdf_url}"},
            )
        return httpx.Response(403)

    async def _patched_uber_resolve(
        html_content: str | None,
        text_content: str | None = None,
        *,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
        resolve_dns: bool | None = None,
    ):
        async with httpx.AsyncClient(transport=httpx.MockTransport(_uber_transport)) as http:
            return await _orig_uber_resolve(
                html_content,
                text_content,
                settings=settings,
                http_client=http,
                resolve_dns=False,
            )

    monkeypatch.setattr(sync_engine, "resolve_uber_receipt_pdf", _patched_uber_resolve)

    fake_gmail = FakeGmailResource(
        profile_history_id="9950",
        initial_ids=[
            "msg-dist-ticket",
            "msg-dist-summary",
            "msg-dist-invoice",
            "msg-uber-link",
        ],
        messages={
            "msg-dist-ticket": _make_message(
                "msg-dist-ticket",
                sender="District <noreply@district.in>",
                subject="It’s Showtime! Your movie ticket for Ramayana is confirmed",
                received_at="Mon, 09 Nov 2026 20:32:31 +0000",
                html=ticket_html,
            ),
            "msg-dist-summary": _make_message(
                "msg-dist-summary",
                sender="District <noreply@district.in>",
                subject="Bill summary for your movie booking",
                received_at="Mon, 09 Nov 2026 20:32:30 +0000",
                html="<html><body>Please find the order bill summary attached.</body></html>",
                pdf_filename="bill-summary-10000088485596.pdf",
                pdf_attachment_id="att-dist-sum",
            ),
            "msg-dist-invoice": _make_message(
                "msg-dist-invoice",
                sender="District <noreply@district.in>",
                subject="Invoice for your movie booking",
                received_at="Mon, 09 Nov 2026 20:32:28 +0000",
                html="<html><body>Please find your invoice(s) attached.</body></html>",
                pdf_filename="Charges Invoice - Order 10000088485596 - Ticketnew.pdf",
                pdf_attachment_id="att-dist-chg",
            ),
            "msg-uber-link": _make_message(
                "msg-uber-link",
                sender="Uber Receipts <noreply@uber.com>",
                subject="Your Monday afternoon trip with Uber",
                received_at="Mon, 30 Nov 2026 10:50:09 +0000",
                html=uber_html,
            ),
        },
        attachments={
            ("msg-dist-summary", "att-dist-sum"): dist_summary_pdf,
            ("msg-dist-invoice", "att-dist-chg"): dist_charges_pdf,
        },
    )
    monkeypatch.setattr(sync_engine, "build_gmail_service", AsyncMock(return_value=fake_gmail))

    resp = await client.post(
        "/api/sync/trigger",
        json={"force_full_backfill": True, "upgrade_incomplete": True, "max_results": 20},
    )
    assert resp.status_code == 200

    # Strictly ONE unified District bill (no duplicate Rs.88.50 bill!)
    dist_bills = await Bill.find({"source_service": "district"}).to_list()
    assert len(dist_bills) == 1
    dbill = dist_bills[0]
    assert dbill.merchant_name == "Ramayana"
    assert dbill.order_ref == "TUAUDVV"
    assert dbill.detail_level == DetailLevel.FULL
    assert dbill.total_paid == 1588.5
    assert [i.name for i in dbill.items] == ["Classic tickets @ ₹1500 each"]
    assert dbill.charges.convenience_fee == 75.0
    assert dbill.charges.taxes == 13.5
    assert dbill.metadata.get("district_order_id") == "10000088485596"
    assert dbill.metadata.get("venue") == "PVR Nexus, Bengaluru"
    assert dbill.metadata.get("screen") == "AUDI 1 IMAX"
    assert dbill.metadata.get("seats") == "QR - P21"
    assert len(dbill.source_pdfs) == 2
    assert {p.filename for p in dbill.source_pdfs} == {
        "District_Ramayana_Bill_Summary_TUAUDVV.pdf",
        "District_Ramayana_Charges_Invoice_TUAUDVV.pdf",
    }

    # All 3 companion District emails are PROCESSED and linked to the same unified bill
    for mid in ("msg-dist-ticket", "msg-dist-summary", "msg-dist-invoice"):
        pe = await ProcessedEmail.find_one(ProcessedEmail.gmail_message_id == mid)
        assert pe is not None
        assert pe.status == ProcessedEmailStatus.PROCESSED
        assert pe.bill_id == str(dbill.id)

    # Uber bill captures the resolved direct riders.uber.com PDF link cleanly
    ubill = await Bill.find_one({"source_service": "uber"})
    assert ubill is not None
    assert ubill.metadata.get("receipt_pdf_url") == direct_uber_pdf_url
    assert ubill.metadata.get("receipt_pdf_requires_auth") is True


async def test_reparse_upgrades_legacy_uber_bill_to_v14_and_preserves_pdf_link(
    sync_client: tuple[httpx.AsyncClient, DatabaseManager],
    sync_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /api/sync/reparse upgrades legacy v1.1.0 Totals-only Uber bills to v1.4.0 FULL metadata."""
    client, _ = sync_client
    await _connect_gmail_in_db(sync_settings)
    monkeypatch.setattr(sync_engine, "resolve_uber_receipt_pdf", AsyncMock(return_value=None))

    legacy_bill = await Bill(
        source_service="uber",
        vertical="rides",
        merchant_name="Uber Trip",
        order_date=datetime(2026, 11, 30, 10, 20, tzinfo=timezone.utc),
        items=[],
        charges=BillCharges(),
        discounts=BillDiscounts(),
        total_paid=168.68,
        detail_level=DetailLevel.TOTALS_ONLY,
        source_type=SourceType.EMAIL,
        source_email_id="msg-legacy-uber-14",
        parser_version="1.1.0",
        metadata={
            "vehicle_type": "Uber Trip",
            "distance_km": 8.37,
            "duration_minutes": 27,
            "driver_name": "Muniraju",
            "receipt_pdf_url": "https://riders.uber.com/trips/abc/receipt?contentType=PDF",
            "receipt_pdf_requires_auth": True,
        },
    ).insert()

    uber_html = """
    <html><body>
      <p>Nov 30, 2026</p><p>3:50 PM</p>
      <table>
        <tr><td>Total</td><td>₹168.68</td></tr>
        <tr><td>Suggested fare</td><td>₹165.68</td></tr>
        <tr><td>Insurance</td><td>₹3.00</td></tr>
        <tr><td>Cash</td><td>₹168.68</td></tr>
      </table>
      <p>Trip details</p><p>Auto Saver</p><p>8.37 kilometres, 27 minutes</p>
      <p>License Plate:</p><p>KA02AE9053</p>
      <p>3:52 PM</p><p>43, Bairasandra Main Rd, Bengaluru 560093</p>
      <p>4:19 PM</p><p>Shop No 656, ITPL Main Rd, Bengaluru 560037</p>
      <img src="https://static-maps.uber.com/map?marker=lat%3A12.97915%24lng%3A77.66624%24icon%3Aorigin%402x.png&marker=lat%3A12.95846%24lng%3A77.71572%24icon%3Adestination%402x.png" alt="" />
      <p>You rode with Muniraju</p><p>4.98</p>
    </body></html>
    """
    await ProcessedEmail(
        gmail_message_id="msg-legacy-uber-14",
        sender="Uber Receipts <noreply@uber.com>",
        subject="Your Monday afternoon trip with Uber",
        received_at=datetime(2026, 11, 30, 10, 50, tzinfo=timezone.utc),
        status=ProcessedEmailStatus.PROCESSED,
        service_detected="uber",
        bill_id=str(legacy_bill.id),
        raw_html=uber_html,
    ).insert()

    reparse_resp = await client.post(
        "/api/sync/reparse",
        json={"service": "uber", "upgrade_incomplete": True},
    )
    assert reparse_resp.status_code == 200
    assert reparse_resp.json()["bills_upgraded"] == 1

    upgraded = await Bill.get(legacy_bill.id)
    assert upgraded is not None
    assert upgraded.merchant_name == "Auto Saver"
    assert upgraded.detail_level == DetailLevel.FULL
    assert upgraded.parser_version == "1.4.0"
    assert upgraded.charges.other_charges == 3.0
    assert upgraded.metadata["pickup_time"] == "3:52 PM"
    assert upgraded.metadata["drop_time"] == "4:19 PM"
    assert upgraded.metadata["license_plate"] == "KA02AE9053"
    assert upgraded.metadata["driver_rating"] == 4.98
    assert upgraded.metadata["pickup_lat"] == 12.97915
    assert upgraded.metadata["drop_lat"] == 12.95846
    assert upgraded.metadata["receipt_pdf_url"] == "https://riders.uber.com/trips/abc/receipt?contentType=PDF"
