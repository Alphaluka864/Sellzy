import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session
from .config import ALLOWED_HOSTS, CORS_ORIGINS, MAX_BODY_BYTES, PROD
from .db import Base, engine, get_db
from .routers import auth, catalog, comms, finance, ops, people, sales

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

@asynccontextmanager
async def lifespan(app: FastAPI):
    if not PROD:
        Base.metadata.create_all(engine)  # development convenience; production uses `alembic upgrade head`
    yield

app = FastAPI(title="Sellzy API", lifespan=lifespan,
              docs_url=None if PROD else "/docs", redoc_url=None, openapi_url=None if PROD else "/openapi.json")  # no public API map in production

APP_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; font-src 'self' data:; "
           "connect-src 'self'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'; object-src 'none'")
API_CSP = "default-src 'none'; frame-ancestors 'none'"

@app.middleware("http")
async def harden(request: Request, call_next):
    try:
        too_big = int(request.headers.get("content-length") or 0) > MAX_BODY_BYTES
    except ValueError:
        return JSONResponse({"detail": "Bad Content-Length"}, status_code=400)
    if too_big:
        return JSONResponse({"detail": "Request too large"}, status_code=413)
    resp = await call_next(request)
    h, path = resp.headers, request.url.path
    is_api = path.startswith("/api") or path == "/health"
    h["X-Content-Type-Options"] = "nosniff"
    h["X-Frame-Options"] = "DENY"
    h["Referrer-Policy"] = "no-referrer"
    h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"
    h["Cross-Origin-Opener-Policy"] = "same-origin"
    h["X-Robots-Tag"] = "noindex, nofollow"
    h["Content-Security-Policy"] = API_CSP if is_api else APP_CSP
    if is_api:
        h["Cache-Control"] = "no-store"  # authenticated data must never sit in a browser, CDN or proxy cache
        h["Pragma"] = "no-cache"
    elif path.startswith("/assets/"):
        h["Cache-Control"] = "public, max-age=31536000, immutable"  # hashed filenames
    elif "text/html" in h.get("content-type", ""):
        h["Cache-Control"] = "no-cache"
    if PROD:
        h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return resp

if CORS_ORIGINS:  # explicit origins only; never "*" because cookies are involved
    app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_credentials=True,
                       allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"], allow_headers=["Authorization", "Content-Type"])
if ALLOWED_HOSTS:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)

for r in (auth.router, catalog.router, sales.router, comms.router, finance.router, people.router, ops.router):
    app.include_router(r, prefix="/api")

@app.get("/health")
@app.get("/api/health")  # also reachable through the frontend's /api proxy, so deployments can verify the whole path
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse({"status": "database unavailable"}, status_code=503)
    return {"status": "ok"}

# ---- serve the built frontend (frontend/dist) from the same origin: one process, no CORS needed ----
STATIC = Path(os.environ.get("STATIC_DIR") or Path(__file__).resolve().parents[2] / "frontend" / "dist").resolve()
if (STATIC / "index.html").exists():
    if (STATIC / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "Not found")
        f = (STATIC / path).resolve()
        if path and f.is_file() and STATIC in f.parents:  # never serve anything outside the dist folder
            return FileResponse(f)
        return FileResponse(STATIC / "index.html")  # client-side routes (/products/stock, /orders/...)
