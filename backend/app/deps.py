import math
from datetime import date, datetime, timezone
from fastapi import Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Date, func, select
from sqlalchemy.orm import Session
from .db import get_db
from .models import User
from .security import read_token

bearer = HTTPBearer(auto_error=False)

def current_user(cred: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    claims = read_token(cred.credentials, "access") if cred else None
    user = db.get(User, claims[0]) if claims else None
    if not user or not user.active or user.token_version != claims[1]:
        raise HTTPException(401, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    return user

def roles(*allowed: str):
    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(403, "You do not have permission to do this")
        return user
    return dep

# Role matrix: money, people and reports -> admin roles; stock/catalog writes -> + Inventory Clerk; reviews/inbox replies -> + Support.
admin_user = roles("Seller Admin", "Manager")
stock_user = roles("Seller Admin", "Manager", "Inventory Clerk")
support_user = roles("Seller Admin", "Manager", "Support")

def page_params(page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100)):
    return page, page_size

def paged(db: Session, stmt, pp, fn):
    page, size = pp
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = db.scalars(stmt.offset((page - 1) * size).limit(size)).all()
    return {"items": [fn(r) for r in rows], "total": total, "pages": max(1, math.ceil(total / size))}

def iso(dt: datetime | None):
    if dt is None: return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()

def parse_date(v: str | None) -> date | None:
    if not v: return None
    try: return date.fromisoformat(v)
    except ValueError: raise HTTPException(422, "date must be YYYY-MM-DD")

def num(x) -> float: return float(x or 0)

def on_date(col):
    """Calendar date (UTC) of a timestamp column. func.date works on SQLite and Postgres; CAST(.. AS DATE) silently returns just the year on SQLite."""
    return func.date(col, type_=Date)
