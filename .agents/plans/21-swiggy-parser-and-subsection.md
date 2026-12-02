# PR 21 — Wave 2 Food: Swiggy Parser & Subsection

## Branch: `usr/sakshammaggu/feat-swiggy-parser-subsection`
## Depends on: PR 10

## Goal
Implement production-grade Swiggy HTML/PDF parsing and activate the `/food/swiggy` subsection across backend and frontend, unlocking Zomato-vs-Swiggy comparison on `/food`.

---

## Backend Tasks
- Implement `parsers/swiggy.py` (restaurant, items×qty, delivery/platform/packaging fees, taxes, coupons, tip, order ID)
- Support Swiggy PDF invoices in `parsers/pdf_parser.py`
- Update `SERVICE_CATALOG` in `models/catalog.py`: promote `swiggy` from `coming_soon` to `active`
- Add Swiggy HTML fixture unit tests

## Frontend Tasks
- Update `SERVICE_META.swiggy.status` from `"coming_soon"` to `"active"` in `src/lib/constants.ts`
- Enable `/food/swiggy` subsection tab & sidebar sub-item (removes `Soon` badge & disabled state)
- Add Zomato vs Swiggy split comparison card on `/food`

---

## Acceptance Criteria
- [ ] Swiggy HTML & PDF receipts parse and pass `validate_bill`
- [ ] `/food/swiggy` subsection renders live Swiggy orders & KPIs
- [ ] `/food` compares Zomato vs Swiggy cleanly
