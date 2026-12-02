# PR 23 — Wave 2 Events: BookMyShow Parser & Subsection

## Branch: `usr/sakshammaggu/feat-bookmyshow-parser-subsection`
## Depends on: PR 13

## Goal
Implement production-grade BookMyShow HTML/PDF parsing and activate the `/events/bookmyshow` subsection across backend and frontend, unlocking District-vs-BookMyShow comparison on `/events`.

---

## Backend Tasks
- Implement `parsers/bookmyshow.py` (movie/event name, venue/screen/seats, ticket×qty, convenience fee, taxes, booking ID)
- Support BookMyShow ticket PDFs in `parsers/pdf_parser.py`
- Update `SERVICE_CATALOG` in `models/catalog.py`: promote `bookmyshow` from `coming_soon` to `active`
- Add BookMyShow HTML fixture unit tests

## Frontend Tasks
- Update `SERVICE_META.bookmyshow.status` from `"coming_soon"` to `"active"` in `src/lib/constants.ts`
- Enable `/events/bookmyshow` subsection tab & sidebar sub-item (removes `Soon` badge & disabled state)
- Add District vs BookMyShow convenience-fee comparison on `/events`

---

## Acceptance Criteria
- [ ] BookMyShow receipts parse with venue/seats/convenience fee metadata
- [ ] `/events/bookmyshow` subsection renders live bookings & KPIs
- [ ] `/events` compares District vs BookMyShow cleanly
