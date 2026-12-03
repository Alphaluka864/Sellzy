import re
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Date, String, cast, false, func, or_, select, text
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import admin_user, current_user, iso, num, page_params, paged, parse_date, on_date
from ..models import Earning, Refund, User, Withdraw

router = APIRouter(dependencies=[Depends(admin_user)])  # earnings, withdrawals and refunds: admin roles only
HOLD = ("Pending", "Approved", "Paid")  # withdrawals that already claim part of the balance
D = lambda x: Decimal(str(x or 0))

def digits(q: str) -> str: return re.sub(r"\D", "", q)
def ref_id(raw: str, offset: int) -> int | None:
    """Accepts the displayed id ("WD-3001", "RF-2001") or the bare database id."""
    d = digits(raw)
    if not d: return None
    n = int(d)
    return n - offset if n >= offset else n
def id_match(col, offset: int, q: str):
    d = digits(q)
    return cast(col + offset, String).like(f"%{d}%") if d else false()

# ---------- earnings ----------
def balances(db: Session):
    net = Earning.gross - Earning.fee
    def s(*w): return D(db.scalar(select(func.coalesce(func.sum(net), 0)).where(*w)))
    held = D(db.scalar(select(func.coalesce(func.sum(Withdraw.amount), 0)).where(Withdraw.status.in_(HOLD))))
    paid = D(db.scalar(select(func.coalesce(func.sum(Withdraw.amount), 0)).where(Withdraw.status == "Paid")))
    return {"total": s(), "available": s(Earning.status == "Available") - held, "pending": s(Earning.status == "Pending"), "withdrawn": paid}

@router.get("/finance/earnings/summary")
def earnings_summary(db: Session = Depends(get_db)):
    return {k: num(v) for k, v in balances(db).items()}

def earning_row(e: Earning):
    return {"id": f"EA-{7000 + e.id}", "order": f"#{e.order_id}", "gross": num(e.gross), "fee": num(e.fee), "net": num(e.gross - e.fee), "status": e.status, "created_at": iso(e.created_at)}

@router.get("/finance/earnings")
def earnings(search: str = "", status: str = "", date: str = "", pp=Depends(page_params), db: Session = Depends(get_db)):
    s = select(Earning).order_by(Earning.id.desc())
    if search.strip(): s = s.where(or_(id_match(Earning.id, 7000, search), id_match(Earning.order_id, 0, search)))
    if status: s = s.where(Earning.status == status)
    if d := parse_date(date): s = s.where(on_date(Earning.created_at) == d)
    return paged(db, s, pp, earning_row)

# ---------- withdrawals ----------
def withdraw_row(w: Withdraw):
    return {"id": f"WD-{3000 + w.id}", "amount": num(w.amount), "method": w.method, "account": w.account, "status": w.status, "created_at": iso(w.created_at)}

@router.get("/finance/withdraws")
def withdraws(search: str = "", status: str = "", method: str = "", date: str = "", pp=Depends(page_params), db: Session = Depends(get_db)):
    s = select(Withdraw).order_by(Withdraw.id.desc())
    if search.strip(): s = s.where(id_match(Withdraw.id, 3000, search))
    if status: s = s.where(Withdraw.status == status)
    if method: s = s.where(Withdraw.method == method)
    if d := parse_date(date): s = s.where(on_date(Withdraw.created_at) == d)
    return paged(db, s, pp, withdraw_row)

class NewWithdraw(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    method: str = Field(pattern="^(Bank Transfer|Mobile Money)$")
    account: str = Field(min_length=6, max_length=40)

@router.post("/finance/withdraws", status_code=201)
def request_withdraw(body: NewWithdraw, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    acct = digits(body.account)
    if not 6 <= len(acct) <= 34: raise HTTPException(422, "Enter a valid account number")
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(7402)"))  # serialise withdrawals so two requests cannot both spend the same balance
    if body.amount > balances(db)["available"]: raise HTTPException(422, "Amount is more than your available balance")
    w = Withdraw(amount=body.amount, method=body.method, account=f"****{acct[-4:]}", requested_by=user.id)
    db.add(w); db.commit()
    return withdraw_row(w)

class WStatus(BaseModel):
    status: str = Field(pattern="^Cancelled$")  # sellers can only cancel; approving/paying is done by the platform

@router.patch("/finance/withdraws/{wid}")
def cancel_withdraw(wid: str, body: WStatus, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    n = ref_id(wid, 3000); w = db.get(Withdraw, n) if n else None
    if not w: raise HTTPException(404, "Withdrawal not found")
    if w.status != "Pending": raise HTTPException(409, "Only pending withdrawals can be cancelled")
    w.status = "Cancelled"; db.commit()
    return withdraw_row(w)

# ---------- refunds ----------
def refund_row(r: Refund):
    return {"id": f"RF-{2000 + r.id}", "order": f"#{r.order_id}", "customer": r.customer, "amount": num(r.amount), "reason": r.reason, "status": r.status, "created_at": iso(r.created_at)}

@router.get("/finance/refunds")
def refunds(search: str = "", status: str = "", date: str = "", pp=Depends(page_params), db: Session = Depends(get_db)):
    s = select(Refund).order_by(Refund.id.desc())
    q = search.strip()
    if q: s = s.where(or_(id_match(Refund.id, 2000, q), id_match(Refund.order_id, 0, q), Refund.customer.ilike(f"%{q}%")))
    if status: s = s.where(Refund.status == status)
    if d := parse_date(date): s = s.where(on_date(Refund.created_at) == d)
    return paged(db, s, pp, refund_row)

class RDecision(BaseModel):
    status: str = Field(pattern="^(Approved|Rejected)$")

@router.patch("/finance/refunds/{rid}")
def decide_refund(rid: str, body: RDecision, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    n = ref_id(rid, 2000); r = db.get(Refund, n) if n else None
    if not r: raise HTTPException(404, "Refund not found")
    if r.status != "Pending": raise HTTPException(409, "This refund has already been decided")
    r.status = body.status; db.commit()
    return refund_row(r)
