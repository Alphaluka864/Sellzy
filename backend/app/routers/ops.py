import csv, io
from datetime import date, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import Date, cast, desc, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import admin_user, current_user, stock_user, iso, num, page_params, paged, on_date
from ..models import Order, OrderItem, Product, PurchaseOrder, Supplier, User
from .catalog import safe

router = APIRouter(dependencies=[Depends(current_user)])

# ---------- sales reports ----------
def report(db: Session, d1: date, d2: date, group: str):
    if d1 > d2: raise HTTPException(422, "from must be on or before to")
    if (d2 - d1).days > 366: raise HTTPException(422, "Choose a range of at most one year")
    day = on_date(Order.created_at)
    live = (Order.status != "Cancelled", day.between(d1, d2))
    key = {"day": lambda d: d.strftime("%d %b"), "week": lambda d: "Wk " + (d - timedelta(days=d.weekday())).strftime("%d %b"), "month": lambda d: d.strftime("%b %Y")}[group]
    buckets: dict[str, dict] = {}
    d = d1
    while d <= d2:  # zero-filled, chronological
        buckets.setdefault(key(d), {"label": key(d), "revenue": 0.0, "orders": 0}); d += timedelta(days=1)
    for dd, rev, n in db.execute(select(day, func.sum(Order.total), func.count(Order.id)).where(*live).group_by(day)):
        dd = date.fromisoformat(dd) if isinstance(dd, str) else dd
        b = buckets[key(dd)]; b["revenue"] += num(rev); b["orders"] += n
    revenue = sum(b["revenue"] for b in buckets.values()); orders = sum(b["orders"] for b in buckets.values())
    units = db.scalar(select(func.coalesce(func.sum(OrderItem.quantity), 0)).join(Order).where(*live)) or 0
    top = db.execute(select(OrderItem.name, func.sum(OrderItem.quantity), func.sum(OrderItem.quantity * OrderItem.price)).join(Order).where(*live)
                     .group_by(OrderItem.name).order_by(desc(func.sum(OrderItem.quantity * OrderItem.price))).limit(5)).all()
    return {"summary": {"revenue": round(revenue, 2), "orders": orders, "avg_order_value": round(revenue / orders, 2) if orders else 0, "units": int(units)},
            "series": [{**b, "revenue": round(b["revenue"], 2)} for b in buckets.values()],
            "top_products": [{"name": n, "units": int(u), "revenue": num(r)} for n, u, r in top]}

@router.get("/reports/sales", dependencies=[Depends(admin_user)])
def sales(from_: date = Query(alias="from"), to: date = Query(), group_by: str = Query("day", pattern="^(day|week|month)$"), db: Session = Depends(get_db)):
    return report(db, from_, to, group_by)

@router.get("/reports/sales/export", dependencies=[Depends(admin_user)])
def sales_export(from_: date = Query(alias="from"), to: date = Query(), group_by: str = Query("day", pattern="^(day|week|month)$"), db: Session = Depends(get_db)):
    r = report(db, from_, to, group_by)
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["Period", "Revenue", "Orders"]); [w.writerow([x["label"], x["revenue"], x["orders"]]) for x in r["series"]]
    w.writerow([]); w.writerow(["Top product", "Units sold", "Revenue"]); [w.writerow([safe(t["name"]), t["units"], t["revenue"]]) for t in r["top_products"]]
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="sales-report-{from_}-to-{to}.csv"'})

# ---------- suppliers & purchase orders ----------
@router.get("/suppliers")
def suppliers(pp=Depends(page_params), db: Session = Depends(get_db)):
    return paged(db, select(Supplier).order_by(Supplier.name), pp, lambda s: {"id": s.id, "name": s.name})

class NewSupplier(BaseModel):
    name: str = Field(min_length=1, max_length=120)

@router.post("/suppliers", status_code=201)
def add_supplier(body: NewSupplier, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    s = Supplier(name=body.name.strip()); db.add(s)
    try: db.commit()
    except IntegrityError: db.rollback(); raise HTTPException(409, "Supplier already exists")
    return {"id": s.id, "name": s.name}

class POItem(BaseModel):
    product: str
    quantity: int = Field(ge=1, le=100000)

class NewPO(BaseModel):
    supplier: int
    items: list[POItem] = Field(min_length=1, max_length=1)  # the frontend orders one product at a time
    expected_date: date | None = None
    notes: str = Field(default="", max_length=1000)

def po_row(p: PurchaseOrder):
    return {"id": f"PO-{5000 + p.id}", "supplier": p.supplier.name, "product": p.product.name, "quantity": p.quantity, "expected_date": p.expected_date.isoformat() if p.expected_date else None, "status": p.status, "created_at": iso(p.created_at)}

@router.post("/purchase-orders", status_code=201)
def create_po(body: NewPO, user: User = Depends(stock_user), db: Session = Depends(get_db)):
    pid = body.items[0].product.strip().lstrip("#")
    prod = db.get(Product, int(pid)) if pid.isdigit() else None
    sup = db.get(Supplier, body.supplier)
    if not prod: raise HTTPException(422, "Unknown product")
    if not sup: raise HTTPException(422, "Unknown supplier")
    if body.expected_date and body.expected_date < date.today(): raise HTTPException(422, "Expected delivery cannot be in the past")
    po = PurchaseOrder(supplier=sup, product=prod, quantity=body.items[0].quantity, expected_date=body.expected_date, notes=body.notes.strip(), created_by=user.id)
    db.add(po); db.commit()
    return po_row(po)

@router.get("/purchase-orders")
def purchase_orders(pp=Depends(page_params), db: Session = Depends(get_db)):
    return paged(db, select(PurchaseOrder).order_by(PurchaseOrder.id.desc()), pp, po_row)
