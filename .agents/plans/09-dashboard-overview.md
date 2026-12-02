# PR 9 — Dashboard Overview

## Branch: `usr/sakshammaggu/feat-dashboard-overview`
## Depends on: PR 8

## Goal
Landing page: total spend, fees, orders, spend by vertical, recent orders, insights.

---

## Layout (matches mockup)
- KPI Row: Total spend, Fees & extras, Orders, Avg per order
- Spend by Vertical: Horizontal stacked bar chart
- Insights Panel: Top 3 insights
- Recent Orders: Last 10 orders as BillCard list
- Detail Coverage: Percentage badge
- Month Picker: Month/year selector

## Data Fetching
- `GET /api/bills/stats/overview?date_from=...&date_to=...`
- `GET /api/bills?limit=10&sort_by=order_date`
- `GET /api/status` (live backend status across infrastructure, Gmail OAuth, verticals, services, parsers, and features — never hardcoded locally; links to `/status` for full matrix)

## Interactivity
- Click KPI → navigate to relevant page
- Click vertical bar → navigate to vertical page
- Click order → open OrderDetailDrawer
- Click detail coverage → show orders needing attention

---

## Acceptance Criteria
- [ ] Overview renders with all sections
- [ ] KPIs show correct aggregated data
- [ ] Spend by vertical chart works
- [ ] Recent orders with detail level badges
- [ ] Month picker filters data
