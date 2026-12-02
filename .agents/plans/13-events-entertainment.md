# PR 13 — Events & Entertainment

## Branch: `usr/sakshammaggu/feat-events-entertainment`
## Depends on: PR 9

## Goal
Events vertical (`/events`) with service subsections: **District** (`/events/district` active first) and **BookMyShow** (`/events/bookmyshow` disabled with `Soon` tag until PR 23) — event timeline, convenience fees.

---

## Layout & Subsections
- Service Subsection Bar (top): `All Events` | `District` (active) | `BookMyShow [Soon]` (disabled)
- Sidebar Subsection (expanded under Events): `All Events`, `District`, `BookMyShow [Soon]`
- KPIs: Total spend, Bookings, Convenience fees total
- Event Timeline: Chronological list with venue/event details
- Spend by type: Movies vs dining vs concerts
- Convenience fee analysis: Per booking breakdown

## Backend: `GET /api/bills/stats/events?service=...`

---

## Acceptance Criteria
- [ ] `/events` and `/events/district` render with timeline
- [ ] `BookMyShow` subsection renders with `Soon` badge and disabled state
- [ ] Convenience fee analysis correct
- [ ] Spend by type breakdown
- [ ] Expandable booking cards
