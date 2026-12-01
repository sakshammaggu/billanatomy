"""Health check response schema."""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Structured response payload for `GET /api/health`."""

    status: Literal["healthy", "degraded"]
    db: Literal["connected", "disconnected"]
    version: str
