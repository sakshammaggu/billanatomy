# BillAnatomy

> One dashboard to dissect every rupee you spend across all apps.

BillAnatomy captures receipts and invoices from email (Gmail API) and uploaded PDFs, stores structured bill data in MongoDB via Beanie ODM, and presents spending breakdowns, hidden fees, and insights in a modern Next.js dashboard.

## Architecture

- **Backend (`billanatomy/src/backend`)**: FastAPI + Pydantic Settings + PyMongo Async / Beanie ODM
- **Frontend (`billanatomy/src/frontend`)**: Next.js (App Router) + TypeScript + Tailwind CSS + Shadcn/ui + Recharts
- **Database**: MongoDB
- **Roadmap**: See [`.agents/PLAN.md`](.agents/PLAN.md)

## Quick Start

### 1. Environment Variables

Copy `.env.example` to `.env` at the repository root and configure your values:

- `BILLANATOMY_MONGODB_URI` (default: `mongodb://localhost:27017`)
- `BILLANATOMY_MONGODB_DB_NAME` (default: `billanatomy`)
- `BILLANATOMY_FRONTEND_URI` (default: `http://localhost:3000`)
- `BILLANATOMY_BACKEND_URI` (default: `http://localhost:8000`)
- `NEXT_PUBLIC_API_URL` (default: `http://localhost:8000`)
- `BILLANATOMY_GOOGLE_CLIENT_ID`, `BILLANATOMY_GOOGLE_CLIENT_SECRET`, `BILLANATOMY_GOOGLE_REDIRECT_URI` (Google OAuth2 credentials for Gmail connection)
- `BILLANATOMY_TOKEN_ENCRYPTION_KEY`, `BILLANATOMY_JWT_SECRET` (required in staging/production; optional in local development)

### 2. Configure MongoDB

Either use **MongoDB Atlas** by setting `BILLANATOMY_MONGODB_URI="mongodb+srv://..."` in `.env`, or run MongoDB locally on `localhost:27017` (`Start-Service MongoDB`).

### 3. Run the Backend (FastAPI)

```powershell
cd billanatomy/src/backend
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000
```

Verify health, live status, and Gmail sync endpoints:

```powershell
curl http://localhost:8000/api/health
curl http://localhost:8000/api/status
curl http://localhost:8000/api/sync/status
# Trigger Gmail sync (also resolves Blinkit invoice links to full PDFs automatically)
curl -X POST http://localhost:8000/api/sync/trigger -H "Content-Type: application/json" -d "{}"
# Re-run Wave 1 HTML parsers & Blinkit invoice link resolution over stored emails without hitting Gmail
curl -X POST http://localhost:8000/api/sync/reparse -H "Content-Type: application/json" -d "{}"
# Upload and parse a PDF invoice (append ?save=false for preview without saving)
curl -X POST http://localhost:8000/api/bills/upload-pdf -F "file=@invoice.pdf"
# Query bills, overview KPIs, and hidden fee analytics
curl "http://localhost:8000/api/bills?limit=10&sort_by=order_date"
curl http://localhost:8000/api/bills/stats/overview
curl http://localhost:8000/api/bills/stats/fees
```

Run backend tests:

```powershell
pytest -v
```

### 4. Run the Frontend (Next.js)

```powershell
cd billanatomy/src/frontend
npm install
npm run dev
```

Open `http://localhost:3000` in your browser.

## License

MIT — see [LICENSE](LICENSE).
