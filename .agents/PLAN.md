# BillAnatomy — Master Development Plan

> **One dashboard to dissect every rupee you spend across all apps.**
> Read emails, parse invoices, store structured data, surface hidden costs and insights.

---

## Product Summary

BillAnatomy captures receipts and invoices from email (Gmail API), parses PDFs and email HTML, stores structured bill data in MongoDB, and renders a modern Next.js dashboard with deep breakdowns of spending across food delivery, quick commerce, rides, events, travel, subscriptions, and more.

**Tech Stack:** Next.js (frontend) · FastAPI (backend) · MongoDB (database) · Gmail API (email sync)

---

## Repository Structure (Target)

```
billanatomy/
├── .agents/                          # This planning directory
│   ├── PLAN.md                       # ← You are here (master plan)
│   ├── SKILLS.md                     # Agent skills and rules
│   ├── plans/
│   │   ├── 01-project-scaffold.md
│   │   ├── 02-database-models.md
│   │   ├── 03-gmail-oauth.md
│   │   ├── 04-email-sync-engine.md
│   │   ├── 05-email-parsers.md
│   │   ├── 06-pdf-parser.md
│   │   ├── 07-bill-api.md
│   │   ├── 08-frontend-foundation.md
│   │   ├── 09-dashboard-overview.md
│   │   ├── 10-food-vertical.md
│   │   ├── 11-rides-vertical.md
│   │   ├── 12-quick-commerce-vertical.md
│   │   ├── 13-events-entertainment.md
│   │   ├── 14-hidden-costs.md
│   │   ├── 15-insights-engine.md
│   │   ├── 16-user-reviews-ratings.md
│   │   ├── 17-filtering-search.md
│   │   ├── 18-manual-sync-button.md
│   │   ├── 19-settings-sources.md
│   │   ├── 20-polish-and-launch.md
│   │   ├── 21-swiggy-parser-and-subsection.md
│   │   ├── 22-rapido-parser-and-subsection.md
│   │   └── 23-bookmyshow-parser-and-subsection.md
│   └── design/
│       ├── color-system.md
│       ├── component-library.md
│       └── page-layouts.md
│
├── billanatomy/
│   └── src/
│       ├── backend/                  # FastAPI application
│       │   ├── app/
│       │   │   ├── main.py
│       │   │   ├── config.py
│       │   │   ├── database.py
│       │   │   ├── models/           # MongoDB document models (Beanie ODM)
│       │   │   │   ├── enums.py      # Vertical, ServiceName, DetailLevel, SyncStatus, etc.
│       │   │   │   ├── catalog.py    # Canonical vertical & service rollout registry
│       │   │   │   ├── common.py     # UTC timestamp & currency normalization helpers
│       │   │   │   ├── bill.py       # Bill + BillItem, BillCharges, BillDiscounts
│       │   │   │   ├── sync_state.py
│       │   │   │   ├── processed_email.py
│       │   │   │   └── merchant.py
│       │   │   ├── schemas/          # Pydantic request/response schemas
│       │   │   ├── api/              # Route modules
│       │   │   │   ├── auth.py       # Gmail OAuth flow
│       │   │   │   ├── sync.py       # Manual + auto sync endpoints
│       │   │   │   ├── bills.py      # CRUD + aggregations
│       │   │   │   ├── insights.py   # Computed insights
│       │   │   │   ├── status.py     # Dynamic live status (infra, verticals, services, features)
│       │   │   │   └── health.py
│       │   │   ├── services/         # Business logic
│       │   │   │   ├── bill_service.py
│       │   │   │   ├── blinkit_invoice.py # Blinkit email-link -> PDF redirect fetcher
│       │   │   │   ├── gmail.py      # Gmail API client
│       │   │   │   ├── status_service.py # Runtime route/parser/DB status aggregator
│       │   │   │   ├── sync_engine.py
│       │   │   │   └── insights.py
│       │   │   ├── parsers/          # Per-service email/PDF parsers
│       │   │   │   ├── base.py
│       │   │   │   ├── registry.py
│       │   │   │   ├── zomato.py     # Wave 1 (active)
│       │   │   │   ├── swiggy.py     # Wave 2 (PR 21)
│       │   │   │   ├── blinkit.py    # Wave 1 (active)
│       │   │   │   ├── uber.py       # Wave 1 (active)
│       │   │   │   ├── rapido.py     # Wave 2 (PR 22)
│       │   │   │   ├── district.py   # Wave 1 (active)
│       │   │   │   ├── bookmyshow.py # Wave 2 (PR 23)
│       │   │   │   ├── flight.py
│       │   │   │   └── pdf_parser.py
│       │   │   └── utils/
│       │   ├── requirements.txt
│       │   └── .venv/
│       │
│       └── frontend/                 # Next.js application
│           ├── package.json
│           ├── next.config.ts
│           ├── src/
│           │   ├── app/
│           │   │   ├── layout.tsx
│           │   │   ├── page.tsx           # Overview dashboard
│           │   │   ├── food/
│           │   │   │   ├── page.tsx       # All Food overview
│           │   │   │   └── [service]/     # Subsections: /food/zomato (active), /food/swiggy (Soon)
│           │   │   ├── rides/
│           │   │   │   ├── page.tsx       # All Rides overview
│           │   │   │   └── [service]/     # Subsections: /rides/uber (active), /rides/rapido (Soon)
│           │   │   ├── quick-commerce/
│           │   │   │   ├── page.tsx       # All Quick Commerce
│           │   │   │   └── [service]/     # Subsection: /quick-commerce/blinkit (active)
│           │   │   ├── events/
│           │   │   │   ├── page.tsx       # All Events overview
│           │   │   │   └── [service]/     # Subsections: /events/district (active), /events/bookmyshow (Soon)
│           │   │   ├── travel/
│           │   │   ├── hidden-costs/
│           │   │   ├── insights/
│           │   │   ├── settings/
│           │   │   ├── status/            # Dedicated live system, services & features status
│           │   │   └── api/               # Next.js API routes (proxy)
│           │   ├── components/
│           │   │   ├── ui/                # Shadcn/ui base components
│           │   │   ├── layout/            # Sidebar (w/ collapsible subsections), Header, ServiceSubsectionBar
│           │   │   ├── dashboard/         # KPI cards, charts
│           │   │   ├── bills/             # Order detail drawer, bill card
│           │   │   └── filters/           # Date range, service, category
│           │   ├── lib/
│           │   │   ├── api.ts             # Backend API client
│           │   │   ├── utils.ts
│           │   │   └── constants.ts       # Verticals + Service Rollout Registry
│           │   ├── hooks/
│           │   └── types/
│           └── public/
│
├── resource/                         # Design mockups and blueprints
├── .env.example
├── .gitignore
├── CHANGELOG.md
├── LICENSE
└── README.md
```

---

## Service Rollout Strategy & Subsections

Each spending vertical supports multiple providers via **Service Subsections** (`/<vertical>/<service>`, plus an in-page `ServiceSubsectionBar` and collapsible sidebar sub-items). Services launch in focused waves so each parser and subsection is tested end-to-end before adding the next:

| Vertical | Wave 1 (`active` first) | Wave 2 (`coming_soon` — disabled with `Soon` tag) |
|----------|-------------------------|--------------------------------------------------|
| **Food** (`/food`) | **Zomato** (`/food/zomato`) | **Swiggy** (`/food/swiggy` — PR 21) |
| **Rides** (`/rides`) | **Uber** (`/rides/uber`) | **Rapido** (`/rides/rapido` — PR 22) |
| **Quick Commerce** (`/quick-commerce`) | **Blinkit** (`/quick-commerce/blinkit`) | *Extensible (Zepto / Instamart later)* |
| **Events** (`/events`) | **District** (`/events/district`) | **BookMyShow** (`/events/bookmyshow` — PR 23) |

---

## PR Roadmap — Core & Wave 2 Pull Requests

Each PR maps to one plan file. PRs are ordered by dependency — each builds on the last.

| PR | Branch Name | Plan File | Description | Depends On |
|----|-------------|-----------|-------------|------------|
| **PR 1** | `feat/project-scaffold` | [01-project-scaffold.md](plans/01-project-scaffold.md) | Next.js + FastAPI project scaffolding, Tailwind, Shadcn/ui, MongoDB connection, folder structure ✅ | — |
| **PR 2** | `feat/database-models` | [02-database-models.md](plans/02-database-models.md) | MongoDB document models (Bill, SyncState, ProcessedEmail, Merchant), domain enums, service catalog, Pydantic schemas, CRUD service ✅ | PR 1 |
| **PR 3** | `feat/gmail-oauth` | [03-gmail-oauth.md](plans/03-gmail-oauth.md) | Gmail OAuth2 flow + live `/api/status` & `/status` dynamic runtime status (infra, verticals, services, features) ✅ | PR 2 |
| **PR 4** | `feat/email-sync-engine` | [04-email-sync-engine.md](plans/04-email-sync-engine.md) | Gmail sync engine: fetch emails for active Wave 1 senders, store raw, track historyId ✅ | PR 3 |
| **PR 5** | `feat/email-parsers` | [05-email-parsers.md](plans/05-email-parsers.md) | HTML email parser framework + Wave 1 parsers: Zomato, Uber, Blinkit, District ✅ | PR 4 |
| **PR 6** | `feat/pdf-parser` | [06-pdf-parser.md](plans/06-pdf-parser.md) | PDF attachment extraction + parsing for Wave 1 invoice PDFs & upload endpoint ✅ | PR 5 |
| **PR 7** | `feat/bill-api` | [07-bill-api.md](plans/07-bill-api.md) | Bills CRUD API: list, filter (incl. service subsections), aggregate, detail, manual edit endpoints ✅ | PR 6 |
| **PR 8** | `feat/frontend-foundation` | [08-frontend-foundation.md](plans/08-frontend-foundation.md) | App shell upgrades (collapsible vertical subsections in Sidebar, ServiceSubsectionBar, KPI/Bill cards, OrderDetailDrawer) + Blinkit email-link PDF invoice scraper & sync integration ✅ | PR 7 |
| **PR 9** | `feat/dashboard-overview` | [09-dashboard-overview.md](plans/09-dashboard-overview.md) | Overview dashboard: KPI cards, spend-by-vertical chart, timeline chart, top 3 insights, detail coverage, month picker, recent orders ✅ | PR 8 |
| **PR 10** | `feat/food-vertical` | [10-food-vertical.md](plans/10-food-vertical.md) | Food page + subsections: `/food` & `/food/zomato` active, Swiggy disabled with `Soon` tag ✅ | PR 9 |
| **PR 11** | `feat/rides-vertical` | [11-rides-vertical.md](plans/11-rides-vertical.md) | Rides page + subsections: `/rides` & `/rides/uber` active, Rapido disabled with `Soon` tag ✅ | PR 9 |
| **PR 12** | `feat/quick-commerce-vertical` | [12-quick-commerce-vertical.md](plans/12-quick-commerce-vertical.md) | Quick Commerce page + subsection: `/quick-commerce` & `/quick-commerce/blinkit` active ✅ | PR 9 |
| **PR 13** | `feat/events-entertainment` | [13-events-entertainment.md](plans/13-events-entertainment.md) | Events page + subsections: `/events` & `/events/district` active, BookMyShow disabled with `Soon` tag ✅ | PR 9 |
| **PR 14** | `feat/hidden-costs` | [14-hidden-costs.md](plans/14-hidden-costs.md) | Hidden Costs page: cross-app fee analysis, discount reality check ✅ | PR 10–13 |
| **PR 15** | `feat/insights-engine` | [15-insights-engine.md](plans/15-insights-engine.md) | Insights engine + page: pattern detection, alerts, suggestions | PR 14 |
| **PR 16** | `feat/user-reviews-ratings` | [16-user-reviews-ratings.md](plans/16-user-reviews-ratings.md) | User review system: manual ratings, notes, quality tags on orders | PR 10 |
| **PR 17** | `feat/filtering-search` | [17-filtering-search.md](plans/17-filtering-search.md) | Global filtering: date range, service, restaurant, place, amount, search | PR 9 |
| **PR 18** | `feat/manual-sync` | [18-manual-sync-button.md](plans/18-manual-sync-button.md) | Manual sync button UI + sync status display, progress tracking | PR 4 |
| **PR 19** | `feat/settings-sources` | [19-settings-sources.md](plans/19-settings-sources.md) | Settings page: connected sources, Gmail status, service catalog status, data management | PR 3 |
| **PR 20** | `feat/polish-launch` | [20-polish-and-launch.md](plans/20-polish-and-launch.md) | Final polish: loading states, error handling, empty states, README, deploy prep | PR 10–19 |
| **PR 21** | `feat/swiggy-parser-subsection` | [21-swiggy-parser-and-subsection.md](plans/21-swiggy-parser-and-subsection.md) | Wave 2 Food: Swiggy email/PDF parser + enable `/food/swiggy` subsection & Zomato-vs-Swiggy comparison | PR 10 |
| **PR 22** | `feat/rapido-parser-subsection` | [22-rapido-parser-and-subsection.md](plans/22-rapido-parser-and-subsection.md) | Wave 2 Rides: Rapido email/PDF parser + enable `/rides/rapido` subsection & Uber-vs-Rapido comparison | PR 11 |
| **PR 23** | `feat/bookmyshow-parser-subsection` | [23-bookmyshow-parser-and-subsection.md](plans/23-bookmyshow-parser-and-subsection.md) | Wave 2 Events: BookMyShow email/PDF parser + enable `/events/bookmyshow` subsection & District-vs-BMS comparison | PR 13 |

---

## Design System Reference

| Document | Purpose |
|----------|---------|
| [color-system.md](design/color-system.md) | Color palette, gradients, semantic tokens |
| [component-library.md](design/component-library.md) | UI component specs and usage patterns |
| [page-layouts.md](design/page-layouts.md) | Page structure, responsive breakpoints, grid system |

---

## Agent Skills & Rules

See [SKILLS.md](SKILLS.md) for all agent behavior rules, including the critical `.env` / `.gitignore` / `client_secret.json` read prohibition.

---

## Branch Naming Convention

```
feat/<feature-name>       — New feature
fix/<issue-description>   — Bug fix
update/<what-changed>     — Improvement to existing feature
```

**Branch format:** `usr/sakshammaggu/<type>-<description>` (matching existing PR #1 convention)

**Workflow per PR:**
1. `git checkout -b usr/sakshammaggu/<branch-name>` from `main`
2. Develop and commit
3. `git push -u origin usr/sakshammaggu/<branch-name>`
4. `gh pr create --title "..." --body "..." --base main`
5. Wait for user review before merging

---

## Environment Variables (from .env.example)

```
BILLANATOMY_GOOGLE_CLIENT_ID       — Google OAuth client ID
BILLANATOMY_GOOGLE_CLIENT_SECRET   — Google OAuth client secret
BILLANATOMY_GOOGLE_AUTH_URI        — Google auth URI
BILLANATOMY_GOOGLE_TOKEN_URI       — Google token URI
BILLANATOMY_GOOGLE_REDIRECT_URI    — OAuth redirect URI
BILLANATOMY_FRONTEND_URI           — Frontend URL (e.g. http://localhost:3000)
BILLANATOMY_BACKEND_URI            — Backend URL (e.g. http://localhost:8000)
```

**Additional keys needed (to be added in relevant PRs):**
```
BILLANATOMY_MONGODB_URI            — MongoDB connection string
BILLANATOMY_MONGODB_DB_NAME        — Database name
BILLANATOMY_JWT_SECRET             — JWT signing secret for session tokens
```

---

## Key Decisions Made

1. **MongoDB over PostgreSQL** — as specified; flexible schema suits varied bill formats
2. **Beanie ODM** — async MongoDB ODM built on PyMongo Async (`pymongo.AsyncMongoClient`), works naturally with FastAPI
3. **Shadcn/ui + Tailwind** — modern, composable, not funky
4. **Recharts** — lightweight, React-native charting library
5. **Email-first approach** — Gmail API as primary data source, with inline PDF attachments and redirected invoice-link PDF fetching (e.g., Blinkit) plus manual PDF fallback
6. **Manual sync first** — sync button on demand; automatic sync deferred to later phase
7. **PR-driven development** — each feature is a reviewable, trackable PR
