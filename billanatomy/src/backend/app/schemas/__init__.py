"""Pydantic request and response schemas."""

from app.schemas.aggregation import (
    AggregationResponse,
    DetailCoverageSummary,
    FeeBreakdownItem,
    ServiceCatalogItem,
    ServiceSpendBucket,
    VerticalCatalogResponse,
    VerticalSpendBucket,
)
from app.schemas.auth import (
    AuthDisconnectResponse,
    AuthStatusResponse,
    GoogleAuthUrlResponse,
    GoogleCodeExchangeRequest,
)
from app.schemas.bill import (
    BillCreate,
    BillFilters,
    BillListResponse,
    BillResponse,
    BillSummary,
    BillUpdate,
)
from app.schemas.health import HealthResponse
from app.schemas.merchant import MerchantCreate, MerchantResponse
from app.schemas.sync import ProcessedEmailResponse, SyncStateResponse

__all__ = [
    "AggregationResponse",
    "AuthDisconnectResponse",
    "AuthStatusResponse",
    "BillCreate",
    "BillFilters",
    "BillListResponse",
    "BillResponse",
    "BillSummary",
    "BillUpdate",
    "DetailCoverageSummary",
    "FeeBreakdownItem",
    "GoogleAuthUrlResponse",
    "GoogleCodeExchangeRequest",
    "HealthResponse",
    "MerchantCreate",
    "MerchantResponse",
    "ProcessedEmailResponse",
    "ServiceCatalogItem",
    "ServiceSpendBucket",
    "SyncStateResponse",
    "VerticalCatalogResponse",
    "VerticalSpendBucket",
]
