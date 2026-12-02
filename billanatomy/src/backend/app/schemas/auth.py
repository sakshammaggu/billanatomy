"""Pydantic schemas for Gmail OAuth2 authentication and connection status."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import SyncStatus


class GoogleAuthUrlResponse(BaseModel):
    """OAuth2 consent URL payload returned to start Gmail authorization."""

    model_config = ConfigDict(extra="forbid")

    auth_url: str
    expires_in: int = Field(default=600, ge=1)


class GoogleCodeExchangeRequest(BaseModel):
    """Authorization code + CSRF state payload for SPA callback exchange."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(..., min_length=1, max_length=4096)
    state: str = Field(..., min_length=1, max_length=2048)


class AuthStatusResponse(BaseModel):
    """Current Gmail connection and sync summary."""

    model_config = ConfigDict(extra="forbid")

    connected: bool
    email: str | None = None
    last_synced: datetime | None = None
    sync_status: SyncStatus = SyncStatus.IDLE
    needs_reauth: bool = False
    scopes: list[str] = Field(default_factory=list)
    connected_at: datetime | None = None
    configured: bool = True


class AuthDisconnectResponse(BaseModel):
    """Outcome of disconnecting and revoking Gmail OAuth credentials."""

    model_config = ConfigDict(extra="forbid")

    disconnected: bool
    revoked: bool
    message: str
