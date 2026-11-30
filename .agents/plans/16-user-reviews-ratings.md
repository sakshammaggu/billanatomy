# PR 16 — User Reviews & Ratings

## Branch: `usr/sakshammaggu/feat-user-reviews-ratings`
## Depends on: PR 10

## Goal
User rating, tagging, notes system on orders for personalization.

---

## Features
- **Rating:** 1-5 stars, quick-rate from list, full review in drawer
- **Notes:** Free-text per order, searchable
- **Tags:** Predefined (favorite, waste, office, party, etc.) + custom
- **Quality tracking:** Avg rating per restaurant, best/worst in insights

## Components
- StarRating.tsx — Interactive 1-5 stars
- ReviewPanel.tsx — In OrderDetailDrawer
- TagChip.tsx — Colored, clickable filter chips

## Backend: `PATCH /api/bills/{id}`, `GET /api/bills/stats/ratings`

---

## Acceptance Criteria
- [ ] Rate orders 1-5 stars
- [ ] Notes added and edited
- [ ] Tags assigned and filtered
- [ ] Ratings aggregate per restaurant
