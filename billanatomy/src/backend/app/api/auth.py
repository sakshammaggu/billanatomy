"""Gmail OAuth2 authentication and connection management endpoints."""

from __future__ import annotations

import logging
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse

from app.config import Settings, get_settings
from app.database import DatabaseManager, db_manager
from app.schemas.auth import (
    AuthDisconnectResponse,
    AuthStatusResponse,
    GoogleAuthUrlResponse,
    GoogleCodeExchangeRequest,
)
from app.services.gmail import (
    GmailConfigError,
    InvalidOAuthStateError,
    OAuthTokenExchangeError,
    complete_google_oauth,
    create_google_auth_url,
    discard_oauth_state_best_effort,
    disconnect_google_oauth,
    get_auth_status,
)
from app.utils.crypto import EncryptionConfigurationError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])


def get_db_manager(request: Request) -> DatabaseManager:
    """Resolve the active DatabaseManager from app state or global fallback."""
    manager = getattr(request.app.state, "db_manager", None)
    return manager if manager is not None else db_manager


async def _require_db_ready(settings: Settings, manager: DatabaseManager) -> None:
    """Verify MongoDB and Beanie ODM are ready before running auth persistence."""
    if not await manager.ping(settings):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is unavailable. Start MongoDB and try again.",
        )


def _frontend_callback_url(settings: Settings, params: dict[str, str]) -> str:
    """Construct the frontend OAuth callback URL with query parameters."""
    base = settings.frontend_uri.strip().rstrip("/")
    query = urlencode(params)
    return f"{base}/auth/callback?{query}" if query else f"{base}/auth/callback"


@router.get(
    "/google/url",
    response_model=GoogleAuthUrlResponse,
    summary="Generate Google OAuth2 authorization URL",
)
async def get_google_auth_url(
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> GoogleAuthUrlResponse:
    """Generate a Google consent screen URL with `gmail.readonly`, PKCE, and CSRF state."""
    await _require_db_ready(settings, manager)
    try:
        auth_url, expires_in = await create_google_auth_url(settings)
    except (GmailConfigError, EncryptionConfigurationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return GoogleAuthUrlResponse(auth_url=auth_url, expires_in=expires_in)


@router.get(
    "/google/callback",
    summary="Handle Google OAuth2 redirect callback",
)
async def google_oauth_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> RedirectResponse:
    """Handle Google's OAuth2 redirect, persist encrypted tokens, and redirect to frontend."""
    if error:
        if await manager.ping(settings):
            await discard_oauth_state_best_effort(state, settings)
        status_flag = "cancelled" if error == "access_denied" else "error"
        redirect_url = _frontend_callback_url(
            settings,
            {
                "status": status_flag,
                "reason": error,
                "message": error_description or (
                    "Google authorization was cancelled."
                    if error == "access_denied"
                    else f"Google OAuth returned error: {error}"
                ),
            },
        )
        return RedirectResponse(url=redirect_url, status_code=status.HTTP_302_FOUND)

    if not code or not state:
        redirect_url = _frontend_callback_url(
            settings,
            {
                "status": "error",
                "reason": "missing_params",
                "message": "Missing authorization code or state from Google callback.",
            },
        )
        return RedirectResponse(url=redirect_url, status_code=status.HTTP_302_FOUND)

    if not await manager.ping(settings):
        redirect_url = _frontend_callback_url(
            settings,
            {
                "status": "error",
                "reason": "database_unavailable",
                "message": "MongoDB is unavailable. Ensure database is running and retry.",
            },
        )
        return RedirectResponse(url=redirect_url, status_code=status.HTTP_302_FOUND)

    try:
        await complete_google_oauth(code=code, state=state, settings=settings)
    except InvalidOAuthStateError as exc:
        logger.warning("Rejected invalid OAuth state on callback: %s", exc)
        return RedirectResponse(
            url=_frontend_callback_url(
                settings,
                {
                    "status": "error",
                    "reason": "invalid_state",
                    "message": str(exc),
                },
            ),
            status_code=status.HTTP_302_FOUND,
        )
    except (GmailConfigError, OAuthTokenExchangeError, EncryptionConfigurationError) as exc:
        logger.warning("Google OAuth callback failed: %s", exc)
        return RedirectResponse(
            url=_frontend_callback_url(
                settings,
                {
                    "status": "error",
                    "reason": "oauth_exchange_failed",
                    "message": str(exc),
                },
            ),
            status_code=status.HTTP_302_FOUND,
        )
    except Exception as exc:  # pragma: no cover - defensive fallback for browser redirect UX
        logger.exception("Unexpected error during Google OAuth callback: %s", exc)
        return RedirectResponse(
            url=_frontend_callback_url(
                settings,
                {
                    "status": "error",
                    "reason": "unexpected_error",
                    "message": "Unexpected error while connecting Gmail. Please try again.",
                },
            ),
            status_code=status.HTTP_302_FOUND,
        )

    return RedirectResponse(
        url=_frontend_callback_url(settings, {"status": "success"}),
        status_code=status.HTTP_302_FOUND,
    )


@router.post(
    "/google/exchange",
    response_model=AuthStatusResponse,
    summary="Exchange Google OAuth code from frontend callback",
)
async def exchange_google_oauth_code(
    payload: GoogleCodeExchangeRequest,
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> AuthStatusResponse:
    """Exchange authorization code + CSRF state when Google redirects to frontend `/auth/callback`."""
    await _require_db_ready(settings, manager)
    try:
        await complete_google_oauth(
            code=payload.code,
            state=payload.state,
            settings=settings,
        )
    except InvalidOAuthStateError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except (GmailConfigError, OAuthTokenExchangeError, EncryptionConfigurationError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return await get_auth_status(settings)


@router.get(
    "/status",
    response_model=AuthStatusResponse,
    summary="Get Gmail connection status",
)
async def auth_status(
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> AuthStatusResponse:
    """Return whether Gmail is connected, connected email address, and last sync time."""
    await _require_db_ready(settings, manager)
    return await get_auth_status(settings)


@router.post(
    "/disconnect",
    response_model=AuthDisconnectResponse,
    summary="Disconnect and revoke Gmail OAuth access",
)
async def disconnect_google(
    settings: Settings = Depends(get_settings),
    manager: DatabaseManager = Depends(get_db_manager),
) -> AuthDisconnectResponse:
    """Revoke Google tokens, remove stored credentials, and reset Gmail sync state."""
    await _require_db_ready(settings, manager)
    return await disconnect_google_oauth(settings)
