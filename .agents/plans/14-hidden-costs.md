# PR 14 — Hidden Costs Page

## Branch: `usr/sakshammaggu/feat-hidden-costs`
## Depends on: PR 10, 11, 12, 13

## Goal
Signature "Hidden Costs" page — cross-app fee analysis, discount reality check.

---

## Layout (matches mockup)
- Total hidden costs (big number top right)
- By fee type: Horizontal bars — delivery, surge, shipping, convenience, handling+platform
- By app: Fee amounts per service
- Discount reality check: Coupons saved vs fees added → net impact
- Biggest offenders: Orders where fees exceed 25% of bill

## Backend: `GET /api/bills/stats/fees`
- Shared `HIDDEN_FEE_FIELDS` source of truth in `app/models/bill.py` reused across `BillCharges.hidden_fees_total`, `BillFilters.fee_type` validation, `build_bill_query`, and `get_fee_stats`.
- Extended `FeeBreakdownItem.bill_count`, `FeeOffenderBill.order_date_has_time`, `FeeStatsResponse.offenders_total_count`, and consistent component-fallback discount reconciliation across `discount_reality`, `by_service`, and `monthly_trend`.
- Added `fee_type` filtering (`any` or any hidden fee key) to `GET /api/bills` and linked `hidden_costs` to `/hidden-costs` in `/api/status`.

---

## Acceptance Criteria
- [x] Fee by type chart accurate across all services
- [x] Fee by app breakdown correct
- [x] Discount reality check math right
- [x] Biggest offenders sorted by fee %
- [x] Monthly comparison trends
