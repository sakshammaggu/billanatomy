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

## Known Senders Registry (`parsers/registry.py`)
```python
KNOWN_SENDERS = {
    "zomato": { "emails": ["no-reply@zomato.com"], "vertical": "food" },
    "swiggy": { "emails": ["noreply@swiggy.in"], "vertical": "food" },
    "uber":   { "emails": ["noreply@uber.com"], "vertical": "rides" },
    "rapido": { "emails": ["no-reply@rapido.bike"], "vertical": "rides" },
    "blinkit":{ "emails": ["no-reply@blinkit.com"], "vertical": "quick_commerce" },
    "district":{ "emails": ["noreply@district.in"], "vertical": "events" },
    "bookmyshow":{ "emails": ["noreply@bookmyshow.com"], "vertical": "events" }
}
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
- [ ] Manual sync fetches emails from Gmail
- [ ] Known senders correctly identified
- [ ] HTML body extracted and stored
- [ ] PDF attachments detected
- [ ] Incremental sync works (historyId)
- [ ] Failed emails don't stop sync
