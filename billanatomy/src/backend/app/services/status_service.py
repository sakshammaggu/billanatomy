"""Dynamic runtime introspection for infrastructure, verticals, services, and features."""

from __future__ import annotations

import importlib
import importlib.util
import logging
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from beanie.exceptions import CollectionWasNotInitialized
from pymongo.errors import PyMongoError

from app.config import Settings
from app.database import DatabaseManager
from app.models import DOCUMENT_MODELS
from app.models.bill import Bill
from app.models.catalog import (
    SERVICE_CATALOG,
    VERTICAL_CATALOG,
    ServiceDefinition,
    VerticalDefinition,
)
from app.models.common import ensure_utc, round_currency, utc_now
from app.models.enums import DetailLevel, ServiceStatus, SyncStatus
from app.models.merchant import Merchant
from app.models.oauth import OAuthCredential, OAuthState
from app.models.processed_email import ProcessedEmail
from app.models.sync_state import SyncState
from app.schemas.auth import AuthStatusResponse
from app.schemas.status import (
    DatabaseCollectionStats,
    DetailLevelStatus,
    FeatureLiveStatus,
    InfrastructureComponentStatus,
    ServiceLiveStatus,
    StatusSummaryCounts,
    SystemStatusResponse,
    VerticalLiveStatus,
)
from app.services.gmail import GMAIL_SYNC_SOURCE, get_auth_status
from app.utils.crypto import (
    EncryptionConfigurationError,
    resolve_fernet_key,
    resolve_state_signing_key,
)

logger = logging.getLogger(__name__)

_PROCESS_STARTED_AT = time.monotonic()

_DETAIL_LABELS: dict[DetailLevel, str] = {
    DetailLevel.FULL: "Full",
    DetailLevel.TOTALS_ONLY: "Totals only",
    DetailLevel.PARSED_NEEDS_CHECK: "Needs check",
}


@dataclass(frozen=True, slots=True)
class _BillAggregateRow:
    bill_count: int
    total_spend: float
    last_bill_at: datetime | None


@dataclass(slots=True)
class _LiveDatabaseSnapshot:
    available: bool
    collections: DatabaseCollectionStats
    by_service: dict[str, _BillAggregateRow]
    by_vertical: dict[str, _BillAggregateRow]
    by_detail_level: dict[str, int]
    emails_by_service: dict[str, int]
    auth_status: AuthStatusResponse | None
    gmail_sync_state: SyncState | None


def _module_exists(module_name: str) -> bool:
    """Safely check whether a Python module exists without swallowing import errors."""
    try:
        return importlib.util.find_spec(module_name) is not None
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


def _detect_registered_parsers() -> tuple[set[str], bool]:
    """Discover registered service email parsers and PDF parser availability at runtime."""
    registered: set[str] = set()

    if _module_exists("app.parsers.registry"):
        try:
            registry_mod = importlib.import_module("app.parsers.registry")
            if hasattr(registry_mod, "list_registered_services"):
                for item in registry_mod.list_registered_services():
                    registered.add(str(item).strip().lower())
            elif hasattr(registry_mod, "PARSER_REGISTRY"):
                raw_registry = getattr(registry_mod, "PARSER_REGISTRY")
                if isinstance(raw_registry, dict):
                    for key in raw_registry:
                        registered.add(str(key).strip().lower())
        except Exception as exc:  # pragma: no cover - defensive runtime check
            logger.warning("Failed to inspect parser registry: %s", exc)

    for service in SERVICE_CATALOG.values():
        if service.id.value == "other":
            continue
        if _module_exists(f"app.parsers.{service.id.value}"):
            registered.add(service.id.value)

    pdf_ready = _module_exists("app.parsers.pdf_parser")
    return registered, pdf_ready


def _inspect_security_state(settings: Settings) -> tuple[str, str, dict[str, Any]]:
    """Inspect Fernet token encryption and OAuth state signing readiness without leaking secrets."""
    has_explicit_fernet = bool(settings.token_encryption_key.get_secret_value().strip())
    has_explicit_jwt = bool(settings.jwt_secret.get_secret_value().strip())

    try:
        resolve_fernet_key(settings)
        fernet_ok = True
        fernet_error: str | None = None
    except EncryptionConfigurationError as exc:
        fernet_ok = False
        fernet_error = str(exc)

    try:
        resolve_state_signing_key(settings)
        state_key_ok = True
    except EncryptionConfigurationError:
        state_key_ok = False

    if fernet_ok and state_key_ok and has_explicit_fernet and has_explicit_jwt:
        return (
            "operational",
            "Explicit Fernet token encryption and HMAC state signing configured",
            {
                "token_encryption_mode": "explicit_fernet",
                "state_signing_mode": "explicit_jwt_secret",
            },
        )
    if fernet_ok and state_key_ok:
        return (
            "partial",
            "Active in development using HKDF-derived keys; configure explicit keys for production",
            {
                "token_encryption_mode": "explicit_fernet" if has_explicit_fernet else "dev_derived",
                "state_signing_mode": "explicit_jwt_secret" if has_explicit_jwt else "dev_derived",
            },
        )
    return (
        "unconfigured",
        fernet_error or "Encryption or signing keys are missing",
        {
            "token_encryption_mode": "missing",
            "state_signing_mode": "explicit_jwt_secret" if state_key_ok else "missing",
        },
    )


async def _collect_live_db_snapshot(
    settings: Settings,
    manager: DatabaseManager,
) -> _LiveDatabaseSnapshot:
    """Query MongoDB collections and aggregations for live counts and Gmail state."""
    empty_stats = DatabaseCollectionStats()
    if not await manager.ping(settings):
        return _LiveDatabaseSnapshot(
            available=False,
            collections=empty_stats,
            by_service={},
            by_vertical={},
            by_detail_level={},
            emails_by_service={},
            auth_status=None,
            gmail_sync_state=None,
        )

    try:
        bills_col = Bill.get_pymongo_collection()
        emails_col = ProcessedEmail.get_pymongo_collection()
        merchants_col = Merchant.get_pymongo_collection()
        sync_col = SyncState.get_pymongo_collection()
        creds_col = OAuthCredential.get_pymongo_collection()
        states_col = OAuthState.get_pymongo_collection()

        bills_count = int(await bills_col.count_documents({}))
        reviewed_count = int(await bills_col.count_documents({"is_reviewed": True}))
        emails_count = int(await emails_col.count_documents({}))
        merchants_count = int(await merchants_col.count_documents({}))
        sync_count = int(await sync_col.count_documents({}))
        creds_count = int(await creds_col.count_documents({}))
        states_count = int(await states_col.count_documents({}))

        by_service: dict[str, _BillAggregateRow] = {}
        by_vertical_acc: dict[str, dict[str, Any]] = {}

        bill_cursor = await bills_col.aggregate(
            [
                {
                    "$group": {
                        "_id": {"service": "$source_service", "vertical": "$vertical"},
                        "bill_count": {"$sum": 1},
                        "total_spend": {"$sum": "$total_paid"},
                        "last_bill_at": {"$max": "$order_date"},
                    }
                }
            ]
        )
        for row in await bill_cursor.to_list(length=None):
            group_id = row.get("_id") or {}
            service_key = str(group_id.get("service") or "").strip().lower()
            vertical_key = str(group_id.get("vertical") or "").strip().lower()
            row_count = int(row.get("bill_count") or 0)
            row_spend = round_currency(float(row.get("total_spend") or 0.0))
            raw_last = row.get("last_bill_at")
            row_last = ensure_utc(raw_last) if isinstance(raw_last, datetime) else None

            if service_key:
                prev_srv = by_service.get(service_key)
                if prev_srv is None:
                    by_service[service_key] = _BillAggregateRow(
                        bill_count=row_count,
                        total_spend=row_spend,
                        last_bill_at=row_last,
                    )
                else:
                    merged_last = prev_srv.last_bill_at
                    if row_last is not None and (merged_last is None or row_last > merged_last):
                        merged_last = row_last
                    by_service[service_key] = _BillAggregateRow(
                        bill_count=prev_srv.bill_count + row_count,
                        total_spend=round_currency(prev_srv.total_spend + row_spend),
                        last_bill_at=merged_last,
                    )

            if vertical_key:
                bucket = by_vertical_acc.setdefault(
                    vertical_key,
                    {"bill_count": 0, "total_spend": 0.0, "last_bill_at": None},
                )
                bucket["bill_count"] += row_count
                bucket["total_spend"] = round_currency(bucket["total_spend"] + row_spend)
                if row_last is not None and (
                    bucket["last_bill_at"] is None or row_last > bucket["last_bill_at"]
                ):
                    bucket["last_bill_at"] = row_last

        by_vertical = {
            key: _BillAggregateRow(
                bill_count=val["bill_count"],
                total_spend=val["total_spend"],
                last_bill_at=val["last_bill_at"],
            )
            for key, val in by_vertical_acc.items()
        }

        by_detail_level: dict[str, int] = {}
        detail_cursor = await bills_col.aggregate(
            [{"$group": {"_id": "$detail_level", "count": {"$sum": 1}}}]
        )
        for row in await detail_cursor.to_list(length=None):
            level_key = str(row.get("_id") or "").strip().lower()
            if level_key:
                by_detail_level[level_key] = int(row.get("count") or 0)

        emails_by_service: dict[str, int] = {}
        email_cursor = await emails_col.aggregate(
            [{"$group": {"_id": "$service_detected", "count": {"$sum": 1}}}]
        )
        for row in await email_cursor.to_list(length=None):
            srv_key = str(row.get("_id") or "").strip().lower()
            if srv_key:
                emails_by_service[srv_key] = int(row.get("count") or 0)

        auth_status = await get_auth_status(settings)
        gmail_sync_state = await SyncState.find_one(SyncState.source == GMAIL_SYNC_SOURCE)

        return _LiveDatabaseSnapshot(
            available=True,
            collections=DatabaseCollectionStats(
                bills=bills_count,
                reviewed_bills=reviewed_count,
                processed_emails=emails_count,
                merchants=merchants_count,
                sync_states=sync_count,
                oauth_credentials=creds_count,
                oauth_states=states_count,
            ),
            by_service=by_service,
            by_vertical=by_vertical,
            by_detail_level=by_detail_level,
            emails_by_service=emails_by_service,
            auth_status=auth_status,
            gmail_sync_state=gmail_sync_state,
        )
    except (CollectionWasNotInitialized, PyMongoError, OSError, TimeoutError) as exc:
        logger.warning("Status inspection fell back to degraded DB snapshot: %s", exc)
        return _LiveDatabaseSnapshot(
            available=False,
            collections=empty_stats,
            by_service={},
            by_vertical={},
            by_detail_level={},
            emails_by_service={},
            auth_status=None,
            gmail_sync_state=None,
        )


def _build_service_status(
    definition: ServiceDefinition,
    *,
    vertical_def: VerticalDefinition,
    registered_parsers: set[str],
    sync_routes_ready: bool,
    gmail_connected: bool,
    snapshot: _LiveDatabaseSnapshot,
) -> ServiceLiveStatus:
    sid = definition.id.value
    parser_ready = sid in registered_parsers
    sync_ready = (
        definition.is_active
        and parser_ready
        and sync_routes_ready
        and gmail_connected
        and snapshot.available
    )

    agg = snapshot.by_service.get(sid)
    bill_count = (agg.bill_count if agg else 0) if snapshot.available else None
    total_spend = (agg.total_spend if agg else 0.0) if snapshot.available else None
    last_bill_at = agg.last_bill_at if (agg and snapshot.available) else None
    processed_email_count = (
        snapshot.emails_by_service.get(sid, 0) if snapshot.available else None
    )

    if not definition.is_active and not parser_ready:
        op_status: Any = "coming_soon"
        reason = f"Queued for Wave {definition.rollout_wave} rollout"
    elif not snapshot.available:
        op_status = "degraded"
        reason = "Database disconnected; live counts unavailable"
    elif sid == "other":
        op_status = "operational" if (bill_count or 0) > 0 else "awaiting_sync"
        reason = (
            f"{bill_count} bill(s) recorded"
            if (bill_count or 0) > 0
            else "Supports manual or fallback bills"
        )
    elif parser_ready and sync_routes_ready and gmail_connected:
        op_status = "operational"
        reason = "Parser ready and Gmail connected for ingestion"
    elif parser_ready:
        op_status = "awaiting_sync"
        if not sync_routes_ready:
            reason = "Parser ready; awaiting sync engine endpoints (PR 4)"
        else:
            reason = "Parser ready; connect Gmail to begin syncing"
    else:
        op_status = "awaiting_parser"
        reason = "Catalog & senders active; awaiting email/PDF parser (PR 5)"

    return ServiceLiveStatus(
        id=sid,
        label=definition.label,
        vertical=definition.vertical.value,
        vertical_label=vertical_def.label,
        color=definition.color,
        href=definition.href,
        rollout_wave=definition.rollout_wave,
        rollout_status=definition.status,
        parser_ready=parser_ready,
        sync_ready=sync_ready,
        known_senders_count=len(definition.known_senders),
        bill_count=bill_count,
        total_spend=total_spend,
        processed_email_count=processed_email_count,
        last_bill_at=last_bill_at,
        operational_status=op_status,
        status_reason=reason,
    )


def _build_vertical_status(
    vertical_def: VerticalDefinition,
    *,
    vertical_services: list[ServiceLiveStatus],
    registered_routes: set[str],
    snapshot: _LiveDatabaseSnapshot,
) -> VerticalLiveStatus:
    vid = vertical_def.id.value
    active_services = [
        s.label for s in vertical_services if s.rollout_status == ServiceStatus.ACTIVE
    ]
    upcoming_services = [
        s.label for s in vertical_services if s.rollout_status == ServiceStatus.COMING_SOON
    ]
    parsers_ready = sum(1 for s in vertical_services if s.parser_ready)
    api_ready = (
        f"/api/bills/stats/{vid}" in registered_routes
        or "/api/bills/stats/{vertical}" in registered_routes
    )

    agg = snapshot.by_vertical.get(vid)
    bill_count = (agg.bill_count if agg else 0) if snapshot.available else None
    total_spend = (agg.total_spend if agg else 0.0) if snapshot.available else None
    last_bill_at = agg.last_bill_at if (agg and snapshot.available) else None

    if not snapshot.available and active_services:
        op_status: Any = "degraded"
        reason = "Database disconnected; vertical telemetry unavailable"
    elif parsers_ready > 0 and (api_ready or (bill_count or 0) > 0):
        op_status = "operational"
        reason = f"{parsers_ready} parser(s) active; {bill_count or 0} bill(s) indexed"
    elif active_services:
        op_status = "catalog_ready"
        reason = (
            f"Catalog active ({', '.join(active_services)}); "
            f"awaiting parsers & vertical endpoints ({vertical_def.target_pr})"
        )
    else:
        op_status = "planned"
        reason = f"Schema ready; provider catalog & parsers planned ({vertical_def.target_pr})"

    return VerticalLiveStatus(
        id=vid,
        label=vertical_def.label,
        color=vertical_def.color,
        href=vertical_def.href,
        target_pr=vertical_def.target_pr,
        operational_status=op_status,
        status_reason=reason,
        active_services=active_services,
        upcoming_services=upcoming_services,
        parsers_ready=parsers_ready,
        total_catalog_services=len(vertical_services),
        api_ready=api_ready,
        bill_count=bill_count,
        total_spend=total_spend,
        last_bill_at=last_bill_at,
    )


def _build_features_matrix(
    *,
    registered_routes: set[str],
    registered_parsers: set[str],
    pdf_ready: bool,
    settings: Settings,
    snapshot: _LiveDatabaseSnapshot,
    verticals: list[VerticalLiveStatus],
    services: list[ServiceLiveStatus],
) -> list[FeatureLiveStatus]:
    """Build live, introspection-driven feature statuses across the entire roadmap."""
    auth_routes_ready = {
        "/api/auth/google/url",
        "/api/auth/google/callback",
        "/api/auth/status",
        "/api/auth/disconnect",
    }.issubset(registered_routes)
    sync_routes_ready = {"/api/sync/trigger", "/api/sync/status"}.issubset(registered_routes)
    sync_engine_mod = _module_exists("app.services.sync_engine")
    bills_crud_routes = {"/api/bills", "/api/bills/{bill_id}"}.issubset(registered_routes)
    bills_overview_route = "/api/bills/stats/overview" in registered_routes
    fees_route = "/api/bills/stats/fees" in registered_routes
    insights_routes = any(path.startswith("/api/insights") for path in registered_routes)
    pdf_upload_route = any(
        "upload" in path or "/pdf" in path for path in registered_routes
    )
    sync_progress_route = "/api/sync/progress" in registered_routes

    gmail_connected = bool(snapshot.auth_status and snapshot.auth_status.connected)
    active_wave_services = [
        s for s in services if s.rollout_status == ServiceStatus.ACTIVE and s.id != "other"
    ]
    active_parsers_count = sum(1 for s in active_wave_services if s.parser_ready)

    features: list[FeatureLiveStatus] = []

    # 1. Core API & MongoDB Health
    features.append(
        FeatureLiveStatus(
            id="core_health",
            name="Core API & MongoDB Health",
            category="core",
            status="live" if snapshot.available and "/api/health" in registered_routes else "degraded",
            target_pr="PR 1",
            summary=(
                f"FastAPI v{settings.app_version} connected to '{settings.mongodb_db_name}'"
                if snapshot.available
                else "FastAPI running in degraded mode; MongoDB disconnected"
            ),
            checks=[
                f"route /api/health: {'mounted' if '/api/health' in registered_routes else 'missing'}",
                f"mongodb: {'connected' if snapshot.available else 'disconnected'}",
            ],
            href="/",
        )
    )

    # 2. Data Models & Service Catalog
    bill_total = snapshot.collections.bills
    features.append(
        FeatureLiveStatus(
            id="data_models_catalog",
            name="MongoDB Models & Service Catalog",
            category="core",
            status="live" if snapshot.available else "degraded",
            target_pr="PR 2",
            summary=(
                f"{len(DOCUMENT_MODELS)} Beanie models registered; "
                f"{bill_total or 0} bill(s), {snapshot.collections.merchants or 0} merchant(s)"
                if snapshot.available
                else f"{len(DOCUMENT_MODELS)} Beanie models declared; awaiting MongoDB connection"
            ),
            checks=[
                f"models: {len(DOCUMENT_MODELS)} registered",
                f"catalog: {len(SERVICE_CATALOG)} services across {len(VERTICAL_CATALOG)} verticals",
            ],
            href="/status",
        )
    )

    # 3. Gmail OAuth2 Connection
    if not auth_routes_ready:
        oauth_state: Any = "planned"
        oauth_summary = "Gmail OAuth API routes are not mounted"
    elif not snapshot.available:
        oauth_state = "degraded"
        oauth_summary = "OAuth endpoints active, awaiting MongoDB connectivity"
    elif not settings.is_google_oauth_configured:
        oauth_state = "partial"
        oauth_summary = "OAuth endpoints ready; configure Google client credentials in .env"
    elif gmail_connected and snapshot.auth_status:
        oauth_state = "live"
        oauth_summary = f"Connected as {snapshot.auth_status.email} with encrypted tokens"
    else:
        oauth_state = "live"
        oauth_summary = "OAuth2 + PKCE ready; awaiting user Gmail connection"

    features.append(
        FeatureLiveStatus(
            id="gmail_oauth",
            name="Gmail OAuth2 Connection",
            category="core",
            status=oauth_state,
            target_pr="PR 3",
            summary=oauth_summary,
            checks=[
                f"routes /api/auth/*: {'mounted' if auth_routes_ready else 'missing'}",
                f"google_oauth_config: {'configured' if settings.is_google_oauth_configured else 'missing'}",
                f"gmail: {snapshot.auth_status.email if gmail_connected and snapshot.auth_status else 'not_connected'}",
            ],
            href="/settings",
        )
    )

    # 4. Live System & Feature Status
    features.append(
        FeatureLiveStatus(
            id="live_system_status",
            name="Live System & Feature Status",
            category="core",
            status="live" if "/api/status" in registered_routes else "planned",
            target_pr="PR 3",
            summary="Real-time route, parser, catalog, and MongoDB introspection active",
            checks=[
                f"route /api/status: {'mounted' if '/api/status' in registered_routes else 'missing'}",
                f"routes_inspected: {len(registered_routes)}",
            ],
            href="/status",
        )
    )

    # 5. Email Sync Engine
    if sync_routes_ready and sync_engine_mod:
        sync_feature_status: Any = "live" if gmail_connected else "partial"
        sync_summary = (
            "Sync engine live and Gmail connected"
            if gmail_connected
            else "Sync engine routes live; connect Gmail to sync emails"
        )
    elif sync_routes_ready or sync_engine_mod:
        sync_feature_status = "partial"
        sync_summary = "Partial sync engine implementation detected"
    else:
        sync_feature_status = "planned"
        sync_summary = "Awaiting sync engine & /api/sync/* endpoints (PR 4)"

    features.append(
        FeatureLiveStatus(
            id="email_sync_engine",
            name="Email Sync Engine",
            category="ingestion",
            status=sync_feature_status,
            target_pr="PR 4",
            summary=sync_summary,
            checks=[
                f"service sync_engine: {'present' if sync_engine_mod else 'pending'}",
                f"routes /api/sync/*: {'mounted' if sync_routes_ready else 'pending'}",
                f"emails_processed: {snapshot.collections.processed_emails if snapshot.available else 'unavailable'}",
            ],
        )
    )

    # 6. HTML Email Parsers
    if active_wave_services and active_parsers_count == len(active_wave_services):
        parser_feature_status: Any = "live"
    elif active_parsers_count > 0 or len(registered_parsers) > 0:
        parser_feature_status = "partial"
    else:
        parser_feature_status = "planned"

    features.append(
        FeatureLiveStatus(
            id="html_email_parsers",
            name="HTML Email Parsers (Wave 1)",
            category="ingestion",
            status=parser_feature_status,
            target_pr="PR 5",
            summary=(
                f"{active_parsers_count}/{len(active_wave_services)} Wave 1 provider parsers registered"
                if active_parsers_count > 0
                else "0 Wave 1 parsers registered yet (Zomato, Uber, Blinkit, District in PR 5)"
            ),
            checks=[
                f"parsers_registered: {sorted(registered_parsers) if registered_parsers else 'none'}",
                f"wave_1_targets: {[s.id for s in active_wave_services]}",
            ],
        )
    )

    # 7. PDF Invoice Parser & Upload
    if pdf_ready and pdf_upload_route:
        pdf_status: Any = "live"
        pdf_summary = "PDF parser and upload endpoint active"
    elif pdf_ready or pdf_upload_route:
        pdf_status = "partial"
        pdf_summary = "Partial PDF extraction support available"
    else:
        pdf_status = "planned"
        pdf_summary = "PDF invoice parser and manual upload endpoint scheduled for PR 6"

    features.append(
        FeatureLiveStatus(
            id="pdf_parser",
            name="PDF Invoice Parser & Upload",
            category="ingestion",
            status=pdf_status,
            target_pr="PR 6",
            summary=pdf_summary,
            checks=[
                f"module app.parsers.pdf_parser: {'present' if pdf_ready else 'pending'}",
                f"service blinkit_invoice: {'present' if _module_exists('app.services.blinkit_invoice') else 'pending'}",
                f"upload_route: {'mounted' if pdf_upload_route else 'pending'}",
            ],
        )
    )

    # 8. Bills CRUD & Aggregations API
    bill_service_ready = _module_exists("app.services.bill_service")
    if bills_crud_routes and bills_overview_route:
        bills_api_status: Any = "live"
        bills_api_summary = "Bills CRUD and aggregation REST APIs mounted"
    elif bill_service_ready:
        bills_api_status = "partial"
        bills_api_summary = "Async Beanie CRUD & filter service ready; REST endpoints scheduled for PR 7"
    else:
        bills_api_status = "planned"
        bills_api_summary = "Bills CRUD API planned for PR 7"

    features.append(
        FeatureLiveStatus(
            id="bills_crud_api",
            name="Bills CRUD & Aggregations API",
            category="core",
            status=bills_api_status,
            target_pr="PR 7",
            summary=bills_api_summary,
            checks=[
                f"service bill_service: {'present' if bill_service_ready else 'missing'}",
                f"routes /api/bills: {'mounted' if bills_crud_routes else 'pending'}",
                f"overview_stats_route: {'mounted' if bills_overview_route else 'pending'}",
            ],
        )
    )

    # 9. Dashboard Overview
    features.append(
        FeatureLiveStatus(
            id="dashboard_overview",
            name="Overview Dashboard",
            category="experience",
            status="live" if bills_overview_route else "partial",
            target_pr="PR 9",
            summary=(
                "Full spending analytics & recent orders live on /"
                if bills_overview_route
                else "Live health, Gmail OAuth, and dynamic service/feature status active on /; spend charts in PR 9"
            ),
            checks=[
                f"live_status_api: {'mounted' if '/api/status' in registered_routes else 'missing'}",
                f"spend_stats_api: {'mounted' if bills_overview_route else 'pending (PR 9)'}",
            ],
            href="/",
        )
    )

    # 10. Dynamic Vertical Feature entries
    vertical_target_ids = {"food", "rides", "quick_commerce", "events", "travel", "subscriptions", "shopping"}
    for vertical in verticals:
        if vertical.id not in vertical_target_ids:
            continue
        if vertical.operational_status == "operational":
            v_feat_status: Any = "live"
        elif vertical.operational_status == "catalog_ready":
            v_feat_status = "partial"
        elif vertical.operational_status == "degraded":
            v_feat_status = "degraded"
        else:
            v_feat_status = "planned"

        features.append(
            FeatureLiveStatus(
                id=f"vertical_{vertical.id}",
                name=f"{vertical.label} Vertical",
                category="verticals",
                status=v_feat_status,
                target_pr=vertical.target_pr,
                summary=vertical.status_reason,
                checks=[
                    f"active_services: {vertical.active_services or 'none'}",
                    f"parsers_ready: {vertical.parsers_ready}/{vertical.total_catalog_services}",
                    f"bills: {vertical.bill_count if vertical.bill_count is not None else 'unavailable'}",
                ],
                href=vertical.href if vertical.api_ready else None,
            )
        )

    # 11. Hidden Costs, Insights, Reviews, Filtering, Manual Sync, Settings
    features.extend(
        [
            FeatureLiveStatus(
                id="hidden_costs",
                name="Hidden Costs & Fee Analysis",
                category="analytics",
                status="live" if fees_route else "partial",
                target_pr="PR 14",
                summary=(
                    "Fee breakdown & net coupon impact API active"
                    if fees_route
                    else "BillCharges hidden-fee model fields ready; /api/bills/stats/fees & UI in PR 14"
                ),
                checks=[
                    "model BillCharges.hidden_fees_total: ready",
                    f"route /api/bills/stats/fees: {'mounted' if fees_route else 'pending'}",
                ],
                href="/hidden-costs" if fees_route else None,
            ),
            FeatureLiveStatus(
                id="insights_engine",
                name="Spending Insights Engine",
                category="analytics",
                status="live" if insights_routes else "planned",
                target_pr="PR 15",
                summary=(
                    "Automated spending pattern & anomaly insights active"
                    if insights_routes
                    else "Insights engine service & /api/insights scheduled for PR 15"
                ),
                checks=[
                    f"service insights: {'present' if _module_exists('app.services.insights') else 'pending'}",
                    f"routes /api/insights*: {'mounted' if insights_routes else 'pending'}",
                ],
            ),
            FeatureLiveStatus(
                id="user_reviews_ratings",
                name="User Reviews & Ratings",
                category="experience",
                status="live" if "/api/bills/{bill_id}" in registered_routes else "partial",
                target_pr="PR 16",
                summary=(
                    f"Review API live; {snapshot.collections.reviewed_bills or 0} bill(s) reviewed"
                    if "/api/bills/{bill_id}" in registered_routes
                    else "Bill review fields (rating, notes, tags) in schema; PATCH API & UI in PR 16"
                ),
                checks=[
                    "schema BillUpdate review fields: ready",
                    f"reviewed_bills: {snapshot.collections.reviewed_bills if snapshot.available else 'unavailable'}",
                ],
            ),
            FeatureLiveStatus(
                id="filtering_search",
                name="Global Filtering & Search",
                category="experience",
                status="live" if bills_crud_routes else "partial",
                target_pr="PR 17",
                summary=(
                    "Multi-criteria bill filtering and text search active"
                    if bills_crud_routes
                    else "MongoDB text index & BillFilters query builder ready; filter bar UI in PR 17"
                ),
                checks=[
                    "service build_bill_query: ready",
                    f"route /api/bills: {'mounted' if bills_crud_routes else 'pending'}",
                ],
            ),
            FeatureLiveStatus(
                id="manual_sync",
                name="Manual Sync & Progress Tracking",
                category="ingestion",
                status="live" if (sync_routes_ready and sync_progress_route) else ("partial" if sync_routes_ready else "planned"),
                target_pr="PR 18",
                summary=(
                    "Manual sync trigger and progress tracking live"
                    if (sync_routes_ready and sync_progress_route)
                    else (
                        "Sync trigger & status API ready; global progress modal & /api/sync/progress in PR 18"
                        if sync_routes_ready
                        else "SyncState run telemetry model ready; trigger & progress UI in PR 18"
                    )
                ),
                checks=[
                    "model SyncState telemetry: ready",
                    f"route /api/sync/progress: {'mounted' if sync_progress_route else 'pending'}",
                ],
            ),
            FeatureLiveStatus(
                id="settings_sources",
                name="Settings & Connected Sources",
                category="experience",
                status="live" if auth_routes_ready and snapshot.available else "partial",
                target_pr="PR 19",
                summary=(
                    "Gmail source connect/disconnect & live service registry active on /settings; PDF upload & export in PR 19"
                ),
                checks=[
                    "page /settings: active",
                    f"gmail_oauth_api: {'mounted' if auth_routes_ready else 'missing'}",
                ],
                href="/settings",
            ),
        ]
    )

    return features


async def get_system_status(
    settings: Settings,
    manager: DatabaseManager,
    *,
    registered_routes: set[str] | None = None,
) -> SystemStatusResponse:
    """Assemble live runtime status across infrastructure, verticals, services, and features."""
    routes = registered_routes or set()
    snapshot = await _collect_live_db_snapshot(settings, manager)
    registered_parsers, pdf_ready = _detect_registered_parsers()
    sync_routes_ready = {"/api/sync/trigger", "/api/sync/status"}.issubset(routes)
    gmail_connected = bool(snapshot.auth_status and snapshot.auth_status.connected)

    # Infrastructure status
    sec_status, sec_summary, sec_details = _inspect_security_state(settings)

    if not snapshot.available:
        gmail_infra_status: Any = "unavailable"
        gmail_infra_summary = "Cannot verify Gmail status while MongoDB is disconnected"
        gmail_details: dict[str, Any] = {"configured": settings.is_google_oauth_configured}
    elif not settings.is_google_oauth_configured:
        gmail_infra_status = "unconfigured"
        gmail_infra_summary = "Set BILLANATOMY_GOOGLE_CLIENT_ID and CLIENT_SECRET in .env"
        gmail_details = {"configured": False, "connected": False}
    elif snapshot.auth_status and snapshot.auth_status.needs_reauth:
        gmail_infra_status = "degraded"
        gmail_infra_summary = f"Reconnection required for {snapshot.auth_status.email or 'Gmail'}"
        gmail_details = {
            "configured": True,
            "connected": False,
            "needs_reauth": True,
            "email": snapshot.auth_status.email,
        }
    elif snapshot.auth_status and snapshot.auth_status.connected:
        gmail_infra_status = "operational"
        gmail_infra_summary = f"Connected to {snapshot.auth_status.email}"
        gmail_details = {
            "configured": True,
            "connected": True,
            "email": snapshot.auth_status.email,
            "scopes": snapshot.auth_status.scopes,
            "last_synced": (
                snapshot.auth_status.last_synced.isoformat()
                if snapshot.auth_status.last_synced
                else None
            ),
        }
    else:
        gmail_infra_status = "partial"
        gmail_infra_summary = "OAuth2 ready; Gmail account not connected yet"
        gmail_details = {"configured": True, "connected": False}

    infrastructure = [
        InfrastructureComponentStatus(
            id="api",
            name="FastAPI Backend",
            status="operational",
            summary=f"Serving {settings.app_name} v{settings.app_version} ({settings.environment})",
            details={
                "version": settings.app_version,
                "environment": settings.environment,
                "routes_count": len(routes),
            },
        ),
        InfrastructureComponentStatus(
            id="mongodb",
            name="MongoDB & Beanie ODM",
            status="operational" if snapshot.available else "unavailable",
            summary=(
                f"Connected to '{settings.mongodb_db_name}' ({len(DOCUMENT_MODELS)} models)"
                if snapshot.available
                else f"Disconnected from '{settings.mongodb_db_name}'"
            ),
            details={
                "database": settings.mongodb_db_name,
                "connected": snapshot.available,
                "models_count": len(DOCUMENT_MODELS),
            },
        ),
        InfrastructureComponentStatus(
            id="gmail_oauth",
            name="Gmail OAuth2",
            status=gmail_infra_status,
            summary=gmail_infra_summary,
            details=gmail_details,
        ),
        InfrastructureComponentStatus(
            id="security",
            name="Token Encryption & State Signing",
            status=sec_status,  # type: ignore[arg-type]
            summary=sec_summary,
            details=sec_details,
        ),
    ]

    # Services status ordered by rollout wave, then label
    ordered_catalog = sorted(
        SERVICE_CATALOG.values(),
        key=lambda item: (item.id == item.id.OTHER, item.rollout_wave, item.label),
    )
    services = [
        _build_service_status(
            definition,
            vertical_def=VERTICAL_CATALOG[definition.vertical],
            registered_parsers=registered_parsers,
            sync_routes_ready=sync_routes_ready,
            gmail_connected=gmail_connected,
            snapshot=snapshot,
        )
        for definition in ordered_catalog
    ]

    # Verticals status
    verticals = [
        _build_vertical_status(
            v_def,
            vertical_services=[s for s in services if s.vertical == v_def.id.value],
            registered_routes=routes,
            snapshot=snapshot,
        )
        for v_def in VERTICAL_CATALOG.values()
    ]

    # Detail levels live counts
    detail_levels = [
        DetailLevelStatus(
            id=level,
            label=_DETAIL_LABELS[level],
            bill_count=(
                snapshot.by_detail_level.get(level.value, 0)
                if snapshot.available
                else None
            ),
        )
        for level in (
            DetailLevel.FULL,
            DetailLevel.TOTALS_ONLY,
            DetailLevel.PARSED_NEEDS_CHECK,
        )
    ]

    features = _build_features_matrix(
        registered_routes=routes,
        registered_parsers=registered_parsers,
        pdf_ready=pdf_ready,
        settings=settings,
        snapshot=snapshot,
        verticals=verticals,
        services=services,
    )

    summary = StatusSummaryCounts(
        verticals_total=len(verticals),
        verticals_with_active_catalog=sum(1 for v in verticals if len(v.active_services) > 0),
        verticals_with_data=sum(1 for v in verticals if (v.bill_count or 0) > 0),
        services_total=len(services),
        services_active_wave=sum(
            1 for s in services if s.rollout_status == ServiceStatus.ACTIVE
        ),
        services_coming_soon=sum(
            1 for s in services if s.rollout_status == ServiceStatus.COMING_SOON
        ),
        services_parsers_ready=sum(1 for s in services if s.parser_ready),
        features_total=len(features),
        features_live=sum(1 for f in features if f.status == "live"),
        features_partial=sum(1 for f in features if f.status == "partial"),
        features_planned=sum(1 for f in features if f.status == "planned"),
    )

    return SystemStatusResponse(
        overall_status="healthy" if snapshot.available else "degraded",
        checked_at=utc_now(),
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        uptime_seconds=round(max(0.0, time.monotonic() - _PROCESS_STARTED_AT), 2),
        summary=summary,
        infrastructure=infrastructure,
        database_collections=snapshot.collections,
        detail_levels=detail_levels,
        verticals=verticals,
        services=services,
        features=features,
    )
