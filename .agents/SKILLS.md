# Agent Skills & Rules — BillAnatomy

> Rules and skills that govern agent behavior throughout this project.

---

## 🚫 CRITICAL — File Access Restrictions

These rules are **absolute and non-negotiable**. They override all other instructions.

### NEVER READ these files:
- **`.env`** — Contains real secrets. NEVER read, open, cat, or reference its contents.
- **`.gitignore`** — Do not read.
- **`client_secret.json`** / `client_secret_*.json` — Contains Google OAuth credentials. NEVER read.

### ALWAYS READ instead:
- **`.env.example`** — Use this to understand what environment variable keys exist. It contains placeholder values, not real secrets.

### Why this matters:
- Reading `.env` could leak real API keys, secrets, and credentials into the conversation context
- The `.env.example` file contains the same keys with dummy values — it has everything needed

---

## 🔀 Git & PR Workflow

### Branch naming
```
usr/sakshammaggu/feat-<feature-description>
usr/sakshammaggu/fix-<bug-description>
usr/sakshammaggu/update-<what-changed>
```

### PR workflow
1. Always start from `main`: `git checkout main && git pull origin main`
2. Create feature branch: `git checkout -b usr/sakshammaggu/feat-<name>`
3. Make atomic, well-described commits
4. Push: `git push -u origin usr/sakshammaggu/feat-<name>`
5. Create PR: `gh pr create --title "<clear title>" --body "<description with changes list>" --base main`
6. **NEVER merge PRs** — wait for user review and approval
7. **NEVER force push** unless explicitly asked

### Commit message format
```
<type>: <short description>

<optional body explaining why>
```
Types: `feat`, `fix`, `refactor`, `style`, `docs`, `chore`, `test`

---

## 🏗️ Architecture Rules

### Backend (FastAPI)
- All routes go in `billanatomy/src/backend/app/api/`
- Business logic goes in `billanatomy/src/backend/app/services/`
- Database models go in `billanatomy/src/backend/app/models/`
- Pydantic schemas go in `billanatomy/src/backend/app/schemas/`
- Parser modules go in `billanatomy/src/backend/app/parsers/`
- Config reads from env vars with the `BILLANATOMY_` prefix
- Use `async` everywhere — FastAPI + PyMongo Async (`pymongo.AsyncMongoClient` with Beanie 2.x)
- Always add type hints to function signatures
- Keep canonical vertical/service rollout state (`active` vs `coming_soon`) synced between backend `app/models/catalog.py` and frontend `src/lib/constants.ts`

### Frontend (Next.js)
- Use App Router (not Pages Router)
- Components in `src/components/` with subdirectories by domain
- Shared UI primitives from Shadcn/ui in `src/components/ui/`
- API calls through a centralized client in `src/lib/api.ts`
- Types in `src/types/`
- Use TypeScript strict mode
- Tailwind CSS for all styling — no CSS modules, no styled-components
- Use `"use client"` only when necessary (interactivity, hooks)

### Database (MongoDB)
- Use Beanie ODM for document models
- Collection names are lowercase plural: `bills`, `sync_states`, `merchants`
- Always include `created_at` and `updated_at` timestamps
- Index frequently queried fields

---

## 🎨 Design Rules

- Follow the color system in `.agents/design/color-system.md`
- Follow component specs in `.agents/design/component-library.md`
- Modern, clean, professional — NOT funky or flashy
- Generous whitespace, clear typography hierarchy
- Responsive: desktop-first but mobile-friendly
- Loading skeletons for async data (never blank screens)
- Meaningful empty states with calls to action

---

## 📦 Dependency Management

### Backend
- Pin major versions in `requirements.txt`
- Core dependencies: `fastapi`, `uvicorn`, `motor`, `beanie`, `pydantic`, `python-dotenv`
- Gmail: `google-api-python-client`, `google-auth-oauthlib`
- PDF: `PyPDF2` or `pdfplumber`

### Frontend
- Use `npm` (not yarn or pnpm) unless project already uses another
- Core: `next`, `react`, `tailwindcss`, `shadcn/ui`
- Charts: `recharts`
- HTTP: `axios` or native `fetch`
- Icons: `lucide-react`
- Date handling: `date-fns`

---

## 🧪 Testing

- Backend: pytest with httpx for API tests
- Frontend: defer to later PRs
- Every parser should have at least a basic test with sample HTML

---

## 📝 Documentation

- Update `CHANGELOG.md` with every PR
- Keep the PR description detailed with what changed and why
- Update `README.md` as the project grows
