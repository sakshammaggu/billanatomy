# PR 7 — Bills CRUD API

## Branch: `usr/sakshammaggu/feat-bill-api`
## Depends on: PR 6

## Goal
Complete Bills API: list, filter, aggregate, detail, manual edit endpoints.

---

## Endpoints

### `GET /api/bills` — List & Filter
Params: `service`, `vertical`, `date_from`, `date_to`, `merchant`, `min_amount`, `max_amount`, `detail_level`, `is_reviewed`, `search`, `sort_by`, `page`, `limit`

### `GET /api/bills/{bill_id}` — Single Bill detail

### `PATCH /api/bills/{bill_id}` — Update (user review)

### `DELETE /api/bills/{bill_id}` — Delete

### `GET /api/bills/stats/overview` — Overview KPIs
Total spend, fees, orders, avg, detail coverage, spend by vertical

### `GET /api/bills/stats/{vertical}` — Vertical-specific stats

### `GET /api/bills/stats/fees` — Fee analysis (Hidden Costs)
By fee type, by service, coupons vs fees net impact

### `GET /api/bills/stats/merchants` — Top merchants

### `GET /api/bills/stats/timeline` — Spend trends

---

## Acceptance Criteria
- [ ] All CRUD endpoints work
- [ ] Filtering by all parameters
- [ ] Pagination correct
- [ ] Aggregation queries accurate
- [ ] MongoDB pipelines indexed
