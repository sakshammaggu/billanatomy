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

## Backend: `GET /api/bills/stats/quick-commerce?service=...` & `GET /api/bills`
- `QuickCommerceVerticalMetrics` (`app/schemas/aggregation.py` & `app/services/bill_stats.py`): `orders_per_week`, `avg_basket_size`, `avg_items_per_order`, `small_cart_orders_count`, `small_cart_orders_pct`, `total_small_cart_fees`, `avg_small_cart_fee`, `small_cart_avg_basket`, `total_handling_fees`, `total_delivery_fees`, `total_surge_fees`, `avg_fee_per_order`, `total_mrp_savings`, `most_bought_items`, and `basket_histogram` (`₹0–₹199` through `₹2,000+`).
- `BillFilters` / `build_bill_query` / `_build_common_filters_dep` (`app/schemas/bill.py`, `app/services/bill_service.py`, `app/api/bills.py`): added `has_small_cart` filter and compact `small_cart_fee`, `handling_fee`, `items_preview`, `mrp_savings`, and `invoice_source` fields on `BillSummary`.

---

## Acceptance Criteria
- [x] `/quick-commerce` and `/quick-commerce/blinkit` render
- [x] Totals-only vs full shown differently
- [x] Small-cart fee analysis correct
- [x] Most bought items tracked
- [x] Basket size histogram & interactive bracket/item/small-cart filtering work end-to-end
