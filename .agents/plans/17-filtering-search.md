# PR 17 — Global Filtering & Search

## Branch: `usr/sakshammaggu/feat-filtering-search`
## Depends on: PR 9

## Goal
Comprehensive filtering: date range, service, restaurant, amount, search.

---

## Filters
1. **Date Range** (global, header): Presets + custom picker, persisted in URL
2. **Service** (multi-select): Chips with service icons
3. **Amount Range**: Min-max slider + inputs
4. **Merchant Search**: Autocomplete with debounce
5. **Full-text Search**: Header search bar, across merchant/items/notes
6. **Sort**: Date, amount, rating

## Components
- FilterBar.tsx, DateRangePicker.tsx, ServiceFilterChips.tsx
- AmountRangeSlider.tsx, SearchBar.tsx, ActiveFilters.tsx

## State: URL search params (shareable/bookmarkable)

---

## Acceptance Criteria
- [ ] Date range filter works across pages
- [ ] Service filter correctly filters
- [ ] Amount range works
- [ ] Search returns relevant results
- [ ] Filters persist in URL
- [ ] Clear all resets everything
