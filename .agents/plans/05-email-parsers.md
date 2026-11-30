# PR 5 — Email Parsers

## Branch: `usr/sakshammaggu/feat-email-parsers`
## Depends on: PR 4

## Goal
Implement HTML email parsers for each supported service.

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
        """items + charges - discounts ≈ total (within ₹1 rounding)"""
```

## Parsers to Build

### 1. Zomato (`parsers/zomato.py`)
Restaurant, items×qty, delivery/platform/packaging, taxes, coupon, tip, total, order ID

### 2. Swiggy (`parsers/swiggy.py`)
Restaurant, items×qty, delivery/platform, taxes, discounts, total, order ID

### 3. Uber (`parsers/uber.py`)
Pickup/drop, distance/duration, base fare, surge, taxes, tip, total, trip ID

### 4. Rapido (`parsers/rapido.py`)
Pickup/drop, fare breakdown, ride type, total, ride ID

### 5. Blinkit (`parsers/blinkit.py`)
Items×qty, handling/delivery/small-cart fee, discounts, total, order ID

### 6. District (`parsers/district.py`)
Venue, event type, ticket price, convenience fee, taxes, total, booking ID

### 7. BookMyShow (`parsers/bookmyshow.py`)
Movie/event, venue/screen/seats, ticket×qty, convenience fee, taxes, total

## Strategy
- BeautifulSoup + CSS selectors per service email template
- Regex for ₹ amounts
- Validate: items + charges - discounts ≈ total
- Mark `parsed_needs_check` on validation failure

## Dependencies: `beautifulsoup4`, `lxml`

---

## Acceptance Criteria
- [ ] Each parser extracts data from sample emails
- [ ] Bill validation catches mismatches
- [ ] Registry routes emails to correct parser
- [ ] Failed parses logged with email ID
