# PR 5 — Email Parsers

## Branch: `usr/sakshammaggu/feat-email-parsers`
## Depends on: PR 4

## Goal
Implement the HTML email parser framework (`BaseEmailParser`, `ParserRegistry`) and Wave 1 active service parsers (**Zomato**, **Uber**, **Blinkit**, **District**) with thorough HTML fixture tests.

> **Phased Rollout:** Wave 2 parsers (**Swiggy** → PR 21, **Rapido** → PR 22, **BookMyShow** → PR 23) will be built and reviewed in dedicated PRs after Wave 1 is verified end-to-end.

---

## Base Parser (`parsers/base.py`)
```python
class BaseEmailParser(ABC):
    service_name: str
    vertical: str

    @abstractmethod
    async def can_parse(self, sender: str, subject: str) -> bool: ...

    @abstractmethod
    async def parse(self, html_content: str, subject: str, received_at: datetime) -> Optional[Bill]: ...

    def validate_bill(self, bill: Bill) -> bool:
        """items + charges - upfront_discounts ≈ total (within ₹1 rounding)"""
```

## Wave 1 Parsers to Build

### 1. Zomato (`parsers/zomato.py` — Food)
Restaurant, items×qty, delivery/platform/packaging, taxes, coupon, tip, total, order ID

### 2. Uber (`parsers/uber.py` — Rides)
Vehicle type (`Auto Saver`, `Uber Auto`, `Uber Go`, `Uber Go AC`, `Uber Moto`/Bike, `Non AC Saver`, `Uber Comfort`, `Uber Premier`, `Uber Metro`, etc.), pickup/drop addresses & clock times (`pickup_time`, `drop_time`), distance/duration, license plate, driver name & rating, static-map GPS coordinates (`pickup_lat`, `pickup_lng`, `drop_lat`, `drop_lng`, `route_map_url`), base/suggested fare + wait time, surge, booking fee, insurance/tolls, taxes, tip, total, trip/purchase ID (stored in `bill.metadata`)

### 3. Blinkit (`parsers/blinkit.py` — Quick Commerce)
Items×qty, handling/delivery/small-cart fee, discounts, total, order ID, plus `extract_blinkit_invoice_links` for emails that link to a hosted PDF invoice (resolved during sync in PR 8 via `services/blinkit_invoice.py`).

### 4. District (`parsers/district.py` — Events)
Venue, event type, ticket price, convenience fee, taxes, total, booking ID (stored in `bill.metadata`)

> **Deferred to Wave 2 PRs:** `swiggy.py` (PR 21), `rapido.py` (PR 22), `bookmyshow.py` (PR 23).

## Strategy
- BeautifulSoup + CSS selectors per service email template
- Regex for ₹ amounts
- Validate: items + charges - discounts ≈ total
- Mark `parsed_needs_check` on validation failure

## Dependencies: `beautifulsoup4`, `lxml`

---

## Acceptance Criteria
- [x] Each parser extracts data from sample emails
- [x] Bill validation catches mismatches
- [x] Registry routes emails to correct parser
- [x] Failed parses logged with email ID
