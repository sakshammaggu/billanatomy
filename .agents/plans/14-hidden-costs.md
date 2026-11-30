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

---

## Acceptance Criteria
- [ ] Fee by type chart accurate across all services
- [ ] Fee by app breakdown correct
- [ ] Discount reality check math right
- [ ] Biggest offenders sorted by fee %
- [ ] Monthly comparison trends
