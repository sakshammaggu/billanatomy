"""Gmail OAuth2 credential lifecycle and authenticated API client builder."""

from __future__ import annotations

import asyncio
import base64
import binascii
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.header import decode_header
from email.utils import parsedate_to_datetime
import hashlib
import json
import logging
import random
import re
import secrets
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Callable

import httpx
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import Resource, build
from googleapiclient.errors import HttpError

from app.config import Settings, get_settings
from app.models.common import ensure_utc, utc_now
from app.models.enums import SyncStatus
from app.models.oauth import OAuthCredential, OAuthState
from app.models.sync_state import SyncState
from app.schemas.auth import AuthDisconnectResponse, AuthStatusResponse
from app.utils.crypto import (
    EncryptionConfigurationError,
    StateVerificationError,
    TokenDecryptionError,
    create_signed_state,
    decrypt_secret,
    encrypt_secret,
    verify_signed_state,
)

logger = logging.getLogger(__name__)

GOOGLE_GMAIL_PROVIDER = "google_gmail"
GMAIL_SYNC_SOURCE = "gmail"
GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
GOOGLE_REVOKE_URI = "https://oauth2.googleapis.com/revoke"
GMAIL_PROFILE_URI = "https://gmail.googleapis.com/gmail/v1/users/me/profile"
_TOKEN_REFRESH_SKEW_SECONDS = 60
_HTTP_TIMEOUT_SECONDS = 15.0

_refresh_lock: asyncio.Lock | None = None
_refresh_lock_loop: asyncio.AbstractEventLoop | None = None


class GmailAuthError(Exception):
    """Base error for Gmail OAuth configuration, state, or token failures."""


class GmailConfigError(GmailAuthError):
    """Raised when Google OAuth environment configuration is incomplete."""


class InvalidOAuthStateError(GmailAuthError):
    """Raised when an OAuth CSRF state parameter is invalid, expired, or replayed."""


class OAuthTokenExchangeError(GmailAuthError):
    """Raised when exchanging an authorization code for Google tokens fails."""


class GmailNotConnectedError(GmailAuthError):
    """Raised when no valid Gmail OAuth credential is available."""


class GmailSyncError(Exception):
    """Base error for Gmail message listing, history sync, and extraction failures."""


class GmailHistoryExpiredError(GmailSyncError):
    """Raised when Gmail rejects startHistoryId because it is expired or invalid."""


class GmailMessageNotFoundError(GmailSyncError):
    """Raised when a Gmail message no longer exists (HTTP 404)."""


class GmailRateLimitError(GmailSyncError):
    """Raised when Gmail API rate limits or transient server errors exhaust retries."""


@dataclass(frozen=True, slots=True)
class GmailInitialFetchResult:
    """Message IDs and checkpoint historyId returned from initial backfill listing."""

    message_ids: list[str]
    latest_history_id: str | None
    query: str


@dataclass(frozen=True, slots=True)
class GmailHistoryFetchResult:
    """New message IDs and updated historyId returned from incremental history sync."""

    message_ids: list[str]
    latest_history_id: str | None
    history_records_count: int


@dataclass(frozen=True, slots=True)
class ParsedEmailHeaders:
    """Decoded core headers and UTC received timestamp extracted from a Gmail message."""

    sender: str
    subject: str
    received_at: datetime


@dataclass(frozen=True, slots=True)
class ExtractedAttachment:
    """Decoded metadata and optional binary payload for a Gmail attachment."""

    attachment_id: str | None
    filename: str
    mime_type: str
    size_bytes: int
    is_pdf: bool
    data: bytes | None = None
    sha256: str | None = None


def _get_refresh_lock() -> asyncio.Lock:
    """Bind the token-refresh lock lazily to the active event loop."""
    global _refresh_lock, _refresh_lock_loop
    loop = asyncio.get_running_loop()
    if _refresh_lock is None or _refresh_lock_loop is not loop:
        _refresh_lock = asyncio.Lock()
        _refresh_lock_loop = loop
    return _refresh_lock


@asynccontextmanager
async def _managed_http_client(
    http_client: httpx.AsyncClient | None,
) -> AsyncIterator[httpx.AsyncClient]:
    """Yield an injected httpx client or manage a short-lived AsyncClient."""
    if http_client is not None:
        yield http_client
        return
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT_SECONDS) as client:
        yield client


def _require_google_oauth_config(settings: Settings) -> None:
    """Ensure required Google OAuth client credentials and redirect URI exist."""
    if not settings.is_google_oauth_configured:
        raise GmailConfigError(
            "Google OAuth is not configured. Set BILLANATOMY_GOOGLE_CLIENT_ID, "
            "BILLANATOMY_GOOGLE_CLIENT_SECRET, and BILLANATOMY_GOOGLE_REDIRECT_URI."
        )


def _refresh_google_credentials(credentials: Credentials) -> None:
    """Execute synchronous Google OAuth token refresh (wrapped in thread by caller)."""
    credentials.refresh(GoogleAuthRequest())


async def create_google_auth_url(settings: Settings) -> tuple[str, int]:
    """Generate a Google OAuth2 consent URL with CSRF state and PKCE challenge."""
    _require_google_oauth_config(settings)

    nonce = secrets.token_urlsafe(24)
    ttl = settings.oauth_state_ttl_seconds
    signed_state = create_signed_state(
        nonce,
        settings,
        provider=GOOGLE_GMAIL_PROVIDER,
        ttl_seconds=ttl,
    )

    flow = Flow.from_client_config(
        settings.google_client_config,
        scopes=settings.google_oauth_scopes,
        redirect_uri=settings.google_redirect_uri,
    )
    auth_url, _ = flow.authorization_url(
        access_type="offline",
        prompt="consent",
        include_granted_scopes="true",
        state=signed_state,
    )
    code_verifier = getattr(flow, "code_verifier", None) or secrets.token_urlsafe(48)
    encrypted_verifier = encrypt_secret(code_verifier, settings)

    oauth_state = OAuthState(
        state_nonce=nonce,
        provider=GOOGLE_GMAIL_PROVIDER,
        encrypted_code_verifier=encrypted_verifier,
        expires_at=utc_now() + timedelta(seconds=ttl),
    )
    await oauth_state.insert()
    return auth_url, ttl


async def consume_oauth_state(state: str, settings: Settings) -> str:
    """Verify signed state and atomically consume the stored single-use PKCE verifier."""
    try:
        verified = verify_signed_state(
            state,
            settings,
            expected_provider=GOOGLE_GMAIL_PROVIDER,
        )
    except StateVerificationError as exc:
        raise InvalidOAuthStateError(str(exc)) from exc

    collection = OAuthState.get_pymongo_collection()
    consumed = await collection.find_one_and_delete(
        {
            "state_nonce": verified.nonce,
            "provider": GOOGLE_GMAIL_PROVIDER,
        }
    )
    if consumed is None:
        raise InvalidOAuthStateError("OAuth session was not found or has already been used.")

    expires_at = ensure_utc(consumed["expires_at"])
    if expires_at <= utc_now():
        raise InvalidOAuthStateError("OAuth session expired. Please try connecting again.")

    try:
        return decrypt_secret(consumed["encrypted_code_verifier"], settings)
    except TokenDecryptionError as exc:
        raise InvalidOAuthStateError("OAuth session could not be verified.") from exc


async def discard_oauth_state_best_effort(state: str | None, settings: Settings) -> None:
    """Best-effort cleanup when user cancels OAuth consent on Google's screen."""
    if not state:
        return
    try:
        verified = verify_signed_state(
            state,
            settings,
            expected_provider=GOOGLE_GMAIL_PROVIDER,
        )
        collection = OAuthState.get_pymongo_collection()
        await collection.find_one_and_delete(
            {
                "state_nonce": verified.nonce,
                "provider": GOOGLE_GMAIL_PROVIDER,
            }
        )
    except Exception:
        return


async def _exchange_code_for_tokens(
    *,
    code: str,
    code_verifier: str,
    settings: Settings,
    client: httpx.AsyncClient,
) -> dict[str, object]:
    """Exchange an authorization code + PKCE verifier at Google's token endpoint."""
    payload = {
        "code": code,
        "client_id": settings.google_client_id.strip(),
        "client_secret": settings.google_client_secret.get_secret_value().strip(),
        "redirect_uri": settings.google_redirect_uri,
        "grant_type": "authorization_code",
        "code_verifier": code_verifier,
    }
    try:
        response = await client.post(
            settings.google_token_uri.strip(),
            data=payload,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
    except httpx.HTTPError as exc:
        raise OAuthTokenExchangeError(
            "Unable to reach Google OAuth token server. Please try again."
        ) from exc

    try:
        data = response.json()
    except ValueError as exc:
        raise OAuthTokenExchangeError("Invalid response from Google OAuth token server.") from exc

    if response.status_code != 200 or not isinstance(data, dict) or data.get("error"):
        error_code = str(data.get("error", "")) if isinstance(data, dict) else ""
        error_desc = str(data.get("error_description", "")) if isinstance(data, dict) else ""
        detail = error_desc or error_code or f"HTTP {response.status_code}"
        raise OAuthTokenExchangeError(f"Google OAuth token exchange failed: {detail}")

    if not data.get("access_token"):
        raise OAuthTokenExchangeError("Google OAuth response did not include an access token.")

    return data


async def _fetch_gmail_profile_email(
    *,
    access_token: str,
    client: httpx.AsyncClient,
) -> str:
    """Fetch the authenticated Gmail account email address using the Gmail profile API."""
    try:
        response = await client.get(
            GMAIL_PROFILE_URI,
            headers={"Authorization": f"Bearer {access_token}"},
        )
    except httpx.HTTPError as exc:
        raise OAuthTokenExchangeError("Failed to verify Gmail account profile.") from exc

    if response.status_code != 200:
        raise OAuthTokenExchangeError(
            f"Unable to read Gmail profile (HTTP {response.status_code})."
        )

    try:
        profile = response.json()
    except ValueError as exc:
        raise OAuthTokenExchangeError("Invalid Gmail profile response.") from exc

    email = str(profile.get("emailAddress", "")).strip().lower()
    if not email or "@" not in email:
        raise OAuthTokenExchangeError("Gmail profile did not return a valid email address.")
    return email


async def _upsert_gmail_sync_state(account_email: str) -> SyncState:
    """Create or update the Gmail SyncState without discarding history for the same account."""
    existing_sync = await SyncState.find_one(SyncState.source == GMAIL_SYNC_SOURCE)
    if existing_sync is None:
        sync_state = SyncState(
            source=GMAIL_SYNC_SOURCE,
            account_email=account_email,
            status=SyncStatus.IDLE,
        )
        await sync_state.insert()
        return sync_state

    if existing_sync.account_email != account_email:
        existing_sync.account_email = account_email
        existing_sync.last_history_id = None
        existing_sync.last_synced_at = None
        existing_sync.total_emails_processed = 0
        existing_sync.current_run_total = 0
        existing_sync.current_run_processed = 0
        existing_sync.current_run_failed = 0
        existing_sync.current_run_skipped = 0
        existing_sync.status = SyncStatus.IDLE

    existing_sync.last_error = None
    if existing_sync.status != SyncStatus.SYNCING:
        existing_sync.status = SyncStatus.IDLE
    await existing_sync.save()
    return existing_sync


async def complete_google_oauth(
    *,
    code: str,
    state: str,
    settings: Settings,
    http_client: httpx.AsyncClient | None = None,
) -> OAuthCredential:
    """Validate CSRF state, exchange code for tokens, encrypt at rest, and persist."""
    _require_google_oauth_config(settings)
    cleaned_code = code.strip()
    if not cleaned_code:
        raise OAuthTokenExchangeError("Authorization code is missing.")

    code_verifier = await consume_oauth_state(state, settings)

    async with _managed_http_client(http_client) as client:
        token_data = await _exchange_code_for_tokens(
            code=cleaned_code,
            code_verifier=code_verifier,
            settings=settings,
            client=client,
        )

        raw_scope = token_data.get("scope")
        granted_scopes = (
            [item.strip() for item in str(raw_scope).split() if item.strip()]
            if raw_scope
            else list(settings.google_oauth_scopes)
        )
        missing_scopes = [s for s in settings.google_oauth_scopes if s not in granted_scopes]
        if missing_scopes:
            raise OAuthTokenExchangeError(
                "Required Gmail read-only permission was not granted. "
                "Please approve Gmail access when connecting."
            )

        access_token = str(token_data["access_token"]).strip()
        account_email = await _fetch_gmail_profile_email(
            access_token=access_token,
            client=client,
        )

    existing_cred = await OAuthCredential.find_one(
        OAuthCredential.provider == GOOGLE_GMAIL_PROVIDER
    )
    raw_refresh = token_data.get("refresh_token")
    refresh_token = str(raw_refresh).strip() if isinstance(raw_refresh, str) else ""

    if not refresh_token and existing_cred is not None and existing_cred.account_email == account_email:
        try:
            refresh_token = decrypt_secret(existing_cred.encrypted_refresh_token, settings)
        except TokenDecryptionError:
            refresh_token = ""

    if not refresh_token:
        raise OAuthTokenExchangeError(
            "Google did not return a refresh token. Revoke BillAnatomy access in your Google "
            "Account security settings and reconnect."
        )

    now = utc_now()
    expires_in_raw = token_data.get("expires_in")
    token_expiry = None
    if isinstance(expires_in_raw, (int, float)) and expires_in_raw > 0:
        token_expiry = now + timedelta(seconds=int(expires_in_raw))

    encrypted_refresh = encrypt_secret(refresh_token, settings)
    encrypted_access = encrypt_secret(access_token, settings)

    if existing_cred is None:
        cred_doc = OAuthCredential(
            provider=GOOGLE_GMAIL_PROVIDER,
            account_email=account_email,
            encrypted_refresh_token=encrypted_refresh,
            encrypted_access_token=encrypted_access,
            token_expiry=token_expiry,
            scopes=granted_scopes,
            token_uri=settings.google_token_uri.strip(),
            needs_reauth=False,
            connected_at=now,
            last_refreshed_at=now,
        )
        await cred_doc.insert()
    else:
        existing_cred.account_email = account_email
        existing_cred.encrypted_refresh_token = encrypted_refresh
        existing_cred.encrypted_access_token = encrypted_access
        existing_cred.token_expiry = token_expiry
        existing_cred.scopes = granted_scopes
        existing_cred.token_uri = settings.google_token_uri.strip()
        existing_cred.needs_reauth = False
        existing_cred.connected_at = now
        existing_cred.last_refreshed_at = now
        await existing_cred.save()
        cred_doc = existing_cred

    await _upsert_gmail_sync_state(account_email)
    logger.info("Connected Gmail OAuth account '%s'", account_email)
    return cred_doc


def _build_credentials_from_doc(
    cred_doc: OAuthCredential,
    settings: Settings,
) -> Credentials:
    """Decrypt stored OAuthCredential fields into a google.oauth2 Credentials object."""
    refresh_token = decrypt_secret(cred_doc.encrypted_refresh_token, settings)
    access_token: str | None = None
    if cred_doc.encrypted_access_token:
        access_token = decrypt_secret(cred_doc.encrypted_access_token, settings)

    naive_expiry = (
        ensure_utc(cred_doc.token_expiry).replace(tzinfo=None)
        if cred_doc.token_expiry is not None
        else None
    )
    return Credentials(
        token=access_token,
        refresh_token=refresh_token,
        token_uri=cred_doc.token_uri or settings.google_token_uri.strip(),
        client_id=settings.google_client_id.strip(),
        client_secret=settings.google_client_secret.get_secret_value().strip(),
        scopes=cred_doc.scopes or list(settings.google_oauth_scopes),
        expiry=naive_expiry,
    )


def _needs_token_refresh(creds: Credentials, *, force_refresh: bool) -> bool:
    if force_refresh or not creds.token or creds.expired:
        return True
    if creds.expiry is None:
        return True
    now_naive = utc_now().replace(tzinfo=None)
    return creds.expiry <= (now_naive + timedelta(seconds=_TOKEN_REFRESH_SKEW_SECONDS))


async def get_valid_credentials(
    settings: Settings | None = None,
    *,
    force_refresh: bool = False,
) -> Credentials:
    """Return valid Google Credentials, auto-refreshing expired access tokens in MongoDB."""
    cfg = settings or get_settings()
    _require_google_oauth_config(cfg)

    cred_doc = await OAuthCredential.find_one(OAuthCredential.provider == GOOGLE_GMAIL_PROVIDER)
    if cred_doc is None or cred_doc.needs_reauth:
        raise GmailNotConnectedError("Gmail account is not connected or requires reconnection.")

    try:
        creds = _build_credentials_from_doc(cred_doc, cfg)
    except TokenDecryptionError as exc:
        cred_doc.needs_reauth = True
        await cred_doc.save()
        raise GmailNotConnectedError(
            "Stored Gmail credentials cannot be decrypted. Please reconnect Gmail."
        ) from exc

    if not _needs_token_refresh(creds, force_refresh=force_refresh):
        return creds

    async with _get_refresh_lock():
        refreshed_doc = await OAuthCredential.find_one(
            OAuthCredential.provider == GOOGLE_GMAIL_PROVIDER
        )
        if refreshed_doc is None or refreshed_doc.needs_reauth:
            raise GmailNotConnectedError("Gmail account is not connected or requires reconnection.")

        try:
            creds = _build_credentials_from_doc(refreshed_doc, cfg)
        except TokenDecryptionError as exc:
            refreshed_doc.needs_reauth = True
            await refreshed_doc.save()
            raise GmailNotConnectedError(
                "Stored Gmail credentials cannot be decrypted. Please reconnect Gmail."
            ) from exc

        if not _needs_token_refresh(creds, force_refresh=force_refresh):
            return creds

        try:
            await asyncio.to_thread(_refresh_google_credentials, creds)
        except RefreshError as exc:
            logger.warning("Gmail OAuth token refresh rejected by Google: %s", exc)
            refreshed_doc.needs_reauth = True
            await refreshed_doc.save()
            sync_state = await SyncState.find_one(SyncState.source == GMAIL_SYNC_SOURCE)
            if sync_state is not None:
                sync_state.last_error = "Gmail authorization expired or was revoked. Reconnect required."
                await sync_state.save()
            raise GmailNotConnectedError(
                "Gmail authorization was revoked or expired. Please reconnect Gmail."
            ) from exc

        if not creds.token:
            raise GmailNotConnectedError("Google token refresh did not return an access token.")

        refreshed_doc.encrypted_access_token = encrypt_secret(creds.token, cfg)
        if creds.refresh_token:
            refreshed_doc.encrypted_refresh_token = encrypt_secret(creds.refresh_token, cfg)
        refreshed_doc.token_expiry = (
            ensure_utc(creds.expiry) if creds.expiry is not None else None
        )
        refreshed_doc.last_refreshed_at = utc_now()
        refreshed_doc.needs_reauth = False
        await refreshed_doc.save()
        return creds


async def build_gmail_service(settings: Settings | None = None) -> Resource:
    """Build an authenticated Gmail v1 API client using valid encrypted OAuth tokens."""
    cfg = settings or get_settings()
    creds = await get_valid_credentials(cfg)
    return await asyncio.to_thread(
        build,
        "gmail",
        "v1",
        credentials=creds,
        cache_discovery=False,
    )


async def get_auth_status(settings: Settings) -> AuthStatusResponse:
    """Return current Gmail connection state, connected email, and last sync timestamp."""
    configured = settings.is_google_oauth_configured
    cred_doc = await OAuthCredential.find_one(OAuthCredential.provider == GOOGLE_GMAIL_PROVIDER)
    sync_state = await SyncState.find_one(SyncState.source == GMAIL_SYNC_SOURCE)

    if cred_doc is None:
        return AuthStatusResponse(
            connected=False,
            email=None,
            last_synced=sync_state.last_synced_at if sync_state else None,
            sync_status=sync_state.status if sync_state else SyncStatus.IDLE,
            needs_reauth=False,
            scopes=[],
            connected_at=None,
            configured=configured,
        )

    needs_reauth = cred_doc.needs_reauth
    if not needs_reauth:
        try:
            decrypt_secret(cred_doc.encrypted_refresh_token, settings)
        except (TokenDecryptionError, EncryptionConfigurationError):
            needs_reauth = True

    return AuthStatusResponse(
        connected=not needs_reauth,
        email=cred_doc.account_email,
        last_synced=sync_state.last_synced_at if sync_state else None,
        sync_status=sync_state.status if sync_state else SyncStatus.IDLE,
        needs_reauth=needs_reauth,
        scopes=cred_doc.scopes,
        connected_at=cred_doc.connected_at,
        configured=configured,
    )


async def disconnect_google_oauth(
    settings: Settings,
    *,
    http_client: httpx.AsyncClient | None = None,
) -> AuthDisconnectResponse:
    """Revoke Gmail OAuth tokens with Google (best-effort), delete stored credentials, and reset sync state."""
    cred_doc = await OAuthCredential.find_one(OAuthCredential.provider == GOOGLE_GMAIL_PROVIDER)
    revoked = False

    if cred_doc is not None:
        token_to_revoke: str | None = None
        for candidate in (cred_doc.encrypted_refresh_token, cred_doc.encrypted_access_token):
            if not candidate:
                continue
            try:
                token_to_revoke = decrypt_secret(candidate, settings)
                break
            except (TokenDecryptionError, EncryptionConfigurationError):
                continue

        if token_to_revoke:
            async with _managed_http_client(http_client) as client:
                try:
                    response = await client.post(
                        GOOGLE_REVOKE_URI,
                        data={"token": token_to_revoke},
                        headers={"Content-Type": "application/x-www-form-urlencoded"},
                    )
                    revoked = response.status_code == 200
                    if not revoked:
                        logger.warning(
                            "Google token revocation returned HTTP %s; clearing local tokens anyway.",
                            response.status_code,
                        )
                except httpx.HTTPError as exc:
                    logger.warning(
                        "Failed to reach Google revocation endpoint (%s); clearing local tokens.",
                        exc,
                    )

        await cred_doc.delete()

    sync_state = await SyncState.find_one(SyncState.source == GMAIL_SYNC_SOURCE)
    if sync_state is not None:
        sync_state.account_email = None
        sync_state.last_history_id = None
        sync_state.last_synced_at = None
        sync_state.status = SyncStatus.IDLE
        sync_state.total_emails_processed = 0
        sync_state.current_run_total = 0
        sync_state.current_run_processed = 0
        sync_state.current_run_failed = 0
        sync_state.current_run_skipped = 0
        sync_state.last_error = None
        await sync_state.save()

    message = (
        "Gmail disconnected and Google access token revoked."
        if revoked
        else "Gmail disconnected and local credentials cleared."
    )
    return AuthDisconnectResponse(
        disconnected=True,
        revoked=revoked,
        message=message,
    )


_RETRYABLE_HTTP_STATUSES = {429, 500, 502, 503, 504}
_CHARSET_RE = re.compile(r'charset="?([^";\s]+)"?', re.IGNORECASE)


def _http_error_status(exc: HttpError) -> int | None:
    """Extract numeric HTTP status code from a googleapiclient HttpError."""
    status_code = getattr(exc, "status_code", None)
    if isinstance(status_code, int):
        return status_code
    resp = getattr(exc, "resp", None)
    raw_status = getattr(resp, "status", None)
    try:
        return int(raw_status) if raw_status is not None else None
    except (TypeError, ValueError):
        return None


def _http_error_reason(exc: HttpError) -> str:
    """Extract Google API error reason string from HttpError JSON body if available."""
    content = getattr(exc, "content", None)
    if isinstance(content, bytes):
        text = content.decode("utf-8", errors="ignore")
    elif isinstance(content, str):
        text = content
    else:
        return ""
    try:
        parsed = json.loads(text)
    except ValueError:
        return ""
    errors = parsed.get("error", {}).get("errors", [])
    if isinstance(errors, list) and errors:
        return str(errors[0].get("reason", ""))
    return ""


def _retry_after_seconds(exc: HttpError) -> float | None:
    """Parse numeric Retry-After header from HttpError when provided by Gmail."""
    resp = getattr(exc, "resp", None)
    if resp is None or not hasattr(resp, "get"):
        return None
    raw = resp.get("retry-after") or resp.get("Retry-After")
    if raw is None:
        return None
    try:
        return max(0.0, min(float(raw), 10.0))
    except (TypeError, ValueError):
        return None


async def _execute_gmail_request(
    request_factory: Callable[[], Any],
    *,
    settings: Settings | None = None,
    operation: str = "gmail_api",
) -> Any:
    """Execute a synchronous googleapiclient request in a worker thread with backoff retries."""
    cfg = settings or get_settings()
    max_retries = cfg.sync_max_retries

    for attempt in range(max_retries + 1):
        try:
            return await asyncio.to_thread(lambda: request_factory().execute())
        except RefreshError as exc:
            logger.warning("Gmail token refresh failed during %s: %s", operation, exc)
            raise GmailNotConnectedError(
                "Gmail authorization was revoked or expired. Please reconnect Gmail."
            ) from exc
        except HttpError as exc:
            status_code = _http_error_status(exc)
            reason = _http_error_reason(exc)
            if status_code == 401:
                raise GmailNotConnectedError(
                    "Gmail authorization is no longer valid. Please reconnect Gmail."
                ) from exc

            is_rate_limit = status_code in _RETRYABLE_HTTP_STATUSES or (
                status_code == 403
                and reason in {"rateLimitExceeded", "userRateLimitExceeded", "quotaExceeded"}
            )
            if not is_rate_limit:
                raise

            if attempt >= max_retries:
                raise GmailRateLimitError(
                    f"Gmail API {operation} hit rate limit or transient error (HTTP {status_code})."
                ) from exc

            retry_after = _retry_after_seconds(exc)
            backoff = min(0.5 * (2**attempt) + random.uniform(0.0, 0.25), 10.0)
            wait_seconds = max(backoff, retry_after or 0.0)
            logger.warning(
                "Retrying Gmail %s after HTTP %s (%s) in %.2fs (attempt %d/%d)",
                operation,
                status_code,
                reason or "transient",
                wait_seconds,
                attempt + 1,
                max_retries,
            )
            await asyncio.sleep(wait_seconds)
        except (TimeoutError, OSError) as exc:
            if attempt >= max_retries:
                raise GmailRateLimitError(
                    f"Gmail API {operation} failed due to network timeout: {exc}"
                ) from exc
            backoff = min(0.5 * (2**attempt), 8.0)
            logger.warning(
                "Retrying Gmail %s after network error in %.2fs (attempt %d/%d): %s",
                operation,
                backoff,
                attempt + 1,
                max_retries,
                exc,
            )
            await asyncio.sleep(backoff)


async def get_gmail_profile(
    *,
    service: Resource | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Fetch the authenticated user's Gmail profile including current mailbox historyId."""
    cfg = settings or get_settings()
    gmail_client = service or await build_gmail_service(cfg)
    result = await _execute_gmail_request(
        lambda: gmail_client.users().getProfile(userId="me"),
        settings=cfg,
        operation="users.getProfile",
    )
    return result if isinstance(result, dict) else {}


async def fetch_emails_initial(
    max_results: int = 100,
    query: str | None = None,
    *,
    service: Resource | None = None,
    settings: Settings | None = None,
) -> GmailInitialFetchResult:
    """List matching Gmail message IDs for initial backfill along with starting historyId."""
    cfg = settings or get_settings()
    gmail_client = service or await build_gmail_service(cfg)
    target_limit = max(1, min(max_results, 500))
    effective_query = (query or "").strip()

    # Capture current mailbox historyId before scanning messages so incremental sync
    # picks up any messages arriving mid-backfill without gaps.
    profile = await get_gmail_profile(service=gmail_client, settings=cfg)
    raw_history = profile.get("historyId")
    latest_history_id = str(raw_history).strip() if raw_history is not None else None

    message_ids: list[str] = []
    seen_ids: set[str] = set()
    page_token: str | None = None

    while len(message_ids) < target_limit:
        batch_size = min(100, target_limit - len(message_ids))
        list_kwargs: dict[str, Any] = {
            "userId": "me",
            "maxResults": batch_size,
        }
        if effective_query:
            list_kwargs["q"] = effective_query
        if page_token:
            list_kwargs["pageToken"] = page_token

        response = await _execute_gmail_request(
            lambda kw=list_kwargs: gmail_client.users().messages().list(**kw),
            settings=cfg,
            operation="users.messages.list",
        )
        if not isinstance(response, dict):
            break

        for msg_stub in response.get("messages", []) or []:
            msg_id = str(msg_stub.get("id", "")).strip()
            if msg_id and msg_id not in seen_ids:
                seen_ids.add(msg_id)
                message_ids.append(msg_id)
                if len(message_ids) >= target_limit:
                    break

        page_token = response.get("nextPageToken")
        if not page_token:
            break
        if cfg.sync_gmail_batch_delay_seconds > 0:
            await asyncio.sleep(cfg.sync_gmail_batch_delay_seconds)

    return GmailInitialFetchResult(
        message_ids=message_ids,
        latest_history_id=latest_history_id,
        query=effective_query,
    )


async def fetch_emails_since(
    history_id: str,
    *,
    max_results: int = 500,
    service: Resource | None = None,
    settings: Settings | None = None,
) -> GmailHistoryFetchResult:
    """Fetch newly added Gmail message IDs incrementally since a stored historyId."""
    cleaned_history_id = history_id.strip()
    if not cleaned_history_id:
        raise GmailHistoryExpiredError("Stored historyId is empty.")

    cfg = settings or get_settings()
    gmail_client = service or await build_gmail_service(cfg)
    target_limit = max(1, min(max_results, 500))

    message_ids: list[str] = []
    seen_ids: set[str] = set()
    page_token: str | None = None
    latest_history_id: str | None = cleaned_history_id
    history_records_count = 0

    while len(message_ids) < target_limit:
        history_kwargs: dict[str, Any] = {
            "userId": "me",
            "startHistoryId": cleaned_history_id,
            "historyTypes": ["messageAdded"],
            "maxResults": min(500, target_limit),
        }
        if page_token:
            history_kwargs["pageToken"] = page_token

        try:
            response = await _execute_gmail_request(
                lambda kw=history_kwargs: gmail_client.users().history().list(**kw),
                settings=cfg,
                operation="users.history.list",
            )
        except HttpError as exc:
            status_code = _http_error_status(exc)
            if status_code in {400, 404}:
                raise GmailHistoryExpiredError(
                    f"Gmail historyId '{cleaned_history_id}' expired or is invalid (HTTP {status_code})."
                ) from exc
            raise

        if not isinstance(response, dict):
            break

        if response.get("historyId") is not None:
            latest_history_id = str(response["historyId"]).strip() or latest_history_id

        history_entries = response.get("history", []) or []
        history_records_count += len(history_entries)
        for entry in history_entries:
            for added in entry.get("messagesAdded", []) or []:
                message_meta = added.get("message") or {}
                labels = set(message_meta.get("labelIds") or [])
                if "DRAFT" in labels:
                    continue
                msg_id = str(message_meta.get("id", "")).strip()
                if msg_id and msg_id not in seen_ids:
                    seen_ids.add(msg_id)
                    message_ids.append(msg_id)
                    if len(message_ids) >= target_limit:
                        break
            if len(message_ids) >= target_limit:
                break

        page_token = response.get("nextPageToken")
        if not page_token:
            break
        if cfg.sync_gmail_batch_delay_seconds > 0:
            await asyncio.sleep(cfg.sync_gmail_batch_delay_seconds)

    return GmailHistoryFetchResult(
        message_ids=message_ids,
        latest_history_id=latest_history_id,
        history_records_count=history_records_count,
    )


async def get_email_content(
    message_id: str,
    *,
    msg_format: str = "full",
    metadata_headers: list[str] | None = None,
    service: Resource | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Fetch a single Gmail message payload in `full` or `metadata` format."""
    cfg = settings or get_settings()
    gmail_client = service or await build_gmail_service(cfg)
    get_kwargs: dict[str, Any] = {
        "userId": "me",
        "id": message_id.strip(),
        "format": msg_format,
    }
    if metadata_headers:
        get_kwargs["metadataHeaders"] = metadata_headers

    try:
        result = await _execute_gmail_request(
            lambda: gmail_client.users().messages().get(**get_kwargs),
            settings=cfg,
            operation=f"users.messages.get({msg_format})",
        )
    except HttpError as exc:
        if _http_error_status(exc) == 404:
            raise GmailMessageNotFoundError(
                f"Gmail message '{message_id}' was not found."
            ) from exc
        raise
    return result if isinstance(result, dict) else {}


def _decode_mime_header_value(raw_value: str) -> str:
    """Decode RFC 2047 MIME-encoded header values cleanly."""
    if "=?" not in raw_value:
        return raw_value.strip()
    parts: list[str] = []
    for chunk, charset in decode_header(raw_value):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(charset or "utf-8", errors="replace"))
        else:
            parts.append(chunk)
    return "".join(parts).strip()


def _header_map(part: dict[str, Any]) -> dict[str, str]:
    """Build a lowercase-keyed header dictionary from a Gmail MIME part or payload."""
    headers: dict[str, str] = {}
    for item in part.get("headers", []) or []:
        name = str(item.get("name", "")).strip().lower()
        value = str(item.get("value", "")).strip()
        if name and name not in headers:
            headers[name] = value
    return headers


def parse_email_headers(message: dict[str, Any]) -> ParsedEmailHeaders:
    """Extract normalized From, Subject, and UTC received_at from a Gmail message."""
    payload = message.get("payload") or {}
    headers = _header_map(payload)

    sender = _decode_mime_header_value(headers.get("from", "")) or "unknown"
    subject = _decode_mime_header_value(headers.get("subject", ""))

    received_at: datetime | None = None
    raw_date = headers.get("date")
    if raw_date:
        try:
            parsed_dt = parsedate_to_datetime(raw_date)
            if parsed_dt is not None:
                received_at = ensure_utc(parsed_dt)
        except (TypeError, ValueError, IndexError):
            received_at = None

    if received_at is None:
        raw_internal = message.get("internalDate")
        if raw_internal is not None:
            try:
                millis = int(str(raw_internal))
                received_at = datetime.fromtimestamp(millis / 1000.0, tz=timezone.utc)
            except (TypeError, ValueError, OSError):
                received_at = None

    if received_at is None:
        received_at = utc_now()

    return ParsedEmailHeaders(
        sender=sender,
        subject=subject,
        received_at=received_at,
    )


def decode_base64url_bytes(encoded: str) -> bytes:
    """Decode Gmail URL-safe base64 strings, adding missing `=` padding cleanly."""
    cleaned = encoded.strip()
    if not cleaned:
        return b""
    padded = cleaned + "=" * (-len(cleaned) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii"))
    except (binascii.Error, ValueError):
        return base64.b64decode(padded.encode("ascii"), validate=False)


def _decode_part_text(part: dict[str, Any]) -> str | None:
    """Decode text payload bytes using MIME part charset with UTF-8 fallback."""
    body = part.get("body") or {}
    encoded_data = body.get("data")
    if not isinstance(encoded_data, str) or not encoded_data.strip():
        return None
    raw_bytes = decode_base64url_bytes(encoded_data)
    if not raw_bytes:
        return None

    headers = _header_map(part)
    content_type = headers.get("content-type", "")
    charset_match = _CHARSET_RE.search(content_type)
    charset = charset_match.group(1).strip() if charset_match else "utf-8"

    try:
        text = raw_bytes.decode(charset, errors="replace")
    except LookupError:
        text = raw_bytes.decode("utf-8", errors="replace")
    return text if text.strip() else None


def _extract_mime_body(payload: dict[str, Any], target_mime: str) -> str | None:
    """Recursively collect inline MIME body parts matching `target_mime`."""
    matches: list[str] = []

    def _walk(part: dict[str, Any]) -> None:
        mime_type = str(part.get("mimeType", "")).strip().lower()
        headers = _header_map(part)
        disposition = headers.get("content-disposition", "").lower()
        is_attachment = disposition.startswith("attachment") or bool(part.get("filename"))

        if mime_type == target_mime and not is_attachment:
            decoded = _decode_part_text(part)
            if decoded:
                matches.append(decoded)

        for child in part.get("parts", []) or []:
            if isinstance(child, dict):
                _walk(child)

    _walk(payload)
    if not matches:
        return None
    return matches[0] if len(matches) == 1 else "\n".join(matches)


def extract_html_body(message: dict[str, Any]) -> str | None:
    """Decode the primary HTML body (`text/html`) from a Gmail message payload."""
    payload = message.get("payload")
    if not isinstance(payload, dict):
        return None
    return _extract_mime_body(payload, "text/html")


def extract_text_body(message: dict[str, Any]) -> str | None:
    """Decode the fallback plain-text body (`text/plain`) from a Gmail message payload."""
    payload = message.get("payload")
    if not isinstance(payload, dict):
        return None
    return _extract_mime_body(payload, "text/plain")


def _is_pdf_part(filename: str, mime_type: str) -> bool:
    """Determine whether a MIME part represents a PDF invoice attachment."""
    normalized_mime = mime_type.strip().lower()
    normalized_name = filename.strip().lower()
    return normalized_mime in {"application/pdf", "application/x-pdf"} or (
        normalized_name.endswith(".pdf")
    )


async def extract_attachments(
    message: dict[str, Any],
    *,
    service: Resource | None = None,
    settings: Settings | None = None,
    download_pdfs: bool = True,
) -> list[ExtractedAttachment]:
    """Detect attachments in a Gmail message and optionally download PDF payloads."""
    payload = message.get("payload")
    if not isinstance(payload, dict):
        return []

    message_id = str(message.get("id", "")).strip()
    cfg = settings or get_settings()
    attachments: list[ExtractedAttachment] = []

    async def _walk(part: dict[str, Any]) -> None:
        mime_type = str(part.get("mimeType", "application/octet-stream")).strip().lower()
        filename = str(part.get("filename", "") or "").strip()
        headers = _header_map(part)
        disposition = headers.get("content-disposition", "").lower()
        body = part.get("body") or {}
        attachment_id = (
            str(body.get("attachmentId", "")).strip() or None
            if body.get("attachmentId")
            else None
        )
        raw_size = int(body.get("size") or 0)

        is_pdf = _is_pdf_part(filename, mime_type)
        is_explicit_attachment = disposition.startswith("attachment")
        is_non_body_part = bool(filename) and (
            is_pdf or is_explicit_attachment or not mime_type.startswith("image/")
        )

        if is_explicit_attachment or is_pdf or is_non_body_part:
            resolved_filename = filename or (
                f"attachment-{len(attachments) + 1}.pdf"
                if is_pdf
                else f"attachment-{len(attachments) + 1}"
            )
            data_bytes: bytes | None = None
            sha256_hex: str | None = None

            if is_pdf and download_pdfs:
                inline_data = body.get("data")
                if isinstance(inline_data, str) and inline_data.strip():
                    data_bytes = decode_base64url_bytes(inline_data)
                elif attachment_id and message_id and service is not None:
                    att_resp = await _execute_gmail_request(
                        lambda att_id=attachment_id: service.users()
                        .messages()
                        .attachments()
                        .get(userId="me", messageId=message_id, id=att_id),
                        settings=cfg,
                        operation="users.messages.attachments.get",
                    )
                    if isinstance(att_resp, dict) and isinstance(att_resp.get("data"), str):
                        data_bytes = decode_base64url_bytes(att_resp["data"])

                if data_bytes:
                    sha256_hex = hashlib.sha256(data_bytes).hexdigest()
                    raw_size = len(data_bytes)

            attachments.append(
                ExtractedAttachment(
                    attachment_id=attachment_id,
                    filename=resolved_filename[:255],
                    mime_type=mime_type[:128],
                    size_bytes=max(0, raw_size),
                    is_pdf=is_pdf,
                    data=data_bytes,
                    sha256=sha256_hex,
                )
            )

        for child in part.get("parts", []) or []:
            if isinstance(child, dict):
                await _walk(child)

    await _walk(payload)
    return attachments


async def fetch_gmail_attachment_bytes(
    message_id: str,
    attachment_id: str,
    *,
    service: Resource | None = None,
    settings: Settings | None = None,
) -> bytes | None:
    """Fetch raw bytes for a single Gmail attachment by message ID and attachment ID."""
    cfg = settings or get_settings()
    gmail_client = service or await build_gmail_service(cfg)
    att_resp = await _execute_gmail_request(
        lambda: gmail_client.users()
        .messages()
        .attachments()
        .get(userId="me", messageId=message_id, id=attachment_id),
        settings=cfg,
        operation="users.messages.attachments.get",
    )
    if isinstance(att_resp, dict) and isinstance(att_resp.get("data"), str):
        return decode_base64url_bytes(att_resp["data"])
    return None
