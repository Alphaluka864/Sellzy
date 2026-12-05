from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Date, String, cast, func, or_, select
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import current_user, iso, num, page_params, paged, parse_date, on_date
from ..inventory_reads import inventory_read, inventory_statement
from ..models import Order, OrderItem, Transaction, now
from .catalog import level

router = APIRouter(dependencies=[Depends(current_user)])
ORDER_STATUSES = "Pending|Processing|Shipped|Delivered|Cancelled"

def order_row(o: Order, detail=False):
    r = {"id": f"#{o.id}", "customer": o.customer, "items_count": len(o.items), "total": num(o.total), "payment": o.payment, "status": o.status, "created_at": iso(o.created_at)}
    if detail: r["items"] = [{"name": i.name, "quantity": i.quantity, "price": num(i.price)} for i in o.items]
    return r

@router.get("/orders")
def orders(search: str = "", status: str = "", date: str = "", pp=Depends(page_params), db: Session = Depends(get_db)):
    s = select(Order).order_by(Order.id.desc())
    if search.strip():
        q = search.strip().lstrip("#")
        s = s.where(or_(Order.customer.ilike(f"%{q}%"), cast(Order.id, String).like(f"%{q}%")))
    if status: s = s.where(Order.status == status)
    if d := parse_date(date): s = s.where(on_date(Order.created_at) == d)
    return paged(db, s, pp, order_row)

@router.get("/orders/{oid}")
def order_detail(oid: int, db: Session = Depends(get_db)):
    o = db.get(Order, oid)
    if not o: raise HTTPException(404, "Order not found")
    return order_row(o, detail=True)

class OrderStatus(BaseModel):
    status: str = Field(pattern=f"^({ORDER_STATUSES})$")

@router.patch("/orders/{oid}")
def update_order(oid: int, body: OrderStatus, db: Session = Depends(get_db)):
    o = db.get(Order, oid)
    if not o: raise HTTPException(404, "Order not found")
    o.status = body.status; db.commit()
    return order_row(o, detail=True)

@router.get("/transactions")
def transactions(search: str = "", status: str = "", method: str = "", date: str = "", pp=Depends(page_params), db: Session = Depends(get_db)):
    s = select(Transaction).order_by(Transaction.id.desc())
    if search.strip():
        q = search.strip().lstrip("#")
        s = s.where(or_(Transaction.customer.ilike(f"%{q}%"), cast(Transaction.order_id, String).like(f"%{q}%"), cast(Transaction.id + 90000, String).like(f"%{q.upper().replace('TX-', '')}%")))
    if status: s = s.where(Transaction.status == status)
    if method: s = s.where(Transaction.method == method)
    if d := parse_date(date): s = s.where(on_date(Transaction.created_at) == d)
    return paged(db, s, pp, lambda t: {"id": f"TX-{90000 + t.id}", "order": f"#{t.order_id}", "customer": t.customer, "method": t.method, "amount": num(t.amount), "status": t.status, "created_at": iso(t.created_at)})

@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    live = Order.status != "Cancelled"
    revenue = num(db.scalar(select(func.coalesce(func.sum(Order.total), 0)).where(live)))
    inventory = [inventory_read(result) for result in db.execute(inventory_statement())]
    inventory_status = {
        "verified": 0,
        "missing": 0,
        "quarantined": 0,
        "unreconciled": 0,
    }
    for item in inventory:
        inventory_status[item.inventory_status] += 1
    days = [(now() - timedelta(days=i)).date() for i in range(6, -1, -1)]
    by_day = {d: 0.0 for d in days}
    for o in db.scalars(select(Order).where(live, Order.created_at >= now() - timedelta(days=8))):
        if o.created_at.date() in by_day: by_day[o.created_at.date()] += num(o.total)
    low = sorted(
        (
            item
            for item in inventory
            if item.inventory_status == "verified"
            and level(item.on_hand, item.reserved, item.reorder_level) == "low"
        ),
        key=lambda item: item.on_hand,
    )[:5]
    return {
        "summary": {
            "revenue": revenue,
            "orders": db.scalar(select(func.count(Order.id))) or 0,
            "products": len(inventory),
            "low_stock": sum(
                item.inventory_status == "verified"
                and level(item.on_hand, item.reserved, item.reorder_level) == "low"
                for item in inventory
            ),
            "inventory_status": inventory_status,
        },
        "revenue_series": [{"label": d.strftime("%a"), "revenue": round(v, 2)} for d, v in by_day.items()],
        "recent_orders": [{"id": f"#{o.id}", "customer": o.customer, "total": num(o.total), "status": o.status, "created_at": iso(o.created_at)} for o in db.scalars(select(Order).order_by(Order.id.desc()).limit(5))],
        "low_stock": [
            {
                "id": f"#{item.product.id}",
                "name": item.product.name,
                "quantity": item.on_hand,
                "inventory_status": item.inventory_status,
            }
            for item in low
        ],
    }
