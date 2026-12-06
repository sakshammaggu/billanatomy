# Changelog

## [Unreleased]

- **PR 8 — Frontend Foundation & Blinkit Email-Link PDF Invoice Scraper**
  - **Blinkit Email-Link Invoice PDF Scraper & Sync Pipeline**:
    - Added `extract_blinkit_invoice_links` (`app/parsers/blinkit.py`) to locate and rank invoice/PDF download links in Blinkit emails while filtering out unsubscribe, social, privacy, and noise links.
    - Added SSRF-safe `app/services/blinkit_invoice.py` (`validate_public_invoice_url`, `fetch_pdf_from_url`, `fetch_blinkit_invoice_pdf_from_email`) following bounded HTTP redirect chains (301/302/303/307/308) and HTML meta-refresh / iframe / JS viewer interstitials with literal + DNS private-IP rejection on every hop (including RFC 6052 NAT64 / IPv4-mapped IPv6 unwrapping), expired pre-signed URL diagnostics, size/timeout caps, and transient retry backoff.
    - Expanded Blinkit sender/domain/subdomain and forwarded/subject invoice matching (`app/models/catalog.py`, `app/parsers/registry.py`, `app/parsers/blinkit.py`) across `blinkit.com` (including subdomains like `mail.blinkit.com`), `grofers.com`, `blinkcommerce.com`, and Blinkit invoice subjects (`RetailForwardOrder` / `.pdf` / invoice receipts while excluding third-party UPI payment alerts), plus configurable settings in `app/config.py`.
    - Wired Blinkit linked-PDF downloading, legacy `SKIPPED` reclassification draining, `upgrade_incomplete` full re-sync support (`SyncTriggerRequest.upgrade_incomplete` & `GmailConnectionCard.tsx` **Full Re-sync** button), and Zomato multi-PDF ranking (`Order_ID` full receipts preferred over 0-item `User_Charge_Invoice` fee PDFs) into `app/services/sync_engine.py`, `app/services/bill_service.py`, `app/schemas/sync.py`, and `app/api/sync.py`, persisting `invoice_link_url` & `fetched_pdf_sha256` on `ProcessedEmail` and source-link attribution in `Bill.metadata`.
    - Enhanced `app/parsers/base.py` & `app/parsers/pdf_parser.py` to normalize naive Indian receipt timestamps as IST (`UTC+05:30`), flag date-only receipts via `order_date_has_time` so UI hides spurious midnight `5:30 AM` timestamps, strip inline `(HSN-...)`/`(SAC-...)` suffixes without dropping Blinkit grocery rows, classify interleaved `"Delivery and other charges"` rows cleanly, skip Annexure tax-breakup tables, exclude `"Item(s) Total"` summary rows, and handle multi-line Zomato packaging/Gold delivery waivers.
    - Added MongoDB binary PDF storage (`StoredPDF` in `app/models/stored_pdf.py`, `BillSourcePDF` in `app/models/bill.py`, `app/services/pdf_storage.py`) saving all PDFs per order (including all multi-PDF Zomato invoices and Blinkit linked PDFs) under standardized descriptive filenames, preferring `Order_ID` master receipts over pre-coupon `Order_Invoice` PDFs during sync/re-sync, and serving them via `GET /api/bills/{bill_id}/pdfs/{sha256}` (with Gmail attachment lazy fallback for legacy records).
    - Added comprehensive unit & integration tests (`tests/test_blinkit_invoice_fetcher.py`, updated `tests/test_email_parsers.py`, `tests/test_models.py`, `tests/test_parser_registry.py`, `tests/test_pdf_parser.py`, `tests/test_bill_api.py`, `tests/test_sync_engine.py` — `98 passed`).
  - **Frontend Foundation (`billanatomy/src/frontend`)**:
    - Upgraded `Sidebar.tsx` with collapsible clickable service subsections (`/?vertical=...&service=...#recent-bills`) under active verticals (`Food`, `Rides`, `Quick Commerce`, `Events`), Wave 1 indicators, and Wave 2 disabled `Soon` tabs, plus auto-hiding sub-items in 64px collapsed mode.
    - Added `ServiceSubsectionBar.tsx` and `ComingSoonServiceState.tsx` (`src/components/layout/`), plus quick Gmail Sync trigger and action slot in `Header.tsx` (`AppShell.tsx`).
    - Built reusable `KPICard.tsx`, `EmptyState.tsx`, and `LoadingSkeleton.tsx` (`src/components/dashboard/`), plus `BillCard.tsx` (with IST & date-only formatting), `DetailLevelBadge.tsx`, `StarRating.tsx`, and interactive `OrderDetailDrawer.tsx` (rendering clickable multi-PDF links backed by `GET /api/bills/{bill_id}/pdfs/{sha256}`) wired to `GET /api/bills`, `GET /api/bills/{bill_id}`, `PATCH /api/bills/{bill_id}`, and `POST /api/bills/upload-pdf` via `src/lib/api.ts` and `src/hooks/useBills.ts`.
    - Upgraded `/` (`src/app/page.tsx`) with `KPICard` strip, `Recent Captured Bills` preview with interactive vertical/service subsection filtering + URL query sync, full pagination (`5`/`10`/`20` per page, `Prev`/`Next`), PDF upload button, and `OrderDetailDrawer` inspection/review.

- **PR 7 — Bills CRUD & Aggregations REST API**
  - Mounted complete Bills CRUD endpoints in `app/api/bills.py`: `GET /api/bills` (multi-service/multi-vertical/multi-tag filtering, inclusive `YYYY-MM-DD` date bounds, amount range, detail/review/rating/source filters, full-text substring search, deterministic sorting, and pagination), `POST /api/bills` (manual bill creation with `source_type="manual"` / `detail_level="full"` defaults, vertical inference, merchant canonicalization, and `409 Conflict` duplicate guard), `GET /api/bills/{bill_id}`, `PATCH /api/bills/{bill_id}`, and `DELETE /api/bills/{bill_id}` (`BillDeleteResponse`).
  - Fixed `update_bill` (`app/services/bill_service.py`) to preserve nested `BillCharges`/`BillDiscounts`/`BillItem` Pydantic model instances across partial updates, refresh `canonical_merchant` when `merchant_name` changes, and reject explicit `null` for non-nullable `BillUpdate` fields (`app/schemas/bill.py`).
  - Added `app/services/bill_stats.py` and typed aggregation schemas (`app/schemas/aggregation.py`) powering `GET /api/bills/stats/overview`, `GET /api/bills/stats/fees` (by fee type, by service, discount reality check, >25% fee offenders, monthly trend), `GET /api/bills/stats/merchants`, `GET /api/bills/stats/timeline` (day/ISO-week/month with timezone offset), `GET /api/bills/stats/ratings`, and `GET /api/bills/stats/{vertical}` (Food, Rides, Quick Commerce, Events domain metrics + `service` subsection scoping + hyphenated `quick-commerce` support).
  - Added `idx_user_tags_order_date`, `idx_user_rating_desc`, `idx_created_at_desc`, and `idx_source_type_order_date` MongoDB indexes on `Bill` (`app/models/bill.py`) and `normalize_vertical_slug` / `parse_filter_datetime` helpers (`app/models/common.py`).
  - `/api/status` now dynamically transitions `Bills CRUD & Aggregations API`, `Hidden Costs & Fee Analysis`, `User Reviews & Ratings`, `Global Filtering & Search`, and active Wave 1 verticals (`Food`, `Rides`, `Quick Commerce`, `Events`) to `live`/`operational`.
  - Added comprehensive API integration and unit tests (`tests/test_bill_api.py`, updated `tests/test_bill_service.py`, `tests/test_schemas.py`, `tests/test_status.py` — `85 passed`).

- **PR 6 — PDF Invoice Parser & Upload Endpoint**
  - Implemented `app/parsers/pdf_parser.py` using `pdfplumber` (text, layout-spaced text, and bordered multi-column tables across all pages) with `PyPDF2` fallback, encrypted/corrupt/blank PDF domain exceptions (`InvalidPDFError`, `PDFEncryptedError`, `PDFNoTextError`, `PDFNoBillDataError`), non-blocking `asyncio.to_thread` execution, and filename traversal sanitization.
  - Added Wave 1 PDF service identification (`identify_service_from_pdf`) disambiguating `"District by Zomato"` / `"Zomato Entertainment"` (`district`) and `"Blinkit"` / `"Blink Commerce"` (`blinkit`) from `zomato` and `uber`, plus generic `other` fallback.
  - Added PDF table column mapping (`Sr`, `Item/Particulars`, `Qty`, `Rate`, `Taxable`, `CGST/SGST`, `Total`), multi-line item wrapping, pre-tax vs post-tax GST reconciliation, inline multi-key colon pair splitting, and shared Uber/District parser helpers (`extract_uber_financials`, `categorize_district_items`, `extract_district_labeled_items`).
  - Added shared idempotent `persist_parsed_bill`, `should_upgrade_existing_bill`, and `apply_bill_upgrade` in `app/services/bill_service.py` (with `is_reviewed` protection and SHA-256 / `order_ref` deduplication) and wired PDF attachment priority + `PENDING` PDF backlog draining into `app/services/sync_engine.py`.
  - Mounted `POST /api/bills/upload-pdf` (`app/api/bills.py`, `PDFUploadResponse` in `app/schemas/bill.py`, `pdf_max_upload_bytes` in `app/config.py`, `python-multipart` in `requirements.txt`) supporting optional `service` override and `save=false` preview mode; `/api/status` now dynamically reports `PDF Invoice Parser & Upload` as `live`.
  - Added pure-Python vector/text binary PDF fixtures and comprehensive tests (`tests/pdf_fixtures.py`, `tests/test_pdf_parser.py`, updated `tests/test_sync_engine.py` and `tests/test_status.py`).

- **PR 5 — HTML Email Parsers (Wave 1)**
  - Implemented `app/parsers/base.py` with `BaseEmailParser`, `validate_bill` / `determine_detail_level` (`full`, `parsed_needs_check`, `totals_only` with ₹1 rounding tolerance), nested layout-table extraction, strikethrough MRP removal (`<del>`, `<s>`, `line-through`), INR currency/FREE parsing, IST-to-UTC timestamp parsing, unit-vs-line item price reconciliation, inclusive GST breakup protection, and shared retail financial extraction.
  - Built Wave 1 active email parsers:
    - `app/parsers/zomato.py` (`ZomatoEmailParser` — Food): restaurant name, itemized dishes×qty, delivery/platform/packaging/tip/GST, promo code + discount, payment method, and order ID.
    - `app/parsers/uber.py` (`UberEmailParser` — Rides): vehicle product, pickup/drop timeline & labeled routes, distance (km), duration (min), driver name in `bill.metadata`, base/distance/time/trip fare, surge, booking fee, taxes, tip, and trip ID.
    - `app/parsers/blinkit.py` (`BlinkitEmailParser` — Quick Commerce): dark store name, groceries×qty, strikethrough MRP handling, handling/delivery/small-cart/surge fees, coupons, and inclusive GST handling.
    - `app/parsers/district.py` (`DistrictEmailParser` — Events): event/movie/dining title, venue, screen, seats, inferred `event_type`, ticket count & `booking_id` in `bill.metadata`, convenience fee, GST, and F&B add-ons.
  - Updated `app/parsers/registry.py` and `app/parsers/__init__.py` (`register_default_parsers`, `find_parser_for_email`) so Wave 1 parsers auto-register on startup and `/api/status` dynamically reports `4/4` active parsers live.
  - Enhanced `app/services/sync_engine.py`, `app/schemas/sync.py`, and `app/api/sync.py` with automatic `PENDING` backlog draining during sync runs, `TOTALS_ONLY` → `FULL` bill upgrades on matching `order_ref`, and `POST /api/sync/reparse` for offline re-parsing of stored emails.
  - Added comprehensive fixture and integration tests (`tests/test_email_parsers.py`, updated `test_parser_registry.py`, `test_status.py`, `test_sync_engine.py` — `70 passed`).

- **PR 4 — Email Sync Engine**
  - Added `app/parsers/registry.py` backed by `SERVICE_CATALOG`, deriving Wave 1 active senders (`zomato`, `uber`, `blinkit`, `district`) while keeping Wave 2 (`swiggy`, `rapido`, `bookmyshow`) disabled (`coming_soon`), plus `classify_email`, `build_gmail_sender_query`, and parser registration hooks for PR 5.
  - Extended `ProcessedEmail` (`app/models/processed_email.py`) and sync DTOs (`app/schemas/sync.py`) with `EmailAttachmentMeta`, `history_id`, `raw_html`, `raw_text`, `SyncTriggerRequest`, `SyncTriggerResponse`, `SyncStatusOverviewResponse`, and `ProcessedEmailDetailResponse`.
  - Extended `app/services/gmail.py` with retry/backoff-protected Gmail API helpers: `get_gmail_profile`, `fetch_emails_initial`, `fetch_emails_since` (`historyId` incremental sync + `GmailHistoryExpiredError` detection), `get_email_content`, `parse_email_headers`, `extract_html_body`, `extract_text_body`, and `extract_attachments` (with PDF attachment download and SHA-256 verification).
  - Implemented `app/services/sync_engine.py` (`run_sync`, `get_sync_status`, `list_processed_emails`, `get_processed_email_by_id`) with `gmail_message_id` idempotency, per-email checkpoint persistence in `SyncState`, privacy-safe skipping of non-receipt emails, automatic expired-`historyId` backfill fallback, per-email failure isolation, stale lock recovery, and optional background execution.
  - Mounted `/api/sync/trigger`, `/api/sync/status`, `/api/sync/emails`, and `/api/sync/emails/{email_id}` (`app/api/sync.py`) alongside shared route dependencies (`app/api/dependencies.py`) and clean shutdown task cancellation in `app/main.py`.
  - Wired frontend sync types, API helpers, `useSyncStatus` hook, live Sidebar sync indicator, and `"Sync Now"` button + sync ledger telemetry in `GmailConnectionCard`.
  - Added comprehensive backend unit and API integration tests (`test_parser_registry.py`, `test_gmail_fetch.py`, `test_sync_engine.py`, updated `test_status.py` — `59 passed`), and verified frontend `tsc --noEmit`, `eslint`, and production `next build`.

- **PR 3 — Gmail OAuth2 Flow & Connection Management**
  - Added Fernet token-at-rest encryption and HMAC-SHA256 CSRF state signing/verification helpers (`app/utils/crypto.py`), plus `BILLANATOMY_TOKEN_ENCRYPTION_KEY`, `BILLANATOMY_GOOGLE_OAUTH_SCOPES`, and `BILLANATOMY_OAUTH_STATE_TTL_SECONDS` configuration validation (`app/config.py`).
  - Added `OAuthCredential` (`oauth_credentials`) and single-use TTL-indexed `OAuthState` (`oauth_states`) Beanie document models (`app/models/oauth.py`).
  - Implemented Gmail OAuth2 service (`app/services/gmail.py`) with PKCE (`S256`), single-use CSRF state consumption, encrypted refresh/access token storage, automatic loop-safe access token refresh, `build_gmail_service()`, and best-effort token revocation on disconnect.
  - Added `/api/auth/google/url`, `/api/auth/google/callback`, `/api/auth/google/exchange`, `/api/auth/status`, and `/api/auth/disconnect` endpoints (`app/api/auth.py`, `app/schemas/auth.py`).
  - Built frontend Google-branded Connect Gmail button, confirmation Disconnect dialog, `GmailConnectionCard`, live Sidebar connection status indicator, `/auth/callback` page (Suspense-safe for Next.js 16 `cacheComponents`), and `/settings` Connected Sources page.
  - Added dynamic runtime introspection endpoint `GET /api/status` (`app/api/status.py`, `app/services/status_service.py`, `app/schemas/status.py`, `VERTICAL_CATALOG` in `app/models/catalog.py`) reporting live infrastructure, MongoDB collection counts, vertical coverage, service/parser readiness, and full roadmap feature status without static hardcoding.
  - Built dedicated `/status` Live System & Feature Status page (`src/components/status/`, `src/app/status/page.tsx`) and upgraded Overview (`/`) and Settings (`/settings`) to consume live status dynamically from `/api/status`; updated `.agents/` roadmap and design specs.
  - Added backend tests covering cryptography, config validation, Beanie OAuth indexes, OAuth PKCE/state replay protection, token refresh, disconnect cleanup, and dynamic `/api/status` introspection (`43 passed`), plus verified frontend lint, TypeScript, and production build.

- **PR 2 — Database Models & Service Catalog**
  - Updated `.agents/` architecture plans and design specs for multi-provider **Service Subsections** (`/<vertical>/<service>`, `ServiceSubsectionBar`, collapsible sidebar sub-items) and Wave 1 (`Zomato`, `Uber`, `Blinkit`, `District`) vs Wave 2 `Soon` (`Swiggy`, `Rapido`, `BookMyShow`) rollout.
  - Added domain `StrEnum` types (`Vertical`, `ServiceName`, `ServiceStatus`, `DetailLevel`, `SourceType`, `SyncStatus`, `ProcessedEmailStatus`) and canonical `SERVICE_CATALOG` in `billanatomy/src/backend/app/models/`.
  - Added Beanie ODM document models (`Bill`, `SyncState`, `ProcessedEmail`, `Merchant`) with embedded `BillItem`, `BillCharges`, `BillDiscounts`, UTC timestamp hooks, and MongoDB indexes (including safe `partialFilterExpression` uniqueness indexes and text search).
  - Registered all document models in `DOCUMENT_MODELS`, added Pydantic request/filter/response schemas (`app/schemas/`), and implemented async `bill_service` CRUD + merchant normalization (`app/services/bill_service.py`).
  - Synced frontend `ServiceMeta` rollout status and `Bill` types (`src/lib/constants.ts`, `src/types/index.ts`).
  - Added unit, schema, and Beanie CRUD pytest coverage (`28 passed`).

## [0.2.0] - 2026-12-01

- **Saksham Maggu**
  - Scaffolded FastAPI backend (`config.py`, `database.py`, `api/health.py`, modular package stubs, and pytest test suite).
  - Initialized Next.js frontend with App Router, TypeScript, Tailwind CSS v4 theme tokens, Shadcn/ui components, Axios/SWR health client, and responsive `AppShell` layout.
  - Updated `.env.example` and `README.md` for local development.

## [0.1.0]

- **2026-11-01**
  - **Saksham Maggu**
    - Added the initial FastAPI backend.