# PR 11 — Rides Vertical

## Branch: `usr/sakshammaggu/feat-rides-vertical`
## Depends on: PR 9

## Goal
Rides vertical (`/rides`) with service subsections: **Uber** (`/rides/uber` active first) and **Rapido** (`/rides/rapido` disabled with `Soon` tag until PR 22) — cost/km, surge analysis, frequent routes.

---

## Layout & Subsections
- Service Subsection Bar (top): `All Rides` | `Uber` (active) | `Rapido [Soon]` (disabled)
- Sidebar Subsection (expanded under Rides): `All Rides`, `Uber`, `Rapido [Soon]`
- KPIs: Ride spend, Rides (with total km & total ride time), Cost/km, Surge extra
- Cost per km by hour: Horizontal bar chart by time-of-day (₹/km, Avg fare, Rides toggles + surge hour highlights)
- Featured Trip Spotlight: Latest/selected ride preview with `<` / `>` stepping, Pickup & Drop times, license plate, driver name & rating, Google Maps pin/route links, fare/charges split, and Drawer link
- Frequent routes: Top pickup → drop corridors with avg fare, avg distance, surge total, click-to-filter, and direct Google Maps route link
- Cost split & Ride types: `CostSplitStack` + surge summary + clickable vehicle breakdown (`Auto Saver`, `Uber Auto`, `Uber Go`, `Uber Go AC`, `Uber Moto` / Bike, `Non AC Saver`, `Uber Comfort`, `Uber Premier`, `Uber Metro`, etc.)
- Rides spend trend: Monthly / daily bar chart (`SpendTimelineCard`)
- Ride list: Paginated history (`BillCard` showing route corridor, pickup/drop times, distance, duration, license plate, driver rating) + `OrderDetailDrawer` (`Trip & Route Details` visual timeline with Google Maps links)

## Backend: `GET /api/bills/stats/rides?service=...` & `GET /api/bills`
- `UberEmailParser` (`v1.4.0`): extracts all Uber ride types (`Auto Saver`, `Uber Auto`, `Uber Go`, `Uber Go AC`, `Uber Moto`/Bike, `Non AC Saver`, `Uber Comfort`, `Uber Premier`, `Uber Metro`, etc.), pickup/drop addresses & clock times (`pickup_time`, `drop_time`), `distance_km`, `duration_minutes`, `license_plate`, `driver_name`, `driver_rating`, static-map GPS coordinates (`pickup_lat`/`pickup_lng`, `drop_lat`/`drop_lng`), `Suggested fare` + `Wait Time` + `Insurance`, and `Purchase ID`.
- Ride-specific aggregations (`GET /api/bills/stats/rides`): cost/km, surge total, time-of-day analysis, frequent routes with GPS coordinates, vehicle breakdown, optional `service` scoping.
- Ride list filters (`GET /api/bills`): `vehicle_type`, `pickup`, `drop`, `has_surge`, and metadata search (`pickup`, `drop`, `vehicle_type`, `license_plate`, `driver_name`), plus compact ride metadata on `BillSummary`.

---

## Acceptance Criteria
- [x] `/rides` and `/rides/uber` render
- [x] `Rapido` subsection renders with `Soon` badge and disabled state
- [x] Cost/km calculated correctly
- [x] Surge analysis accurate
- [x] Time-of-day chart works
- [x] Direct visit to `/rides/rapido` shows `ComingSoonServiceState`
- [x] `OrderDetailDrawer` & `FeaturedRideCard` show pickup/drop times, license plate, driver rating, and Google Maps links
