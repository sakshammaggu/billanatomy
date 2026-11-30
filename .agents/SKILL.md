---
name: billanatomy-rules
description: >-
  Critical rules for the BillAnatomy project. Must be loaded before any work.
  Covers file access restrictions, git workflow, architecture conventions.
---

# BillAnatomy Project Rules

## 🚫 ABSOLUTE FILE ACCESS RESTRICTIONS

**NEVER read, open, cat, type, or reference the contents of:**
- `.env` — Contains real secrets
- `.gitignore` — Do not read
- `client_secret.json` / `client_secret_*.json` — Contains Google OAuth credentials

**ALWAYS use `.env.example`** to understand environment variable keys.

## Git Workflow
- Branch from `main`: `usr/sakshammaggu/<type>-<description>`
- Push and create PR via `gh pr create`
- NEVER merge — wait for user review
- Commit types: `feat`, `fix`, `refactor`, `style`, `docs`, `chore`

## Architecture
- Backend: `billanatomy/src/backend/app/` — FastAPI + Beanie + Motor
- Frontend: `billanatomy/src/frontend/src/` — Next.js App Router + Shadcn/ui + Tailwind
- Plans: `.agents/plans/` — 20 PR plans
- Design: `.agents/design/` — Color system, components, layouts

## Plan Reference
See `.agents/PLAN.md` for the master plan and PR roadmap.
See `.agents/SKILLS.md` for detailed rules and conventions.
