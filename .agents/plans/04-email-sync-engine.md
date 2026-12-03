# PR 4 — Email Sync Engine

## Branch: `usr/sakshammaggu/feat-email-sync-engine`
## Depends on: PR 3

## Goal
Build the sync engine that fetches emails from Gmail, identifies receipts, and stores them for parsing.

---

## Core Flow
```
Sync trigger → Fetch new emails since last historyId
  → For each: dedupe → classify sender → extract HTML + attachments
  → Store ProcessedEmail → pass to parser → create Bill → update SyncState
```

## Known Senders Registry (`parsers/registry.py` + `models/catalog.py`)
Read known senders from `SERVICE_CATALOG` so active Wave 1 services (`zomato`, `uber`, `blinkit`, `district`) are synced first while Wave 2 services (`swiggy`, `rapido`, `bookmyshow`) remain registered with `status="coming_soon"` (`enabled=False`) until their dedicated PRs:
```python
# Derived from SERVICE_CATALOG where status == ServiceStatus.ACTIVE
# Wave 1 active: zomato (food), uber (rides), blinkit (quick_commerce), district (events)
# Wave 2 coming_soon: swiggy (food), rapido (rides), bookmyshow (events)
```

## Gmail Service (`services/gmail.py`)
- `build_gmail_service()` — Authenticated client
- `fetch_emails_since(history_id)` — Incremental via history API
- `fetch_emails_initial(max_results, query)` — Initial backfill
- `get_email_content(message_id)` — Full message with body/attachments
- `extract_html_body(message)` — Decode base64 HTML
- `extract_attachments(message)` — Download PDF attachments

## Sync Engine (`services/sync_engine.py`)
- `run_sync()` — Orchestrator: backfill or incremental
- `classify_email(sender, subject)` — Match known senders
- Progress tracking: `{ total, processed, failed, skipped }`
- Error handling: per-email failures logged, sync continues

## API Endpoints (`api/sync.py`)
- `POST /api/sync/trigger` — Start manual sync
- `GET /api/sync/status` — Current sync state and progress

## Safety
- Gmail rate limit respect (batching, backoff)
- Idempotency via `gmail_message_id`
- Save progress after each email (crash recovery)

---

## Acceptance Criteria
- [x] Manual sync fetches emails from Gmail
- [x] Known senders correctly identified
- [x] HTML body extracted and stored
- [x] PDF attachments detected
- [x] Incremental sync works (historyId)
- [x] Failed emails don't stop sync
