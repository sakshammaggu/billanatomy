# Changelog

## [Unreleased]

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