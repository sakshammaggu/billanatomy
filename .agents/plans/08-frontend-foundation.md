# PR 8 — Frontend Foundation

## Branch: `usr/sakshammaggu/feat-frontend-foundation`
## Depends on: PR 7

## Goal
Build the app shell — sidebar, header, theme, responsive layout.

---

## Components

### AppShell.tsx — Main layout wrapper
Sidebar left + main content with header. Responsive collapse.

### Sidebar.tsx — Navigation
📊 Overview, 🍕 Food, 🚗 Rides, ⚡ Quick Commerce, 🎬 Events, ✈️ Travel, 💸 Hidden Costs, 💡 Insights, ⚙️ Settings
- Active item highlight, collapsible icon-only mode
- BillAnatomy logo top, sync status bottom

### Header.tsx
Page title, date range picker, sync button, responsive

### KPICard.tsx
Label, value, optional trend. Consistent across pages.

### BillCard.tsx
Service icon, merchant, amount, date, detail level badge

### OrderDetailDrawer.tsx
Full breakdown: items, charges, discounts, total, review section

### EmptyState.tsx — Illustrated empty states with CTAs

### LoadingSkeleton.tsx — Skeleton loaders matching each page

---

## Responsive Breakpoints
- Desktop ≥1024px: Full sidebar + content
- Tablet 768-1023px: Collapsed sidebar (icons)
- Mobile <768px: Hidden sidebar, hamburger

---

## Acceptance Criteria
- [ ] Sidebar renders with navigation
- [ ] Active route highlighted
- [ ] Responsive across breakpoints
- [ ] KPI cards, bill cards render
- [ ] Loading skeletons work
- [ ] Empty states with CTAs
