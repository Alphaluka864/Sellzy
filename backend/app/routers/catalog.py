import csv, io
from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, field_validator
from sqlalchemy import cast, Date, String, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import current_user, stock_user, support_user, iso, num, page_params, paged, parse_date, on_date
from ..inventory import (
    InventoryAdjustmentError,
    InventoryStockAlreadyExists,
    adjust_stock,
    provision_initial_stock,
)
from ..inventory_reads import inventory_read, inventory_statement
from ..models import Attribute, Category, Notification, Product, Review, User, Warehouse

router = APIRouter(dependencies=[Depends(current_user)])

# ---------- products & stock ----------
def level(on_hand: int | None, reserved: int | None, reorder_level: int | None) -> str:
    if on_hand is None or reserved is None or reorder_level is None:
        return "unavailable"
    available = on_hand - reserved
    return "out" if available <= 0 else "low" if available <= reorder_level else "available"


def row(result):
    inventory = inventory_read(result)
    product = inventory.product
    return {
        "id": f"#{product.id}",
        "name": product.name,
        "image": product.image,
        "category": inventory.category_name,
        "price": num(product.price),
        "quantity": inventory.on_hand,
        "stock_level": level(inventory.on_hand, inventory.reserved, inventory.reorder_level),
        "inventory_status": inventory.inventory_status,
        "warehouse": inventory.warehouse_name,
        "seller": product.seller,
        "updated_at": iso(inventory.updated_at),
        "status": product.status,
    }

def product_stmt(search="", category="", status="", stock_range="", date_=""):
    s = inventory_statement()
    if search: s = s.where(or_(Product.name.ilike(f"%{search}%"), cast(Product.id, String).ilike(f"%{search.lstrip('#')}%")))
    if category: s = s.where(Category.name == category)
    if status: s = s.where(Product.status == status)
    q = s.selected_columns.on_hand
    ranges = {"0": q == 0, "1-20": q.between(1, 20), "21-100": q.between(21, 100), "101+": q > 100}
    if stock_range:
        if stock_range not in ranges: raise HTTPException(422, "invalid stock_range")
        s = s.where(s.selected_columns.inventory_status == "verified", ranges[stock_range])
    if d := parse_date(date_): s = s.where(on_date(s.selected_columns.updated_at) == d)
    return s.order_by(Product.id.desc())

def paged_inventory(db: Session, stmt, pp):
    page, size = pp
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    records = db.execute(stmt.offset((page - 1) * size).limit(size)).all()
    return {
        "items": [row(record) for record in records],
        "total": total,
        "pages": max(1, (total + size - 1) // size),
    }

def filters(search: str = "", category: str = "", status: str = "", stock_range: str = "", date: str = ""):
    return dict(search=search.strip(), category=category, status=status, stock_range=stock_range, date_=date)

@router.get("/products/stock/summary")
def stock_summary(db: Session = Depends(get_db)):
    summary = {
        "total": 0,
        "in_stock": 0,
        "low_stock": 0,
        "out_of_stock": 0,
        "verified": 0,
        "missing": 0,
        "quarantined": 0,
        "unreconciled": 0,
    }
    for result in db.execute(inventory_statement()):
        inventory = inventory_read(result)
        summary["total"] += 1
        if inventory.inventory_status != "verified":
            summary[inventory.inventory_status] += 1
            continue
        summary["verified"] += 1
        summary[{
            "available": "in_stock",
            "low": "low_stock",
            "out": "out_of_stock",
        }[level(inventory.on_hand, inventory.reserved, inventory.reorder_level)]] += 1
    return summary

def safe(v):
    # spreadsheet formula injection: a cell starting with = + - @ would be run as a formula when opened in Excel
    return "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@") else v

@router.get("/products/stock/export")
def stock_export(f: dict = Depends(filters), db: Session = Depends(get_db)):
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["ID", "Product", "Category", "Price", "Quantity", "Stock level", "Warehouse", "Seller", "Last updated", "Status", "Inventory status"])
    for result in db.execute(product_stmt(**f)):
        r = row(result)
        w.writerow([r["id"], safe(r["name"]), safe(r["category"]), r["price"], r["quantity"], r["stock_level"], safe(r["warehouse"]), safe(r["seller"]), r["updated_at"], r["status"], r["inventory_status"]])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="stock-products.csv"'})

@router.get("/products/stock")
@router.get("/products")
def list_products(f: dict = Depends(filters), pp=Depends(page_params), db: Session = Depends(get_db)):
    return paged_inventory(db, product_stmt(**f), pp)

class NewStock(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    category: str
    price: float = Field(ge=0)
    quantity: StrictInt = Field(ge=0)
    warehouse: str = Field(min_length=1, max_length=40)
    status: str = Field(pattern="^(Published|Draft)$")

@router.post("/products/stock", status_code=201)
def add_stock(body: NewStock, user: User = Depends(stock_user), db: Session = Depends(get_db)):
    cat = db.scalar(select(Category).where(Category.name == body.category))
    if not cat: raise HTTPException(422, "Unknown category")
    wh = db.scalar(select(Warehouse).where(Warehouse.name == body.warehouse)) or Warehouse(name=body.warehouse)
    p = Product(name=body.name.strip(), category=cat, warehouse=wh, price=body.price, quantity=body.quantity, status=body.status, seller=user.name)
    db.add(p)
    try:
        db.flush()
        provision_initial_stock(db, p, on_hand=body.quantity)
        db.commit()
    except InventoryStockAlreadyExists as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Product or warehouse stock could not be created") from exc
    db.refresh(p)
    result = db.execute(product_stmt().where(Product.id == p.id)).one()
    return row(result)

# ---------- reviews ----------
def review_row(r: Review):
    return {"id": r.id, "product": r.product.name, "reviewer": r.reviewer, "rating": r.rating, "comment": r.comment, "created_at": iso(r.created_at), "status": r.status}

@router.get("/products/reviews")
def reviews(search: str = "", status: str = "", rating: int | None = Query(None, ge=1, le=5), pp=Depends(page_params), db: Session = Depends(get_db)):
    s = select(Review).join(Product)
    if search: s = s.where(or_(Product.name.ilike(f"%{search}%"), Review.reviewer.ilike(f"%{search}%")))
    if status: s = s.where(Review.status == status)
    if rating: s = s.where(Review.rating == rating)
    return paged(db, s.order_by(Review.id.desc()), pp, review_row)

class Decision(BaseModel):
    status: str = Field(pattern="^(Pending|Approved|Rejected)$")

@router.patch("/products/reviews/{rid}")
def decide_review(rid: int, body: Decision, _=Depends(support_user), db: Session = Depends(get_db)):
    r = db.get(Review, rid)
    if not r: raise HTTPException(404, "Review not found")
    r.status = body.status; db.commit()
    return review_row(r)

@router.get("/products/{pid}")
def product_detail(pid: int, db: Session = Depends(get_db)):
    result = db.execute(product_stmt().where(Product.id == pid)).one_or_none()
    if not result: raise HTTPException(404, "Product not found")
    return row(result)

# ---------- categories & attributes ----------
@router.get("/categories")
def categories(search: str = "", pp=Depends(page_params), db: Session = Depends(get_db)):
    s = select(Category, func.count(Product.id)).outerjoin(Product).group_by(Category.id).order_by(Category.name)
    if search: s = s.where(Category.name.ilike(f"%{search}%"))
    page, size = pp
    total = db.scalar(select(func.count()).select_from(select(Category.id).where(Category.name.ilike(f"%{search}%")).subquery()))
    items = [{"id": c.id, "name": c.name, "products_count": n, "status": c.status} for c, n in db.execute(s.offset((page - 1) * size).limit(size))]
    return {"items": items, "total": total, "pages": max(1, -(-total // size))}

class Named(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    values: list[str] = []

@router.post("/categories", status_code=201)
def add_category(body: Named, _=Depends(stock_user), db: Session = Depends(get_db)):
    c = Category(name=body.name.strip()); db.add(c)
    try: db.commit()
    except IntegrityError: db.rollback(); raise HTTPException(409, "Category already exists")
    return {"id": c.id, "name": c.name, "products_count": 0, "status": c.status}

@router.delete("/categories/{cid}", status_code=204)
def delete_category(cid: int, _=Depends(stock_user), db: Session = Depends(get_db)):
    c = db.get(Category, cid)
    if not c: raise HTTPException(404, "Category not found")
    if db.scalar(select(func.count(Product.id)).where(Product.category_id == cid)): raise HTTPException(409, "Move or delete this category's products first")
    db.delete(c); db.commit()

def attr_row(a: Attribute): return {"id": a.id, "name": a.name, "values": a.values}

@router.get("/attributes")
def attributes(search: str = "", pp=Depends(page_params), db: Session = Depends(get_db)):
    s = select(Attribute).order_by(Attribute.name)
    if search: s = s.where(Attribute.name.ilike(f"%{search}%"))
    return paged(db, s, pp, attr_row)

@router.post("/attributes", status_code=201)
def add_attribute(body: Named, _=Depends(stock_user), db: Session = Depends(get_db)):
    a = Attribute(name=body.name.strip(), values=[v.strip() for v in body.values if v.strip()]); db.add(a)
    try: db.commit()
    except IntegrityError: db.rollback(); raise HTTPException(409, "Attribute already exists")
    return attr_row(a)

@router.delete("/attributes/{aid}", status_code=204)
def delete_attribute(aid: int, _=Depends(stock_user), db: Session = Depends(get_db)):
    a = db.get(Attribute, aid)
    if not a: raise HTTPException(404, "Attribute not found")
    db.delete(a); db.commit()

# ---------- inventory ----------
def inv_row(result):
    inventory = inventory_read(result)
    product = inventory.product
    available = (
        inventory.on_hand - inventory.reserved
        if inventory.inventory_status == "verified"
        else None
    )
    return {
        "id": product.id,
        "product": product.name,
        "sku": f"SKU-{product.id:05d}",
        "warehouse": inventory.warehouse_name,
        "on_hand": inventory.on_hand,
        "reserved": inventory.reserved,
        "available": available,
        "reorder_level": inventory.reorder_level,
        "inventory_status": inventory.inventory_status,
    }

@router.get("/inventory")
def inventory(search: str = "", warehouse: str = "", pp=Depends(page_params), db: Session = Depends(get_db)):
    s = inventory_statement().order_by(Product.id.desc())
    if search: s = s.where(Product.name.ilike(f"%{search}%"))
    if warehouse: s = s.where(Warehouse.name == warehouse)
    page, size = pp
    total = db.scalar(select(func.count()).select_from(s.order_by(None).subquery())) or 0
    records = db.execute(s.offset((page - 1) * size).limit(size)).all()
    return {
        "items": [inv_row(record) for record in records],
        "total": total,
        "pages": max(1, (total + size - 1) // size),
    }

class Adjust(BaseModel):
    on_hand: int = Field(ge=0)

@router.patch("/inventory/{pid}")
def adjust(pid: int, body: Adjust, _=Depends(stock_user), db: Session = Depends(get_db)):
    p = db.get(Product, pid)
    if not p: raise HTTPException(404, "Product not found")
    raise HTTPException(
        409,
        "Legacy absolute quantity updates are disabled. Use POST "
        f"/api/inventory/{pid}/adjustments with a warehouse_id, quantity_delta, reason, "
        "and Idempotency-Key header. The server calculates the request identity.",
    )


class StockAdjustment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    warehouse_id: StrictInt = Field(gt=0)
    quantity_delta: StrictInt = Field(ne=0)
    reason: StrictStr = Field(min_length=3, max_length=255)

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("reason must contain at least 3 non-whitespace characters")
        return value


def adjustment_row(movement):
    return {
        "id": movement.id,
        "idempotency_key": movement.idempotency_key,
        "payload_hash": movement.payload_hash,
        "product_id": movement.product_id,
        "warehouse_id": movement.warehouse_id,
        "quantity_delta": movement.quantity_delta,
        "movement_type": movement.movement_type,
        "reason": movement.reason,
        "actor_id": movement.actor_id,
        "actor_role": movement.actor_role,
        "created_at": iso(movement.created_at),
    }


@router.post("/inventory/{pid}/adjustments")
def create_adjustment(
    body: StockAdjustment,
    pid: int = Path(gt=0),
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=64),
    actor: User = Depends(stock_user),
    db: Session = Depends(get_db),
):
    try:
        movement = adjust_stock(
            db,
            product_id=pid,
            warehouse_id=body.warehouse_id,
            quantity_delta=body.quantity_delta,
            reason=body.reason,
            idempotency_key=idempotency_key,
            actor=actor,
        )
    except InventoryAdjustmentError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc
    return adjustment_row(movement)

@router.get("/warehouses")
def warehouses(db: Session = Depends(get_db)):
    return [{"id": w.id, "name": w.name} for w in db.scalars(select(Warehouse).order_by(Warehouse.name))]
