# PR 10 — Food Vertical

## Branch: `usr/sakshammaggu/feat-food-vertical`
## Depends on: PR 9

## Goal
Food vertical (`/food`) with service subsections: **Zomato** (`/food/zomato` active first) and **Swiggy** (`/food/swiggy` disabled with `Soon` tag until PR 21) — KPIs, cost split, top restaurants, order detail drawer.

---

## Layout & Subsections
- Service Subsection Bar (top): `All Food` | `Zomato` (active) | `Swiggy [Soon]` (disabled)
- Sidebar Subsection (expanded under Food): `All Food`, `Zomato`, `Swiggy [Soon]`
- KPIs: Food spend, Orders, Fees as % of food, Coupons saved
- Where your money went: Stacked bar (food/delivery/platform/taxes/packaging)
- Top restaurants: Ranked by spend
- Order list: Paginated food orders

## Backend: `GET /api/bills/stats/food?service=...`
Food-specific aggregations: cost split, top restaurants, optional `service` scoping for `/food/zomato` (and `/food/swiggy` in PR 21).

---

## Acceptance Criteria
- [x] `/food` and `/food/zomato` render with all sections
- [x] `Swiggy` subsection renders with `Soon` badge and disabled state (matching Sidebar `Soon` UX)
- [x] Cost split chart accurate
- [x] Top restaurants sorted by spend
- [x] Order detail drawer shows full breakdown
- [x] Direct visit to `/food/swiggy` shows `ComingSoonServiceState`
