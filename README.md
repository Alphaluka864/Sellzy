# Sellzy

Seller admin dashboard: a React frontend (`frontend/`) and a FastAPI backend (`backend/`) in one project.
**Deploying it? Read [DEPLOYMENT.md](DEPLOYMENT.md) (free setup: Render + Neon) and [SECURITY.md](SECURITY.md).**

## Run it locally (needs Python 3.11+, Node 20.19+ or 22, make)
```bash
cp .env.example .env     # set SECRET_KEY (the command is in the file); optionally ADMIN_PASSWORD
make setup
make seed                # tables + admin user + DEMO data (development only); prints a random admin password if you left it blank
make dev                 # open http://localhost:5173
```
Sign in with `ADMIN_EMAIL` and the admin password. API docs (development only): http://127.0.0.1:8000/docs.
`make start` builds the frontend and serves everything from http://localhost:8000.

## Checks
`make test` runs the backend tests (15) and the frontend type-check, tests (4) and production build. The CI workflow also runs the backend tests on PostgreSQL and audits both dependency trees (`make audit`).

## If the page is blank or empty
1. Use the address that matches how you started it: `make dev` -> http://localhost:5173, `make start` -> http://localhost:8000.
2. Press F12 and read the **Console** and **Network** tabs. A crash shows a "Something went wrong" screen with the message.
3. Sign-in only works after `make seed`; tables are empty until data exists (see "Data" in DEPLOYMENT.md).
4. After updating, run `npm --prefix frontend install`, restart `make dev`, hard-refresh (Ctrl+Shift+R). Delete any old `frontend/.env`.

## Layout
- `backend/app/routers/` API routes; `backend/migrations/` database migrations (Alembic); `backend/tests/` tests.
- `frontend/src/features/` one folder per page group, each with an `api.ts` for its backend calls.
- `render.yaml` (free Render service), `Dockerfile`, `frontend/netlify.toml` / `vercel.json` (optional frontend-only hosting), `scripts/` deployment helpers.
- Roles: Seller Admin and Manager (everything, incl. money, staff, reports); Inventory Clerk (stock, categories, purchase orders); Support (reviews, inbox). Details in SECURITY.md.
