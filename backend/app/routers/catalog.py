import csv, io
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import cast, Date, String, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import current_user, stock_user, support_user, iso, num, page_params, paged, parse_date, on_date
from ..models import Attribute, Category, Notification, Product, Review, User, Warehouse

router = APIRouter(dependencies=[Depends(current_user)])

# ---------- products & stock ----------
def level(p: Product) -> str:
    avail = p.quantity - p.reserved
    return "out" if avail <= 0 else "low" if avail <= p.reorder_level else "available"

def row(p: Product):
    return {"id": f"#{p.id}", "name": p.name, "image": p.image, "category": p.category.name, "price": num(p.price), "quantity": p.quantity,
            "stock_level": level(p), "warehouse": p.warehouse.name, "seller": p.seller, "updated_at": iso(p.updated_at), "status": p.status}

def product_stmt(search="", category="", status="", stock_range="", date_=""):
    s = select(Product).join(Category).join(Warehouse)
    if search: s = s.where(or_(Product.name.ilike(f"%{search}%"), cast(Product.id, String).ilike(f"%{search.lstrip('#')}%")))
    if category: s = s.where(Category.name == category)
    if status: s = s.where(Product.status == status)
    q = Product.quantity
    ranges = {"0": q == 0, "1-20": q.between(1, 20), "21-100": q.between(21, 100), "101+": q > 100}
    if stock_range:
        if stock_range not in ranges: raise HTTPException(422, "invalid stock_range")
        s = s.where(ranges[stock_range])
    if d := parse_date(date_): s = s.where(on_date(Product.updated_at) == d)
    return s.order_by(Product.id.desc())

def filters(search: str = "", category: str = "", status: str = "", stock_range: str = "", date: str = ""):
    return dict(search=search.strip(), category=category, status=status, stock_range=stock_range, date_=date)

@router.get("/products/stock/summary")
def stock_summary(db: Session = Depends(get_db)):
    rows = db.execute(select(Product.quantity, Product.reserved, Product.reorder_level)).all()
    lv = [("out" if q - r <= 0 else "low" if q - r <= ro else "available") for q, r, ro in rows]
    return {"total": len(rows), "in_stock": lv.count("available"), "low_stock": lv.count("low"), "out_of_stock": lv.count("out")}

def safe(v):
    # spreadsheet formula injection: a cell starting with = + - @ would be run as a formula when opened in Excel
    return "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@") else v

@router.get("/products/stock/export")
def stock_export(f: dict = Depends(filters), db: Session = Depends(get_db)):
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["ID", "Product", "Category", "Price", "Quantity", "Stock level", "Warehouse", "Seller", "Last updated", "Status"])
    for p in db.scalars(product_stmt(**f)):
        r = row(p)
        w.writerow([r["id"], safe(r["name"]), safe(r["category"]), r["price"], r["quantity"], r["stock_level"], safe(r["warehouse"]), safe(r["seller"]), r["updated_at"], r["status"]])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="stock-products.csv"'})

@router.get("/products/stock")
@router.get("/products")
def list_products(f: dict = Depends(filters), pp=Depends(page_params), db: Session = Depends(get_db)):
    return paged(db, product_stmt(**f), pp, row)

class NewStock(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    category: str
    price: float = Field(ge=0)
    quantity: int = Field(ge=0)
    warehouse: str = Field(min_length=1, max_length=40)
    status: str = Field(pattern="^(Published|Draft)$")

@router.post("/products/stock", status_code=201)
def add_stock(body: NewStock, user: User = Depends(stock_user), db: Session = Depends(get_db)):
    cat = db.scalar(select(Category).where(Category.name == body.category))
    if not cat: raise HTTPException(422, "Unknown category")
    wh = db.scalar(select(Warehouse).where(Warehouse.name == body.warehouse)) or Warehouse(name=body.warehouse)
    p = Product(name=body.name.strip(), category=cat, warehouse=wh, price=body.price, quantity=body.quantity, status=body.status, seller=user.name)
    db.add(p); db.commit(); db.refresh(p)
    return row(p)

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
    p = db.get(Product, pid)
    if not p: raise HTTPException(404, "Product not found")
    return row(p)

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
def inv_row(p: Product):
    return {"id": p.id, "product": p.name, "sku": f"SKU-{p.id:05d}", "warehouse": p.warehouse.name, "on_hand": p.quantity, "reserved": p.reserved, "reorder_level": p.reorder_level}

@router.get("/inventory")
def inventory(search: str = "", warehouse: str = "", pp=Depends(page_params), db: Session = Depends(get_db)):
    s = select(Product).join(Warehouse).order_by(Product.id.desc())
    if search: s = s.where(Product.name.ilike(f"%{search}%"))
    if warehouse: s = s.where(Warehouse.name == warehouse)
    return paged(db, s, pp, inv_row)

class Adjust(BaseModel):
    on_hand: int = Field(ge=0)

@router.patch("/inventory/{pid}")
def adjust(pid: int, body: Adjust, _=Depends(stock_user), db: Session = Depends(get_db)):
    p = db.get(Product, pid)
    if not p: raise HTTPException(404, "Product not found")
    if body.on_hand < p.reserved: raise HTTPException(422, "On-hand cannot be below the reserved quantity")
    before = level(p); p.quantity = body.on_hand
    if level(p) != "available" and level(p) != before:
        db.add(Notification(title="Out of stock" if level(p) == "out" else "Stock is running low", body=f"{p.name} has {p.quantity} pcs left"))
    db.commit()
    return inv_row(p)

@router.get("/warehouses")
def warehouses(db: Session = Depends(get_db)):
    return [{"id": w.id, "name": w.name} for w in db.scalars(select(Warehouse).order_by(Warehouse.name))]
