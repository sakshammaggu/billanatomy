# Changelog

## [Unreleased]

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