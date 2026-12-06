"""Beanie ODM document model registry and domain model exports."""

from beanie import Document

from app.models.bill import Bill, BillCharges, BillDiscounts, BillFields, BillItem, BillSourcePDF
from app.models.catalog import (
    SERVICE_CATALOG,
    VERTICAL_CATALOG,
    ServiceDefinition,
    VerticalDefinition,
    get_service_definition,
    get_vertical_definition,
    infer_vertical_for_service,
    is_service_active,
    list_services,
    list_verticals,
)
from app.models.enums import (
    DetailLevel,
    ProcessedEmailStatus,
    ServiceName,
    ServiceStatus,
    SourceType,
    SyncStatus,
    Vertical,
)
from app.models.merchant import Merchant, MerchantFields
from app.models.oauth import OAuthCredential, OAuthCredentialFields, OAuthState
from app.models.processed_email import (
    EmailAttachmentMeta,
    ProcessedEmail,
    ProcessedEmailFields,
)
from app.models.stored_pdf import StoredPDF
from app.models.sync_state import SyncState, SyncStateFields

DOCUMENT_MODELS: list[type[Document]] = [
    Bill,
    StoredPDF,
    SyncState,
    ProcessedEmail,
    Merchant,
    OAuthCredential,
    OAuthState,
]

__all__ = [
    "Bill",
    "BillCharges",
    "BillDiscounts",
    "BillFields",
    "BillItem",
    "BillSourcePDF",
    "DOCUMENT_MODELS",
    "DetailLevel",
    "EmailAttachmentMeta",
    "Merchant",
    "MerchantFields",
    "OAuthCredential",
    "OAuthCredentialFields",
    "OAuthState",
    "ProcessedEmail",
    "ProcessedEmailFields",
    "ProcessedEmailStatus",
    "SERVICE_CATALOG",
    "ServiceDefinition",
    "ServiceName",
    "ServiceStatus",
    "SourceType",
    "StoredPDF",
    "SyncState",
    "SyncStateFields",
    "SyncStatus",
    "VERTICAL_CATALOG",
    "Vertical",
    "VerticalDefinition",
    "get_service_definition",
    "get_vertical_definition",
    "infer_vertical_for_service",
    "is_service_active",
    "list_services",
    "list_verticals",
]
