# PR 19 — Settings & Sources

## Branch: `usr/sakshammaggu/feat-settings-sources`
## Depends on: PR 3

## Goal
Settings page: connected sources, Gmail status, data management.

---

## Sections
1. **Connected Sources**: Gmail status, Sync Now / Disconnect, PDF Upload
2. **Sync Settings**: Frequency display, backfill depth
3. **Data Management**: Bill count, export (JSON/CSV), clear all
4. **Supported Services**: Grid grouped by vertical driven by canonical service catalog (`Active`: Zomato, Uber, Blinkit, District; `Soon`: Swiggy, Rapido, BookMyShow)
5. **About**: Version, changelog, license

## Components
- SourceCard.tsx, PDFUploader.tsx
- ServiceStatusList.tsx, DataManagement.tsx

---

## Acceptance Criteria
- [ ] Gmail status displayed correctly
- [ ] Disconnect works with confirmation
- [ ] PDF upload works
- [ ] Export downloads JSON/CSV
- [ ] Service list shows supported services
