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
- `EventsVerticalMetrics` in `app/schemas/aggregation.py` & `_build_events_insights` in `app/services/bill_stats.py` compute `spend_by_type`, `top_venues` (with `ticket_count`), `total_convenience_fees`, `avg_convenience_fee_pct`, `total_tickets`, `bookings_with_conv_fee_count`, `max_convenience_fee`, `total_fnb_spend`, `bookings_with_fnb_count`, and per-booking `booking_fee_breakdown`.
- `GET /api/bills` & `BillSummary` support `event_type` and `venue` filters, extended Events metadata keys (`event_name`, `screen`, `booking_id`, `district_order_id`, `district_bundle_emails`, `district_bundle_pdfs`), plus `convenience_fee` and `taxes`.

---

## Acceptance Criteria
- [x] `/events` and `/events/district` render with timeline
- [x] `BookMyShow` subsection renders with `Soon` badge and disabled state
- [x] Convenience fee analysis correct
- [x] Spend by type breakdown
- [x] Expandable booking cards
