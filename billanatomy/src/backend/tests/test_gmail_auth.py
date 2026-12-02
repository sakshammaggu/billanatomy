"""End-to-end unit and API tests for Gmail OAuth2 flow, token encryption, refresh, and disconnect."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import parse_qs, urlparse
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from beanie import init_beanie
from cryptography.fernet import Fernet
from google.auth.exceptions import RefreshError

from app.config import Settings
from app.database import DatabaseManager
from app.main import create_app
from app.models import (
    DOCUMENT_MODELS,
    OAuthCredential,
    OAuthState,
    SyncState,
    SyncStatus,
)
from app.services import gmail as gmail_service
from app.utils.crypto import decrypt_secret, encrypt_secret
from tests.fake_mongo import InMemoryAsyncDatabase


@pytest.fixture
def oauth_settings() -> Settings:
    """Return isolated Settings configured for Google OAuth2 tests."""
    return Settings(
        _env_file=None,
        environment="development",
        frontend_uri="http://localhost:3000",
        backend_uri="http://localhost:8000",
        mongodb_uri="mongodb://localhost:27017",
        mongodb_db_name="billanatomy_test",
        google_client_id="test-client-id.apps.googleusercontent.com",
        google_client_secret="test-client-secret",
        google_auth_uri="https://accounts.google.com/o/oauth2/auth",
        google_token_uri="https://oauth2.googleapis.com/token",
        google_redirect_uri="http://localhost:8000/api/auth/google/callback",
        token_encryption_key=Fernet.generate_key().decode("ascii"),
        jwt_secret="test-jwt-secret",
    )


@pytest.fixture
async def initialized_fake_db() -> InMemoryAsyncDatabase:
    """Initialize Beanie ODM against an isolated in-memory database."""
    db = InMemoryAsyncDatabase()
    await init_beanie(database=db, document_models=DOCUMENT_MODELS)  # type: ignore[arg-type]
    return db


@pytest.fixture
async def oauth_api_client(
    oauth_settings: Settings,
    initialized_fake_db: InMemoryAsyncDatabase,
) -> tuple[httpx.AsyncClient, InMemoryAsyncDatabase]:
    """Yield an async httpx client bound to FastAPI with initialized Beanie ODM."""
    manager = DatabaseManager()
    manager._database = initialized_fake_db  # type: ignore[assignment]
    manager._beanie_initialized = True
    manager.connect = AsyncMock(return_value=initialized_fake_db)  # type: ignore[method-assign]
    manager.disconnect = AsyncMock(return_value=None)  # type: ignore[method-assign]
    manager.ping = AsyncMock(return_value=True)  # type: ignore[method-assign]

    app = create_app(oauth_settings, manager=manager)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client, initialized_fake_db


def _make_mock_google_transport(
    *,
    refresh_token: str | None = "refresh-tok-123",
    access_token: str = "access-tok-abc",
    scope: str = "https://www.googleapis.com/auth/gmail.readonly",
    email: str = "Shopper@Gmail.com",
    revoke_status: int = 200,
    captured_requests: list[tuple[str, str, str]] | None = None,
) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        body_text = request.content.decode("utf-8", errors="ignore")
        if captured_requests is not None:
            captured_requests.append((request.method, str(request.url), body_text))

        if str(request.url) == "https://oauth2.googleapis.com/token":
            payload: dict[str, Any] = {
                "access_token": access_token,
                "expires_in": 3600,
                "token_type": "Bearer",
                "scope": scope,
            }
            if refresh_token is not None:
                payload["refresh_token"] = refresh_token
            return httpx.Response(200, json=payload)

        if str(request.url) == gmail_service.GMAIL_PROFILE_URI:
            return httpx.Response(200, json={"emailAddress": email, "historyId": "999999"})

        if str(request.url) == gmail_service.GOOGLE_REVOKE_URI:
            return httpx.Response(revoke_status, json={})

        return httpx.Response(404, json={"error": "not_found"})

    return httpx.MockTransport(handler)


async def test_google_auth_url_requires_config_and_db(
    test_settings: Settings,
    mock_db_manager: DatabaseManager,
) -> None:
    """Missing Google OAuth env vars return 400 and offline DB returns 503."""
    app = create_app(test_settings, manager=mock_db_manager)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        resp_unconfigured = await client.get("/api/auth/google/url")
        assert resp_unconfigured.status_code == 400
        assert "not configured" in resp_unconfigured.json()["detail"].lower()

        mock_db_manager.ping = AsyncMock(return_value=False)  # type: ignore[method-assign]
        resp_db_down = await client.get("/api/auth/google/url")
        assert resp_db_down.status_code == 503


async def test_full_oauth_url_callback_encrypted_storage_and_status(
    oauth_api_client: tuple[httpx.AsyncClient, InMemoryAsyncDatabase],
    oauth_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Full flow creates PKCE+CSRF state, exchanges code, encrypts tokens, and reports status."""
    client, fake_db = oauth_api_client
    captured: list[tuple[str, str, str]] = []
    mock_transport = _make_mock_google_transport(captured_requests=captured)

    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        gmail_service.httpx,
        "AsyncClient",
        lambda **kwargs: real_async_client(transport=mock_transport, **kwargs),
    )

    initial_status = await client.get("/api/auth/status")
    assert initial_status.status_code == 200
    assert initial_status.json()["connected"] is False
    assert initial_status.json()["configured"] is True

    url_resp = await client.get("/api/auth/google/url")
    assert url_resp.status_code == 200
    auth_url = url_resp.json()["auth_url"]

    parsed = urlparse(auth_url)
    query = parse_qs(parsed.query)
    assert parsed.netloc == "accounts.google.com"
    assert query["scope"] == ["https://www.googleapis.com/auth/gmail.readonly"]
    assert query["access_type"] == ["offline"]
    assert query["prompt"] == ["consent"]
    assert query["code_challenge_method"] == ["S256"]
    assert len(query["state"][0]) > 10

    state_param = query["state"][0]
    stored_states = await OAuthState.find_all().to_list()
    assert len(stored_states) == 1
    assert "code_verifier" not in stored_states[0].encrypted_code_verifier

    cb_resp = await client.get(
        "/api/auth/google/callback",
        params={"code": "google-auth-code-1", "state": state_param},
        follow_redirects=False,
    )
    assert cb_resp.status_code == 302
    assert cb_resp.headers["location"] == "http://localhost:3000/auth/callback?status=success"

    # Verify code_verifier was forwarded to Google token endpoint
    token_reqs = [req for req in captured if req[1] == "https://oauth2.googleapis.com/token"]
    assert len(token_reqs) == 1
    assert "code_verifier=" in token_reqs[0][2]

    # Single-use state must now be deleted (replay rejected)
    assert await OAuthState.find_all().to_list() == []
    replay_resp = await client.get(
        "/api/auth/google/callback",
        params={"code": "google-auth-code-1", "state": state_param},
        follow_redirects=False,
    )
    assert replay_resp.status_code == 302
    assert "status=error" in replay_resp.headers["location"]
    assert "reason=invalid_state" in replay_resp.headers["location"]

    # Verify tokens are encrypted at rest in MongoDB and SyncState initialized cleanly
    raw_cred = await fake_db["oauth_credentials"].find_one({"provider": "google_gmail"})
    assert raw_cred is not None
    assert raw_cred["account_email"] == "shopper@gmail.com"
    assert "refresh-tok-123" not in raw_cred["encrypted_refresh_token"]
    assert "access-tok-abc" not in raw_cred["encrypted_access_token"]
    assert decrypt_secret(raw_cred["encrypted_refresh_token"], oauth_settings) == "refresh-tok-123"
    assert decrypt_secret(raw_cred["encrypted_access_token"], oauth_settings) == "access-tok-abc"

    sync_state = await SyncState.find_one(SyncState.source == "gmail")
    assert sync_state is not None
    assert sync_state.account_email == "shopper@gmail.com"
    assert sync_state.last_history_id is None
    assert sync_state.status == SyncStatus.IDLE

    status_resp = await client.get("/api/auth/status")
    assert status_resp.status_code == 200
    body = status_resp.json()
    assert body["connected"] is True
    assert body["email"] == "shopper@gmail.com"
    assert body["scopes"] == ["https://www.googleapis.com/auth/gmail.readonly"]
    assert body["needs_reauth"] is False


async def test_legacy_root_google_callback_route_alias(
    oauth_api_client: tuple[httpx.AsyncClient, InMemoryAsyncDatabase],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GET /auth/google/callback alias works seamlessly for redirect URIs without /api prefix."""
    client, _ = oauth_api_client
    mock_transport = _make_mock_google_transport(email="alias.user@gmail.com")
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        gmail_service.httpx,
        "AsyncClient",
        lambda **kwargs: real_async_client(transport=mock_transport, **kwargs),
    )

    url_resp = await client.get("/api/auth/google/url")
    state_param = parse_qs(urlparse(url_resp.json()["auth_url"]).query)["state"][0]

    cb_resp = await client.get(
        "/auth/google/callback",
        params={"code": "alias-code-1", "state": state_param},
        follow_redirects=False,
    )
    assert cb_resp.status_code == 302
    assert cb_resp.headers["location"] == "http://localhost:3000/auth/callback?status=success"

    status_resp = await client.get("/api/auth/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["connected"] is True
    assert status_resp.json()["email"] == "alias.user@gmail.com"


async def test_callback_handles_user_denial_and_missing_params(
    oauth_api_client: tuple[httpx.AsyncClient, InMemoryAsyncDatabase],
) -> None:
    """User denial redirects with status=cancelled and cleans up pending OAuthState."""
    client, _ = oauth_api_client

    url_resp = await client.get("/api/auth/google/url")
    state_param = parse_qs(urlparse(url_resp.json()["auth_url"]).query)["state"][0]
    assert len(await OAuthState.find_all().to_list()) == 1

    denied = await client.get(
        "/api/auth/google/callback",
        params={"error": "access_denied", "state": state_param},
        follow_redirects=False,
    )
    assert denied.status_code == 302
    assert "status=cancelled" in denied.headers["location"]
    assert "reason=access_denied" in denied.headers["location"]
    assert await OAuthState.find_all().to_list() == []

    missing = await client.get("/api/auth/google/callback", follow_redirects=False)
    assert missing.status_code == 302
    assert "reason=missing_params" in missing.headers["location"]


async def test_spa_exchange_endpoint_and_scope_validation(
    oauth_api_client: tuple[httpx.AsyncClient, InMemoryAsyncDatabase],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /api/auth/google/exchange handles SPA callback and enforces gmail.readonly scope."""
    client, _ = oauth_api_client

    # Reject missing gmail.readonly scope
    missing_scope_transport = _make_mock_google_transport(scope="openid email")
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        gmail_service.httpx,
        "AsyncClient",
        lambda **kwargs: real_async_client(transport=missing_scope_transport, **kwargs),
    )
    state_1 = parse_qs(urlparse((await client.get("/api/auth/google/url")).json()["auth_url"]).query)["state"][0]
    fail_resp = await client.post(
        "/api/auth/google/exchange",
        json={"code": "code-1", "state": state_1},
    )
    assert fail_resp.status_code == 400
    assert "read-only" in fail_resp.json()["detail"].lower()

    # Succeed with valid scope
    good_transport = _make_mock_google_transport(email="spa.user@gmail.com")
    monkeypatch.setattr(
        gmail_service.httpx,
        "AsyncClient",
        lambda **kwargs: real_async_client(transport=good_transport, **kwargs),
    )
    state_2 = parse_qs(urlparse((await client.get("/api/auth/google/url")).json()["auth_url"]).query)["state"][0]
    ok_resp = await client.post(
        "/api/auth/google/exchange",
        json={"code": "code-2", "state": state_2},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["connected"] is True
    assert ok_resp.json()["email"] == "spa.user@gmail.com"


async def test_reconnect_and_account_switch_sync_state_behavior(
    oauth_settings: Settings,
    initialized_fake_db: InMemoryAsyncDatabase,
) -> None:
    """Same-account reauth keeps historyId and refresh token; switching account resets history."""
    client_1 = httpx.AsyncClient(
        transport=_make_mock_google_transport(
            refresh_token="refresh-alice",
            email="alice@gmail.com",
        )
    )
    _, _ = await gmail_service.create_google_auth_url(oauth_settings)
    # Use a fresh url/state directly
    auth_url_1, _ = await gmail_service.create_google_auth_url(oauth_settings)
    state_1 = parse_qs(urlparse(auth_url_1).query)["state"][0]
    await gmail_service.complete_google_oauth(
        code="c1",
        state=state_1,
        settings=oauth_settings,
        http_client=client_1,
    )
    await client_1.aclose()

    sync_doc = await SyncState.find_one(SyncState.source == "gmail")
    assert sync_doc is not None
    sync_doc.last_history_id = "hist-100"
    sync_doc.total_emails_processed = 25
    await sync_doc.save()

    # Reconnect same account without refresh_token returned -> preserves refresh_alice & hist-100
    client_2 = httpx.AsyncClient(
        transport=_make_mock_google_transport(
            refresh_token=None,
            access_token="access-alice-2",
            email="alice@gmail.com",
        )
    )
    auth_url_2, _ = await gmail_service.create_google_auth_url(oauth_settings)
    state_2 = parse_qs(urlparse(auth_url_2).query)["state"][0]
    cred_2 = await gmail_service.complete_google_oauth(
        code="c2",
        state=state_2,
        settings=oauth_settings,
        http_client=client_2,
    )
    await client_2.aclose()

    assert decrypt_secret(cred_2.encrypted_refresh_token, oauth_settings) == "refresh-alice"
    sync_after_same = await SyncState.find_one(SyncState.source == "gmail")
    assert sync_after_same is not None
    assert sync_after_same.last_history_id == "hist-100"
    assert sync_after_same.total_emails_processed == 25

    # Switch to Bob -> resets sync history so Bob gets full backfill
    client_3 = httpx.AsyncClient(
        transport=_make_mock_google_transport(
            refresh_token="refresh-bob",
            access_token="access-bob-1",
            email="bob@gmail.com",
        )
    )
    auth_url_3, _ = await gmail_service.create_google_auth_url(oauth_settings)
    state_3 = parse_qs(urlparse(auth_url_3).query)["state"][0]
    await gmail_service.complete_google_oauth(
        code="c3",
        state=state_3,
        settings=oauth_settings,
        http_client=client_3,
    )
    await client_3.aclose()

    sync_after_bob = await SyncState.find_one(SyncState.source == "gmail")
    assert sync_after_bob is not None
    assert sync_after_bob.account_email == "bob@gmail.com"
    assert sync_after_bob.last_history_id is None
    assert sync_after_bob.total_emails_processed == 0


async def test_token_auto_refresh_and_revoked_refresh_handling(
    oauth_settings: Settings,
    initialized_fake_db: InMemoryAsyncDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Expired access tokens auto-refresh and persist; RefreshError marks needs_reauth."""
    expired_time = datetime.now(timezone.utc) - timedelta(minutes=5)
    cred = OAuthCredential(
        provider="google_gmail",
        account_email="user@gmail.com",
        encrypted_refresh_token=encrypt_secret("refresh-token-valid", oauth_settings),
        encrypted_access_token=encrypt_secret("stale-access-token", oauth_settings),
        token_expiry=expired_time,
        scopes=[gmail_service.GMAIL_READONLY_SCOPE],
    )
    await cred.insert()
    await SyncState(source="gmail", account_email="user@gmail.com").insert()

    def fake_refresh(creds: Any) -> None:
        creds.token = "fresh-access-token"
        creds.expiry = (datetime.now(timezone.utc) + timedelta(hours=1)).replace(tzinfo=None)

    monkeypatch.setattr(gmail_service, "_refresh_google_credentials", fake_refresh)
    refreshed = await gmail_service.get_valid_credentials(oauth_settings)
    assert refreshed.token == "fresh-access-token"

    updated_doc = await OAuthCredential.find_one(OAuthCredential.provider == "google_gmail")
    assert updated_doc is not None
    assert decrypt_secret(updated_doc.encrypted_access_token or "", oauth_settings) == "fresh-access-token"
    assert updated_doc.last_refreshed_at is not None

    # Verify build_gmail_service passes valid Credentials to discovery builder without extra refresh
    mock_resource = MagicMock()
    build_mock = MagicMock(return_value=mock_resource)
    monkeypatch.setattr(gmail_service, "build", build_mock)
    service = await gmail_service.build_gmail_service(oauth_settings)
    assert service is mock_resource
    build_mock.assert_called_once()
    assert build_mock.call_args.kwargs["cache_discovery"] is False

    # Force a RefreshError to simulate user revoking app access in Google Account settings
    def failing_refresh(_: Any) -> None:
        raise RefreshError("invalid_grant")

    monkeypatch.setattr(gmail_service, "_refresh_google_credentials", failing_refresh)
    with pytest.raises(gmail_service.GmailNotConnectedError):
        await gmail_service.get_valid_credentials(oauth_settings, force_refresh=True)

    revoked_doc = await OAuthCredential.find_one(OAuthCredential.provider == "google_gmail")
    assert revoked_doc is not None
    assert revoked_doc.needs_reauth is True

    status_after_revoke = await gmail_service.get_auth_status(oauth_settings)
    assert status_after_revoke.connected is False
    assert status_after_revoke.needs_reauth is True


async def test_disconnect_revokes_and_clears_db_even_if_google_revoke_fails(
    oauth_api_client: tuple[httpx.AsyncClient, InMemoryAsyncDatabase],
    oauth_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Disconnect revokes token, removes OAuthCredential, and resets SyncState safely."""
    client, _ = oauth_api_client

    await OAuthCredential(
        provider="google_gmail",
        account_email="disconnect.me@gmail.com",
        encrypted_refresh_token=encrypt_secret("refresh-to-revoke", oauth_settings),
        encrypted_access_token=encrypt_secret("access-to-revoke", oauth_settings),
        scopes=[gmail_service.GMAIL_READONLY_SCOPE],
    ).insert()
    await SyncState(
        source="gmail",
        account_email="disconnect.me@gmail.com",
        last_history_id="hist-555",
        total_emails_processed=12,
    ).insert()

    captured: list[tuple[str, str, str]] = []
    mock_transport = _make_mock_google_transport(revoke_status=200, captured_requests=captured)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        gmail_service.httpx,
        "AsyncClient",
        lambda **kwargs: real_async_client(transport=mock_transport, **kwargs),
    )

    resp = await client.post("/api/auth/disconnect")
    assert resp.status_code == 200
    data = resp.json()
    assert data["disconnected"] is True
    assert data["revoked"] is True

    revoke_calls = [req for req in captured if req[1] == gmail_service.GOOGLE_REVOKE_URI]
    assert len(revoke_calls) == 1
    assert "token=refresh-to-revoke" in revoke_calls[0][2]

    assert await OAuthCredential.find_one(OAuthCredential.provider == "google_gmail") is None
    sync_state = await SyncState.find_one(SyncState.source == "gmail")
    assert sync_state is not None
    assert sync_state.account_email is None
    assert sync_state.last_history_id is None
    assert sync_state.total_emails_processed == 0

    # Disconnecting when already disconnected or when Google revoke fails still clears local state
    await OAuthCredential(
        provider="google_gmail",
        account_email="offline.revoke@gmail.com",
        encrypted_refresh_token=encrypt_secret("refresh-400", oauth_settings),
        scopes=[gmail_service.GMAIL_READONLY_SCOPE],
    ).insert()
    fail_transport = _make_mock_google_transport(revoke_status=400)
    monkeypatch.setattr(
        gmail_service.httpx,
        "AsyncClient",
        lambda **kwargs: real_async_client(transport=fail_transport, **kwargs),
    )
    resp_2 = await client.post("/api/auth/disconnect")
    assert resp_2.status_code == 200
    assert resp_2.json()["disconnected"] is True
    assert resp_2.json()["revoked"] is False
    assert await OAuthCredential.find_one(OAuthCredential.provider == "google_gmail") is None
