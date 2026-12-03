import re
from datetime import date
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import admin_user, current_user, iso, num, page_params, paged
from ..models import Coupon, User
from ..security import hash_password

router = APIRouter(dependencies=[Depends(current_user)])
STAFF_ROLES = "Manager|Support|Inventory Clerk"

# ---------- staff ----------
def staff_row(u: User): return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "active": u.active, "last_login": iso(u.last_login)}

@router.get("/staff")
def staff(search: str = "", role: str = "", status: str = "", _=Depends(admin_user), pp=Depends(page_params), db: Session = Depends(get_db)):
    s = select(User).order_by(User.id.desc())
    if search.strip(): s = s.where(or_(User.name.ilike(f"%{search.strip()}%"), User.email.ilike(f"%{search.strip()}%")))
    if role: s = s.where(User.role == role)
    if status: s = s.where(User.active == (status == "Active"))
    return paged(db, s, pp, staff_row)

class NewStaff(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    role: str = Field(pattern=f"^({STAFF_ROLES})$")
    password: str = Field(min_length=10, max_length=128)

@router.post("/staff", status_code=201)
def add_staff(body: NewStaff, me: User = Depends(admin_user), db: Session = Depends(get_db)):
    if body.role == "Manager" and me.role != "Seller Admin": raise HTTPException(403, "Only the Seller Admin can add managers")
    u = User(name=body.name.strip(), email=body.email.strip().lower(), role=body.role, password_hash=hash_password(body.password)); db.add(u)
    try: db.commit()
    except IntegrityError: db.rollback(); raise HTTPException(409, "A staff user with this email already exists")
    return staff_row(u)

class Active(BaseModel):
    active: bool

@router.patch("/staff/{uid}")
def set_staff_active(uid: int, body: Active, me: User = Depends(admin_user), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u: raise HTTPException(404, "Staff user not found")
    if u.id == me.id or u.role == "Seller Admin": raise HTTPException(409, "This account cannot be deactivated")
    if u.role == "Manager" and me.role != "Seller Admin": raise HTTPException(403, "Only the Seller Admin can change a manager")
    u.active = body.active; db.commit()
    return staff_row(u)

# ---------- coupons ----------
def coupon_row(c: Coupon):
    return {"id": c.id, "code": c.code, "type": c.type, "value": num(c.value), "min_order": num(c.min_order), "used": c.used, "usage_limit": c.usage_limit,
            "expires_at": c.expires_at.isoformat() if c.expires_at else None, "active": c.active}

@router.get("/coupons")
def coupons(search: str = "", status: str = "", pp=Depends(page_params), db: Session = Depends(get_db)):
    s = select(Coupon).order_by(Coupon.id.desc())
    if search.strip(): s = s.where(Coupon.code.ilike(f"%{search.strip()}%"))
    if status: s = s.where(Coupon.active == (status == "Active"))
    return paged(db, s, pp, coupon_row)

class NewCoupon(BaseModel):
    code: str = Field(min_length=1, max_length=32, pattern="^[A-Za-z0-9]+$")
    type: str = Field(pattern="^(Percentage|Fixed)$")
    value: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    min_order: Decimal = Field(default=Decimal(0), ge=0, max_digits=12, decimal_places=2)
    usage_limit: int | None = Field(default=None, ge=1)
    expires_at: date | None = None

    @model_validator(mode="after")
    def check(self):
        if self.type == "Percentage" and self.value > 100: raise ValueError("A percentage discount cannot exceed 100")
        return self

@router.post("/coupons", status_code=201)
def create_coupon(body: NewCoupon, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    c = Coupon(code=body.code.upper(), type=body.type, value=body.value, min_order=body.min_order, usage_limit=body.usage_limit, expires_at=body.expires_at); db.add(c)
    try: db.commit()
    except IntegrityError: db.rollback(); raise HTTPException(409, "A coupon with this code already exists")
    return coupon_row(c)

@router.patch("/coupons/{cid}")
def toggle_coupon(cid: int, body: Active, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    c = db.get(Coupon, cid)
    if not c: raise HTTPException(404, "Coupon not found")
    c.active = body.active; db.commit()
    return coupon_row(c)

@router.delete("/coupons/{cid}", status_code=204)
def delete_coupon(cid: int, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    c = db.get(Coupon, cid)
    if not c: raise HTTPException(404, "Coupon not found")
    db.delete(c); db.commit()
