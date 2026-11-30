# PR 15 — Insights Engine

## Branch: `usr/sakshammaggu/feat-insights-engine`
## Depends on: PR 14

## Goal
Pattern detection, alerts, suggestions engine + Insights page.

---

## Insight Categories

### Spending Patterns
Late-night ordering, impulse small-cart, weekend vs weekday, surge-time rides

### Savings Opportunities
Fee-heavy orders, coupon vs fee net, repeat items cheaper elsewhere

### Alerts
Spend spike vs average, unusual amounts, price changes

### Personalization
"You order from X every Y days", "Most ordered item", "Peak hour"

## Backend: `GET /api/insights`

## Frontend: `app/insights/page.tsx`
Highlights grid, categorized sections, click → related orders

---

## Acceptance Criteria
- [ ] At least 5 insight types implemented
- [ ] Insights page renders with categories
- [ ] Click insight shows related orders
