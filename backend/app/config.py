import os, secrets
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")  # project-root .env; real environment variables win

ENV = os.environ.get("APP_ENV", "development").lower()
PROD = ENV == "production"

SECRET_KEY = os.environ.get("SECRET_KEY", "")
if PROD:
    if len(SECRET_KEY) < 32:
        raise RuntimeError("SECRET_KEY must be a random string of at least 32 characters when APP_ENV=production")
elif not SECRET_KEY:
    SECRET_KEY = secrets.token_urlsafe(48)  # development only: random per process, so sessions end on restart
    print("WARNING: SECRET_KEY is not set; using a temporary one (development only).")

_db = os.environ.get("DATABASE_URL", "sqlite:///./sellzy.db")
for old in ("postgres://", "postgresql://"):  # hosting providers hand out these; SQLAlchemy needs the driver name
    if _db.startswith(old): _db = "postgresql+psycopg://" + _db[len(old):]
DATABASE_URL = _db
if PROD and _db.startswith("sqlite") and os.environ.get("ALLOW_SQLITE_IN_PRODUCTION") != "1":
    raise RuntimeError("SQLite is not allowed with APP_ENV=production: most hosts wipe local files on every deploy, which would delete your data. "
                       "Use a PostgreSQL DATABASE_URL (see DEPLOYMENT.md). Only on a single server with a persistent disk, set ALLOW_SQLITE_IN_PRODUCTION=1.")

# Needed only if the browser calls the API from another origin. With the /api proxy (Vercel/Netlify rewrite) leave it empty in production.
_default_cors = "" if PROD else "http://localhost:5173,http://127.0.0.1:5173"
CORS_ORIGINS = [o.strip() for o in os.environ.get("CORS_ORIGINS", _default_cors).split(",") if o.strip()]
ALLOWED_HOSTS = [h.strip() for h in os.environ.get("ALLOWED_HOSTS", "").split(",") if h.strip()]  # optional Host-header allow-list
COOKIE_DOMAIN = os.environ.get("COOKIE_DOMAIN") or None  # only for the "custom domains" deployment (see DEPLOYMENT.md)
ACCESS_MINUTES, REFRESH_DAYS = 30, 7
MAX_BODY_BYTES = 1_000_000
