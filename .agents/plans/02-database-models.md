# PR 2 — Database Models

## Branch: `usr/sakshammaggu/feat-database-models`
## Depends on: PR 1

## Goal
Define all MongoDB document models using Beanie ODM for the core bill schema, sync state, and merchant normalization.

---

## Models to Create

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
    payment_method: Optional[str]

    detail_level: str             # "totals_only", "parsed_needs_check", "full"

    source_type: str              # "email", "pdf", "manual"
    source_email_id: Optional[str]
    source_file_path: Optional[str]
    raw_content_ref: Optional[str]

    user_rating: Optional[int]
    user_notes: Optional[str]
    user_tags: List[str] = []
    is_reviewed: bool = False

    created_at: datetime
    updated_at: datetime
    parser_version: Optional[str]
```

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
    last_history_id: Optional[str]
    last_synced_at: Optional[datetime]
    status: str                   # "idle", "syncing", "error"
    total_emails_processed: int = 0
    last_error: Optional[str]
```

### 6. `ProcessedEmail` (collection: `processed_emails`)
```python
class ProcessedEmail(Document):
    gmail_message_id: str
    thread_id: Optional[str]
    sender: str
    subject: str
    received_at: datetime
    status: str                   # "processed", "failed", "skipped", "pending"
    service_detected: Optional[str]
    bill_id: Optional[str]
    error: Optional[str]
    raw_snippet: Optional[str]
    created_at: datetime
```

### 7. `Merchant` (collection: `merchants`)
```python
class Merchant(Document):
    raw_name: str
    canonical_name: str
    service: str
    vertical: str
    category: Optional[str]
    location: Optional[str]
    created_at: datetime
```

---

## Pydantic Response Schemas
- `BillResponse`, `BillListResponse`, `BillSummary`
- `SyncStateResponse`
- `AggregationResponse`

---

## Acceptance Criteria
- [ ] All models defined with types and indexes
- [ ] Beanie init includes all document models
- [ ] Basic CRUD works (create + query a bill)
- [ ] Schemas serialize/deserialize correctly
