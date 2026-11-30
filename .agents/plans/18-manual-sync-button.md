# PR 18 — Manual Sync Button

## Branch: `usr/sakshammaggu/feat-manual-sync`
## Depends on: PR 4

## Goal
Sync button UI with progress tracking and status display.

---

## Features
- **Sync Button** (header/sidebar): Rotating icon while syncing, last sync time
- **Progress Modal**: Progress bar, current email, found/error counts
- **Status Indicator**: Sidebar footer — green/yellow/red dot
- **Result Toast**: "Synced 15 new bills" with click to view

## Backend: `GET /api/sync/progress` — Polling or SSE for real-time progress

## Components
- SyncButton.tsx, SyncProgressModal.tsx
- SyncStatusIndicator.tsx, SyncResultToast.tsx

---

## Acceptance Criteria
- [ ] Sync button triggers sync
- [ ] Progress shown in real-time
- [ ] Results displayed with counts
- [ ] Errors handled gracefully
- [ ] Cannot re-trigger during active sync
