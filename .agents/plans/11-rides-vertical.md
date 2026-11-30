# PR 11 — Rides Vertical

## Branch: `usr/sakshammaggu/feat-rides-vertical`
## Depends on: PR 9

## Goal
Rides page: Uber + Rapido — cost/km, surge analysis, frequent routes.

---

## Layout (matches mockup)
- KPIs: Ride spend, Rides, Cost/km, Surge extra
- Cost per km by hour: Horizontal bar chart by time-of-day
- Frequent routes: Top routes with avg fare
- Ride list: Paginated history
- Service filter: All / Uber / Rapido / Ola

## Backend: `GET /api/bills/stats/rides`
Ride-specific aggregations: cost/km, surge total, time-of-day analysis

---

## Acceptance Criteria
- [ ] Rides page renders
- [ ] Cost/km calculated correctly
- [ ] Surge analysis accurate
- [ ] Time-of-day chart works
- [ ] Service filter toggles
