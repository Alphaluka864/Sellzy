# One project: backend/ (FastAPI) + frontend/ (React). Run `make help`.
.PHONY: help setup seed dev build start test audit

help:
	@echo "make setup  - create .venv, install backend + frontend dependencies"
	@echo "make seed   - create tables, the admin user and demo data (development only; reads .env)"
	@echo "make dev    - backend on :8000 and frontend on :5173 together (open :5173)"
	@echo "make start  - build the frontend and serve EVERYTHING from :8000"
	@echo "make test   - backend tests + frontend type-check, tests and production build"
	@echo "make audit  - check dependencies for known vulnerabilities"

setup:
	python3 -m venv .venv
	.venv/bin/pip install -q -r backend/requirements-dev.txt
	npm --prefix frontend install

seed:
	cd backend && ../.venv/bin/python -m app.seed --demo

dev:
	@trap 'kill 0' INT TERM EXIT; (cd backend && ../.venv/bin/uvicorn app.main:app --reload --port 8000) & npm --prefix frontend run dev

build:
	npm --prefix frontend run build

start: build
	cd backend && ../.venv/bin/python -m app.seed && ../.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000

test:
	cd backend && ../.venv/bin/python -m pytest -q
	cd frontend && npx tsc --noEmit && npm test && npm run build

audit:
	cd backend && ../.venv/bin/pip-audit -r requirements.txt
	cd frontend && npm audit
