# PR 22 — Wave 2 Rides: Rapido Parser & Subsection

## Branch: `usr/sakshammaggu/feat-rapido-parser-subsection`
## Depends on: PR 11

## Goal
Implement production-grade Rapido HTML/PDF parsing and activate the `/rides/rapido` subsection across backend and frontend, unlocking Uber-vs-Rapido comparison on `/rides`.

---

## Backend Tasks
- Implement `parsers/rapido.py` (pickup/drop, ride type, distance/duration, fare/surge/taxes, ride ID)
- Support Rapido PDF receipts in `parsers/pdf_parser.py`
- Update `SERVICE_CATALOG` in `models/catalog.py`: promote `rapido` from `coming_soon` to `active`
- Add Rapido HTML fixture unit tests

## Frontend Tasks
- Update `SERVICE_META.rapido.status` from `"coming_soon"` to `"active"` in `src/lib/constants.ts`
- Enable `/rides/rapido` subsection tab & sidebar sub-item (removes `Soon` badge & disabled state)
- Add Uber vs Rapido comparison card on `/rides`

---

## Acceptance Criteria
- [ ] Rapido receipts parse with route & cost/km metadata
- [ ] `/rides/rapido` subsection renders live Rapido rides & KPIs
- [ ] `/rides` compares Uber vs Rapido cleanly
