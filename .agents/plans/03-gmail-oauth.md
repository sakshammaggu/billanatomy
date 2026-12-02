# PR 3 — Gmail OAuth

## Branch: `usr/sakshammaggu/feat-gmail-oauth`
## Depends on: PR 2

## Goal
Implement Gmail OAuth2 flow so users can connect their Gmail account to BillAnatomy.

---

## Backend Endpoints (`api/auth.py`)

### `GET /api/auth/google/url`
- Generate OAuth consent URL with `gmail.readonly` scope
- Include CSRF state parameter
- Return `{ "auth_url": "https://..." }`

### `GET /api/auth/google/callback`
- Exchange authorization code for tokens
- Store refresh token encrypted (Fernet) in MongoDB
- Create/update SyncState
- Redirect to frontend with success

### `GET /api/auth/status`
- Return `{ "connected": bool, "email": str, "last_synced": str }`

### `POST /api/auth/disconnect`
- Revoke tokens, remove from DB, reset sync state

## Token Management (`services/gmail.py`)
- Auto-refresh expired access tokens
- Build authenticated Gmail API client
- Encrypt refresh tokens at rest

---

## Frontend
- "Connect Gmail" button (Google branded)
- Connected status display with email
- Disconnect with confirmation dialog
- OAuth callback page at `/auth/callback`
- Settings Connected Sources page at `/settings`
- Live System, Vertical, Service & Feature Status (`GET /api/status`, Overview `/` summary + dedicated `/status` page) driven dynamically from backend route/parser/catalog/DB introspection (no hardcoded frontend status)

---

## Acceptance Criteria
- [x] OAuth consent screen opens correctly
- [x] Tokens stored encrypted in MongoDB
- [x] Status endpoint reports connection state
- [x] Token refresh works
- [x] Disconnect revokes and clears tokens
- [x] Dynamic `/api/status` & `/status` + Overview live status reflect real backend routes, parsers, catalog, and DB counts
