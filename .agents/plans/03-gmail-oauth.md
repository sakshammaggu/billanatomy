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

---

## Acceptance Criteria
- [ ] OAuth consent screen opens correctly
- [ ] Tokens stored encrypted in MongoDB
- [ ] Status endpoint reports connection state
- [ ] Token refresh works
- [ ] Disconnect revokes and clears tokens
