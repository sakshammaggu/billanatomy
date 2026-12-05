# PR 6 — PDF Parser

## Branch: `usr/sakshammaggu/feat-pdf-parser`
## Depends on: PR 5

## Goal
Parse PDF invoice attachments from emails to extract bill data.

---

## Tasks

### 1. PDF Extraction (`parsers/pdf_parser.py`)
- Use `pdfplumber` for text extraction (superior table support)
- Extract text from all pages
- Identify service from PDF content (Wave 1 active services: Zomato, Uber, Blinkit, District + generic fallback)
- Route to service-specific extraction logic

### 2. PDF Content Patterns
- Header: service name, order ID, date
- Items table: name, qty, price, total
- Charges: delivery, platform, taxes
- Total: final amount

### 3. Integration with Sync Engine
- Check email attachments for PDFs during sync
- Download, parse, create Bill
- Prefer PDF over email body when both exist
- For Blinkit emails without an inline PDF attachment that include an invoice download link, `services/blinkit_invoice.py` (added in PR 8) follows redirects securely, downloads the hosted PDF, and passes it into `parse_pdf_bytes`

### 4. Upload Endpoint
- `POST /api/bills/upload-pdf` — Accept PDF upload
- Parse and return bill for review

---

## Acceptance Criteria
- [x] PDF text extraction works
- [x] Service identification from content
- [x] Bill creation from PDF
- [x] Upload endpoint processes PDFs
