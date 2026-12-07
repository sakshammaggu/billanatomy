# PR 11 — Rides Vertical

## Branch: `usr/sakshammaggu/feat-rides-vertical`
## Depends on: PR 9

## Goal
Rides vertical (`/rides`) with service subsections: **Uber** (`/rides/uber` active first) and **Rapido** (`/rides/rapido` disabled with `Soon` tag until PR 22) — cost/km, surge analysis, frequent routes.

---

## Layout & Subsections
- Service Subsection Bar (top): `All Rides` | `Uber` (active) | `Rapido [Soon]` (disabled)
- Sidebar Subsection (expanded under Rides): `All Rides`, `Uber`, `Rapido [Soon]`
- KPIs: Ride spend, Rides, Cost/km, Surge extra
- Cost per km by hour: Horizontal bar chart by time-of-day
- Frequent routes: Top routes with avg fare
- Ride list: Paginated history

## Backend: `GET /api/bills/stats/rides?service=...`
Ride-specific aggregations: cost/km, surge total, time-of-day analysis, optional `service` scoping.

---

## Acceptance Criteria
- [x] `/rides` and `/rides/uber` render
- [x] `Rapido` subsection renders with `Soon` badge and disabled state
- [x] Cost/km calculated correctly
- [x] Surge analysis accurate
- [x] Time-of-day chart works
- [x] Direct visit to `/rides/rapido` shows `ComingSoonServiceState`
