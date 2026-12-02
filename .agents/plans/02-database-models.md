# PR 2 — Database Models

## Branch: `usr/sakshammaggu/feat-database-models`
## Depends on: PR 1

## Goal
Define all MongoDB document models using Beanie ODM (`pymongo.AsyncMongoClient`), domain enums, the canonical service rollout catalog (Wave 1 active vs Wave 2 `coming_soon`), Pydantic request/response schemas, and the Bill CRUD service layer.

---

## Models & Domain Foundations to Create

### 0. Domain Enums & Service Catalog (`enums.py`, `catalog.py`)
- `Vertical` (`StrEnum`): `food`, `quick_commerce`, `rides`, `shopping`, `events`, `travel`, `subscriptions`, `other`
- `ServiceName` (`StrEnum`): `zomato`, `swiggy`, `blinkit`, `uber`, `rapido`, `district`, `bookmyshow`, `other`
- `ServiceStatus` (`StrEnum`): `active`, `coming_soon`
- `DetailLevel`, `SourceType`, `SyncStatus`, `ProcessedEmailStatus` (`StrEnum`s)
- `SERVICE_CATALOG`: Single source of truth for vertical grouping, brand color, sender addresses, rollout wave, and `active` vs `coming_soon` status:
  - Food: `zomato` (`active`), `swiggy` (`coming_soon`)
  - Rides: `uber` (`active`), `rapido` (`coming_soon`)
  - Quick Commerce: `blinkit` (`active`)
  - Events: `district` (`active`), `bookmyshow` (`coming_soon`)

### 1. `Bill` (collection: `bills`)
```python
class Bill(Document):
    source_service: str           # "zomato", "swiggy", "uber", etc.
    vertical: str                 # "food", "rides", "quick_commerce", "events", "travel"
    order_ref: Optional[str]      # Order ID from the service
    merchant_name: str            # Restaurant/store name
    canonical_merchant: Optional[str]

    order_date: datetime
    parsed_at: datetime

    items: List[BillItem]
    charges: BillCharges
    discounts: BillDiscounts

    total_paid: float
    currency: str = "INR"
    payment_method: Optional[str]

    detail_level: str             # "totals_only", "parsed_needs_check", "full"

    source_type: str              # "email", "pdf", "manual"
    source_email_id: Optional[str]
    source_file_path: Optional[str]
    raw_content_ref: Optional[str]
    metadata: dict[str, Any] = {} # Ride route/distance/duration, Event venue/seats, etc.

    user_rating: Optional[int]    # 1..5
    user_notes: Optional[str]
    user_tags: List[str] = []
    is_reviewed: bool = False

    created_at: datetime
    updated_at: datetime
    parser_version: Optional[str]
```

> **Deduplication Indexes:** Use MongoDB `partialFilterExpression` (`{"$type": "string"}`) on `source_email_id` and `(source_service, order_ref)` rather than `sparse=True` so multiple `None` fields never trigger `DuplicateKeyError`.

### 2. `BillItem` (embedded)
```python
class BillItem(BaseModel):
    name: str
    quantity: int = 1
    unit_price: float
    line_total: float
    category: Optional[str]
```

### 3. `BillCharges` (embedded)
```python
class BillCharges(BaseModel):
    delivery_fee: float = 0
    platform_fee: float = 0
    handling_fee: float = 0
    small_cart_fee: float = 0
    packaging_fee: float = 0
    surge_fee: float = 0
    convenience_fee: float = 0
    shipping_fee: float = 0
    taxes: float = 0
    tip: float = 0
    other_charges: float = 0
```

### 4. `BillDiscounts` (embedded)
```python
class BillDiscounts(BaseModel):
    coupon_code: Optional[str]
    coupon_discount: float = 0
    cashback: float = 0
    other_discount: float = 0
    total_discount: float = 0
```

### 5. `SyncState` (collection: `sync_states`)
```python
class SyncState(Document):
    source: str
    account_email: Optional[str] = None
    last_history_id: Optional[str] = None
    last_synced_at: Optional[datetime] = None
    status: SyncStatus = SyncStatus.IDLE
    total_emails_processed: int = 0
    current_run_total: int = 0
    current_run_processed: int = 0
    current_run_failed: int = 0
    current_run_skipped: int = 0
    last_error: Optional[str] = None
    created_at: datetime
    updated_at: datetime
```

### 6. `ProcessedEmail` (collection: `processed_emails`)
```python
class ProcessedEmail(Document):
    gmail_message_id: str
    thread_id: Optional[str] = None
    sender: str
    subject: str = ""
    received_at: datetime
    status: ProcessedEmailStatus = ProcessedEmailStatus.PENDING
    service_detected: Optional[str] = None
    bill_id: Optional[str] = None
    has_pdf_attachment: bool = False
    error: Optional[str] = None
    raw_snippet: Optional[str] = None
    created_at: datetime
    updated_at: datetime
```

### 7. `Merchant` (collection: `merchants`)
```python
class Merchant(Document):
    raw_name: str
    raw_name_normalized: str
    canonical_name: str
    service: str
    vertical: str
    category: Optional[str] = None
    location: Optional[str] = None
    created_at: datetime
    updated_at: datetime
```

---

## Pydantic Schemas & CRUD Service
- `BillCreate`, `BillUpdate`, `BillResponse`, `BillListResponse`, `BillSummary`, `BillFilters`
- `SyncStateResponse`, `ProcessedEmailResponse`
- `MerchantCreate`, `MerchantResponse`
- `AggregationResponse`, `ServiceCatalogItem`
- `services/bill_service.py`: async CRUD (`create_bill`, `get_bill_by_id`, `list_bills`, `update_bill`, `delete_bill`) + merchant resolution helper

---

## Acceptance Criteria
- [ ] All models defined with types, validators, and indexes (`partialFilterExpression` for optional unique keys)
- [ ] `DOCUMENT_MODELS` and Beanie init include all 4 document models
- [ ] Service catalog encodes Wave 1 (`active`) vs Wave 2 (`coming_soon`) services
- [ ] Basic CRUD works (create + query + update + delete a bill)
- [ ] Schemas serialize/deserialize cleanly including `id` strings and UTC timestamps
