# PR 8 — Frontend Foundation & Blinkit Invoice Link Scraper

## Branch: `usr/sakshammaggu/feat-frontend-foundation`
## Depends on: PR 7

## Goal
Build the reusable frontend app shell & foundation components (collapsible vertical subsections in Sidebar, `ServiceSubsectionBar`, `ComingSoonServiceState`, `KPICard`, `BillCard`, `OrderDetailDrawer`, `EmptyState`, `LoadingSkeleton`) **and** add the **Blinkit Email-Link PDF Invoice Scraper & Parser** so Blinkit receipt emails containing a redirect/download link (instead of an inline PDF attachment) automatically follow the link, download the invoice PDF during sync, parse complete line items/fees/taxes/discounts, and persist/upgrade the `Bill` in MongoDB.

---

## Part A — Blinkit Email-Link PDF Scraper & Sync Pipeline (Backend)

### Scenario
Blinkit transactional order/invoice emails often contain an invoice link or button (e.g. `"Download Invoice"`, `"View Tax Invoice"`, tracking redirect URL) instead of an attached PDF file. Clicking the link redirects (HTTP 301/302/303/307/308 or HTML viewer/meta-refresh interstitial) to the hosted PDF invoice containing full item, store, fee, GST, discount, and payment details.

### Components & Flow
1. **Blinkit Email & Link Extraction (`app/parsers/blinkit.py`, `app/parsers/registry.py`, `app/models/catalog.py`)**
   - Recognize Blinkit invoice/order emails across `blinkit.com` (including subdomains like `mail.blinkit.com`), `grofers.com`, and `blinkcommerce.com`.
   - `extract_blinkit_invoice_links(html_content, text_content)` extracts and scores candidate invoice/PDF links from `<a href>` tags (button text, `alt`, `title`, `aria-label`, surrounding context, and URL tokens) and plain-text URLs while ignoring unsubscribe, privacy, help, feedback, and social links.
2. **SSRF-Safe Redirect & PDF Downloader (`app/services/blinkit_invoice.py`)**
   - `validate_public_invoice_url()` enforces `http`/`https` schemes and rejects localhost, loopback, link-local (`169.254.169.254`), private, and reserved IPs across both literal hosts and DNS resolution on **every** redirect hop.
   - `fetch_pdf_from_url()` follows bounded redirects manually, handles intermediate HTML viewer pages (`<meta http-equiv="refresh">`, JS location redirects, `<iframe>`/`<embed>`/`<object>`, or download PDF links), enforces size (`pdf_max_upload_bytes`) and timeout limits, retries transient `429`/`5xx`/network errors, and verifies `%PDF-` magic bytes.
3. **Sync Engine & PDF Parser Integration (`app/services/sync_engine.py`, `app/parsers/pdf_parser.py`)**
   - During `POST /api/sync/trigger` and `POST /api/sync/reparse`, when a Blinkit email lacks a parsed inline PDF attachment, `sync_engine` resolves candidate invoice links, downloads the PDF, runs `parse_pdf_bytes(..., service_hint="blinkit")`, merges any email `order_ref`/`payment_method` fallback, and calls `persist_parsed_bill()` (creating or upgrading `TOTALS_ONLY` bills to `FULL`).
   - Records `invoice_link_url` and `fetched_pdf_sha256` on `ProcessedEmail` (`app/models/processed_email.py`) and source attribution (`invoice_source="email_link"`, `invoice_link_url`, `invoice_final_url`) in `Bill.metadata`.
   - Improves `pdf_parser.py` / `base.py` table summary handling (multi-page/two-invoice Blinkit GST PDFs, `Total Invoice Value` / `Invoice Value`, and excluding standalone `"Total"` table rows from line items).

---

## Part B — Frontend Foundation

### AppShell.tsx — Main layout wrapper
Sidebar left + main content with header. Responsive collapse.

### Sidebar.tsx — Navigation
📊 Overview, 🍕 Food, 🚗 Rides, ⚡ Quick Commerce, 🎬 Events, ✈️ Travel, 💸 Hidden Costs, 💡 Insights, ⚙️ Settings, 📡 System Status (`/status`)
- Active item highlight, collapsible icon-only mode
- Expandable service subsections under active multi-provider verticals (e.g., Food → All, Zomato, Swiggy `[Soon]` disabled)
- BillAnatomy logo top, live Gmail/sync status bottom (fetched dynamically)

### ServiceSubsectionBar.tsx — In-page Service Subsections
Horizontal segmented tabs rendered under vertical headers (`/food`, `/rides`, `/events`, `/quick-commerce`) with `All`, active service sub-routes, and disabled `Soon` tabs matching Sidebar styling.

### ComingSoonServiceState.tsx
Graceful fallback card when visiting an upcoming service subsection URL directly (e.g., `/food/swiggy`), linking back to the active service.

### Header.tsx
Page title, optional page action slot, quick Sync Now trigger (with live syncing state), API/DB status badge, refresh, and theme toggle.

### KPICard.tsx
Label, value, optional trend/subtitle, icon, loading skeleton, and interactive click/link support. Consistent across pages.

### BillCard.tsx & DetailLevelBadge.tsx & StarRating.tsx
Service brand indicator, canonical/merchant name, formatted INR amount, date, item count, source pill, detail level badge (`Full`, `Totals only`, `Needs check`), and read-only star rating.

### OrderDetailDrawer.tsx
Slide-out `Sheet` from right (480px desktop, full mobile): fetches `GET /api/bills/{bill_id}` and renders Items → Charges → Discounts → Total & Reconciliation → Source & Metadata (including Blinkit invoice link URL) → Interactive Review (`StarRating`, tags, notes via `PATCH /api/bills/{bill_id}`).

### EmptyState.tsx — Illustrated empty states with CTAs

### LoadingSkeleton.tsx — Skeleton loaders matching each page

---

## Responsive Breakpoints
- Desktop ≥1024px: Full sidebar + content
- Tablet 768-1023px: Collapsed sidebar (icons)
- Mobile <768px: Hidden sidebar, hamburger

---

## Acceptance Criteria
- [x] Blinkit emails with invoice links (no attached PDF) follow redirects, download the PDF, parse full bill details, and save/upgrade the Bill in MongoDB during sync & reparse
- [x] SSRF protections block localhost/private/link-local targets on initial URLs and redirect hops
- [x] Sidebar renders with collapsible vertical subsections & active/Soon states
- [x] `ServiceSubsectionBar` and `ComingSoonServiceState` match Sidebar active/Soon styling
- [x] Responsive across desktop, tablet, and mobile breakpoints
- [x] `KPICard`, `BillCard`, `OrderDetailDrawer`, `LoadingSkeleton`, and `EmptyState` work cleanly with live backend APIs
