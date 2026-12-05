# PR 12 — Quick Commerce Vertical

## Branch: `usr/sakshammaggu/feat-quick-commerce-vertical`
## Depends on: PR 9

## Goal
Quick Commerce vertical (`/quick-commerce`) with **Blinkit** (`/quick-commerce/blinkit` active) — basket analysis, small-cart fees, item tracking.

> **Ingestion Note (PR 8):** Blinkit order emails often deliver an invoice download link instead of an inline PDF attachment; `sync_engine` resolves those links via `app/services/blinkit_invoice.py`, downloads the PDF invoice, and extracts full item/fee/tax details into MongoDB.

---

## Layout & Subsections
- Service Subsection Bar (top): `All Quick Commerce` | `Blinkit` (active; extensible for Zepto/Instamart later)
- KPIs: Spend, Orders/week, Avg basket, Small-cart orders
- Order cards: Totals-only vs full breakdown shown differently
- Insight strip: Small-cart fee analysis
- Most bought items: Frequently purchased
- Basket size histogram: Order amount distribution

## Backend: `GET /api/bills/stats/quick-commerce?service=...`

---

## Acceptance Criteria
- [ ] `/quick-commerce` and `/quick-commerce/blinkit` render
- [ ] Totals-only vs full shown differently
- [ ] Small-cart fee analysis correct
- [ ] Most bought items tracked
