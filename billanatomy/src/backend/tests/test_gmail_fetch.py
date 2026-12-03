"""Unit tests for Gmail API fetching, retry backoff, MIME decoding, and PDF extraction."""

from __future__ import annotations

import base64
from datetime import timezone
import hashlib
from typing import Any
from unittest.mock import MagicMock

from google.auth.exceptions import RefreshError
from googleapiclient.errors import HttpError
import httplib2
import pytest

from app.config import Settings
from app.services import gmail as gmail_service


def _b64url(data: str | bytes) -> str:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _make_http_error(
    status: int,
    *,
    reason: str = "error",
    retry_after: str | None = None,
) -> HttpError:
    headers: dict[str, str] = {"status": str(status)}
    if retry_after is not None:
        headers["retry-after"] = retry_after
    resp = httplib2.Response(headers)
    body = f'{{"error": {{"code": {status}, "errors": [{{"reason": "{reason}"}}]}}}}'.encode(
        "utf-8"
    )
    return HttpError(resp=resp, content=body)


def _gmail_settings(**overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "_env_file": None,
        "environment": "development",
        "sync_gmail_batch_delay_seconds": 0.0,
        "sync_max_retries": 2,
    }
    defaults.update(overrides)
    return Settings(**defaults)


async def test_fetch_emails_initial_paginates_dedupes_and_captures_history(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Initial backfill reads profile historyId and paginates deduplicated message IDs."""
    cfg = _gmail_settings()
    list_calls: list[dict[str, Any]] = []

    def list_fn(**kwargs: Any) -> MagicMock:
        list_calls.append(kwargs)
        req = MagicMock()
        if kwargs.get("pageToken") is None:
            req.execute.return_value = {
                "messages": [{"id": "m1"}, {"id": "m2"}],
                "nextPageToken": "page-2",
            }
        else:
            req.execute.return_value = {
                "messages": [{"id": "m2"}, {"id": "m3"}, {"id": "m4"}],
            }
        return req

    profile_req = MagicMock()
    profile_req.execute.return_value = {"emailAddress": "u@gmail.com", "historyId": "777001"}

    users_mock = MagicMock()
    users_mock.getProfile.return_value = profile_req
    users_mock.messages.return_value.list.side_effect = list_fn

    service = MagicMock()
    service.users.return_value = users_mock

    result = await gmail_service.fetch_emails_initial(
        max_results=3,
        query="from:no-reply@zomato.com",
        service=service,
        settings=cfg,
    )
    assert result.latest_history_id == "777001"
    assert result.message_ids == ["m1", "m2", "m3"]
    assert result.query == "from:no-reply@zomato.com"
    assert len(list_calls) == 2
    assert list_calls[0]["q"] == "from:no-reply@zomato.com"


async def test_fetch_emails_since_handles_history_drafts_and_expired_cursor() -> None:
    """Incremental history fetch filters drafts, deduplicates IDs, and flags expired historyId."""
    cfg = _gmail_settings()

    def history_fn(**kwargs: Any) -> MagicMock:
        req = MagicMock()
        if kwargs.get("pageToken") is None:
            req.execute.return_value = {
                "historyId": "888002",
                "history": [
                    {
                        "messagesAdded": [
                            {"message": {"id": "m-draft", "labelIds": ["DRAFT"]}},
                            {"message": {"id": "m-10", "labelIds": ["INBOX"]}},
                        ]
                    }
                ],
                "nextPageToken": "p2",
            }
        else:
            req.execute.return_value = {
                "historyId": "888009",
                "history": [
                    {
                        "messagesAdded": [
                            {"message": {"id": "m-10", "labelIds": ["INBOX"]}},
                            {"message": {"id": "m-11", "labelIds": ["INBOX", "UNREAD"]}},
                        ]
                    }
                ],
            }
        return req

    users_mock = MagicMock()
    users_mock.history.return_value.list.side_effect = history_fn
    service = MagicMock()
    service.users.return_value = users_mock

    res = await gmail_service.fetch_emails_since("777001", service=service, settings=cfg)
    assert res.message_ids == ["m-10", "m-11"]
    assert res.latest_history_id == "888009"
    assert res.history_records_count == 2

    # 404 from Gmail history.list signals stale historyId
    expired_req = MagicMock()
    expired_req.execute.side_effect = _make_http_error(404, reason="notFound")
    users_mock.history.return_value.list.side_effect = None
    users_mock.history.return_value.list.return_value = expired_req

    with pytest.raises(gmail_service.GmailHistoryExpiredError):
        await gmail_service.fetch_emails_since("100", service=service, settings=cfg)


async def test_execute_gmail_request_retries_rate_limits_and_maps_auth_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Rate limits (429) retry with backoff; exhausted retries and RefreshError map cleanly."""
    cfg = _gmail_settings(sync_max_retries=2)
    sleep_calls: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleep_calls.append(seconds)

    monkeypatch.setattr(gmail_service.asyncio, "sleep", fake_sleep)

    attempts = {"count": 0}

    def flaky_factory() -> MagicMock:
        req = MagicMock()

        def exec_fn() -> dict[str, str]:
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise _make_http_error(429, reason="rateLimitExceeded", retry_after="0.2")
            return {"ok": "yes"}

        req.execute.side_effect = exec_fn
        return req

    ok = await gmail_service._execute_gmail_request(flaky_factory, settings=cfg, operation="test")
    assert ok == {"ok": "yes"}
    assert attempts["count"] == 2
    assert len(sleep_calls) == 1

    # Exhaust retries -> GmailRateLimitError
    def always_503() -> MagicMock:
        req = MagicMock()
        req.execute.side_effect = _make_http_error(503, reason="backendError")
        return req

    with pytest.raises(gmail_service.GmailRateLimitError):
        await gmail_service._execute_gmail_request(always_503, settings=cfg, operation="test503")

    # RefreshError -> GmailNotConnectedError
    def revoked_factory() -> MagicMock:
        req = MagicMock()
        req.execute.side_effect = RefreshError("invalid_grant")
        return req

    with pytest.raises(gmail_service.GmailNotConnectedError):
        await gmail_service._execute_gmail_request(revoked_factory, settings=cfg, operation="auth")


def test_parse_email_headers_and_extract_html_and_text() -> None:
    """MIME walker extracts HTML & plain text across nested multipart payloads and normalizes dates."""
    message = {
        "id": "msg-html-1",
        "internalDate": "1764595200000",
        "payload": {
            "mimeType": "multipart/mixed",
            "headers": [
                {"name": "From", "value": "Zomato <no-reply@zomato.com>"},
                {"name": "Subject", "value": "=?UTF-8?B?WW91ciBab21hdG8gb3JkZXIgcmVjZWlwdA==?="},
                {"name": "Date", "value": "Tue, 01 Dec 2026 18:30:00 +0530"},
            ],
            "parts": [
                {
                    "mimeType": "multipart/alternative",
                    "parts": [
                        {
                            "mimeType": "text/plain",
                            "headers": [{"name": "Content-Type", "value": "text/plain; charset=utf-8"}],
                            "body": {"data": _b64url("Plain order total ₹450")},
                        },
                        {
                            "mimeType": "text/html",
                            "headers": [{"name": "Content-Type", "value": 'text/html; charset="UTF-8"'}],
                            "body": {"data": _b64url("<html><body><h1>Total ₹450</h1></body></html>")},
                        },
                    ],
                },
                {
                    "mimeType": "text/html",
                    "filename": "summary.html",
                    "headers": [{"name": "Content-Disposition", "value": 'attachment; filename="summary.html"'}],
                    "body": {"data": _b64url("<html>attachment html ignored for body</html>")},
                },
            ],
        },
    }

    headers = gmail_service.parse_email_headers(message)
    assert headers.sender == "Zomato <no-reply@zomato.com>"
    assert headers.subject == "Your Zomato order receipt"
    assert headers.received_at.tzinfo == timezone.utc
    assert headers.received_at.hour == 13
    assert headers.received_at.minute == 0

    html_body = gmail_service.extract_html_body(message)
    text_body = gmail_service.extract_text_body(message)
    assert html_body == "<html><body><h1>Total ₹450</h1></body></html>"
    assert text_body == "Plain order total ₹450"


async def test_extract_attachments_detects_and_downloads_pdf_parts() -> None:
    """PDF attachments (both application/pdf and octet-stream .pdf) are detected and downloaded."""
    cfg = _gmail_settings()
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n"
    expected_sha = hashlib.sha256(pdf_bytes).hexdigest()

    att_req = MagicMock()
    att_req.execute.return_value = {"data": _b64url(pdf_bytes), "size": len(pdf_bytes)}
    users_mock = MagicMock()
    users_mock.messages.return_value.attachments.return_value.get.return_value = att_req
    service = MagicMock()
    service.users.return_value = users_mock

    message = {
        "id": "msg-pdf-1",
        "payload": {
            "mimeType": "multipart/mixed",
            "parts": [
                {
                    "mimeType": "image/png",
                    "filename": "logo.png",
                    "headers": [{"name": "Content-Disposition", "value": "inline"}],
                    "body": {"attachmentId": "att-logo", "size": 1200},
                },
                {
                    "mimeType": "application/octet-stream",
                    "filename": "uber_invoice.pdf",
                    "headers": [{"name": "Content-Disposition", "value": 'attachment; filename="uber_invoice.pdf"'}],
                    "body": {"attachmentId": "att-pdf-1", "size": len(pdf_bytes)},
                },
            ],
        },
    }

    attachments = await gmail_service.extract_attachments(
        message,
        service=service,
        settings=cfg,
        download_pdfs=True,
    )
    assert len(attachments) == 1
    pdf_att = attachments[0]
    assert pdf_att.is_pdf is True
    assert pdf_att.filename == "uber_invoice.pdf"
    assert pdf_att.attachment_id == "att-pdf-1"
    assert pdf_att.data == pdf_bytes
    assert pdf_att.sha256 == expected_sha
    assert pdf_att.size_bytes == len(pdf_bytes)
