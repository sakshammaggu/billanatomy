# PR 1 — Project Scaffold

## Branch: `usr/sakshammaggu/feat-project-scaffold`

## Goal
Set up the complete project structure for both Next.js frontend and FastAPI backend with MongoDB connection, Tailwind CSS, and Shadcn/ui.

---

## Backend Tasks

### 1. Restructure FastAPI app
- Reorganize `billanatomy/src/backend/app/` into proper modules:
  - `config.py` — Pydantic Settings class reading `BILLANATOMY_*` env vars
  - `database.py` — MongoDB connection using Motor + Beanie initialization
  - `main.py` — Updated app with lifespan events (DB connect/disconnect)
- Create empty directory stubs:
  - `models/` with `__init__.py`
  - `schemas/` with `__init__.py`
  - `api/` with `__init__.py` and `health.py`
  - `services/` with `__init__.py`
  - `parsers/` with `__init__.py`
  - `utils/` with `__init__.py`

### 2. Update requirements.txt
```
fastapi
uvicorn[standard]
python-dotenv
motor
beanie
pydantic[email]
pydantic-settings
google-api-python-client
google-auth-oauthlib
google-auth-httplib2
PyPDF2
pdfplumber
python-dateutil
httpx
beautifulsoup4
lxml
cryptography
```

### 3. Health check endpoint
- `GET /api/health` → `{ "status": "healthy", "db": "connected", "version": "0.2.0" }`

---

## Frontend Tasks

### 1. Initialize Next.js app
- Create `billanatomy/src/frontend/` using `npx create-next-app@latest`
- App Router, TypeScript, Tailwind CSS, ESLint, `src/` directory, import alias `@/`

### 2. Install and configure Shadcn/ui
- `npx shadcn@latest init`
- Install base components: `button`, `card`, `badge`, `separator`, `skeleton`, `tooltip`, `dropdown-menu`, `sheet`, `dialog`

### 3. Install charting and utilities
- `recharts`, `lucide-react`, `date-fns`, `axios`, `swr`

### 4. Set up project structure
- `src/components/ui/` — Shadcn components
- `src/components/layout/` — Sidebar.tsx, Header.tsx, AppShell.tsx
- `src/components/dashboard/` — (placeholder)
- `src/components/bills/` — (placeholder)
- `src/components/filters/` — (placeholder)
- `src/lib/api.ts` — Axios instance with base URL
- `src/lib/utils.ts` — Currency formatter, date formatter
- `src/lib/constants.ts` — Service names, verticals, colors
- `src/types/index.ts` — TypeScript interfaces
- `src/hooks/` — (placeholder)

### 5. Configure Tailwind with custom theme
- Extend colors with BillAnatomy palette (see design/color-system.md)
- Set up font: Inter
- Configure dark mode support (class strategy)

---

## .env.example Updates
Add:
```
BILLANATOMY_MONGODB_URI="mongodb://localhost:27017"
BILLANATOMY_MONGODB_DB_NAME="billanatomy"
NEXT_PUBLIC_API_URL="http://localhost:8000"
```

---

## Acceptance Criteria
- [ ] `uvicorn app.main:app --reload` starts without errors
- [ ] `GET /api/health` returns 200 with DB status
- [ ] `npm run dev` starts Next.js on localhost:3000
- [ ] Tailwind and Shadcn components render correctly
- [ ] Folder structure matches the plan
