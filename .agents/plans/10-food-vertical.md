# PR 10 — Food Vertical

## Branch: `usr/sakshammaggu/feat-food-vertical`
## Depends on: PR 9

## Goal
Food page: Zomato + Swiggy — KPIs, cost split, top restaurants, order detail drawer.

---

## Layout (matches mockup)
- KPIs: Food spend, Orders, Fees as % of food, Coupons saved
- Where your money went: Stacked bar (food/delivery/platform/taxes/packaging)
- Top restaurants: Ranked by spend
- Order list: Paginated food orders
- Service filter: All / Zomato / Swiggy

## Backend: `GET /api/bills/stats/food`
Food-specific aggregations: cost split, top restaurants, zomato vs swiggy

---

## Acceptance Criteria
- [ ] Food page renders with all sections
- [ ] Cost split chart accurate
- [ ] Top restaurants sorted by spend
- [ ] Order detail drawer shows full breakdown
- [ ] Zomato/Swiggy filter works
