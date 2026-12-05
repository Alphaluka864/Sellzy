"""Create tables, the first admin user, and (with --demo) sample data:  python -m app.seed --demo"""
import os, random, secrets, sys
from datetime import timedelta
from sqlalchemy import select
from .config import PROD
from .db import Base, SessionLocal, engine
from . import models as m
from .inventory import provision_initial_stock
from .security import hash_password

def run(demo: bool):
    if demo and PROD:
        raise SystemExit("Refusing to load demo data with APP_ENV=production (it would add fake orders and staff to your live database).")
    if not PROD:
        Base.metadata.create_all(engine)  # production schema comes from `alembic upgrade head`
    if os.environ.get("ADMIN_PASSWORD") and len(os.environ["ADMIN_PASSWORD"]) < 12 and PROD:
        raise SystemExit("ADMIN_PASSWORD must be at least 12 characters in production.")
    db = SessionLocal(); rnd = random.Random(7)
    email = os.environ.get("ADMIN_EMAIL", "admin@sellzy.com").lower()
    if not db.scalar(select(m.User).where(m.User.email == email)):
        if PROD and not os.environ.get("ADMIN_PASSWORD"):
            raise SystemExit("Set ADMIN_PASSWORD (at least 12 characters) to create the first admin user. It is never generated or printed in production.")
        pw = os.environ.get("ADMIN_PASSWORD") or secrets.token_urlsafe(12)
        db.add(m.User(email=email, name="John Smith", role="Seller Admin", password_hash=hash_password(pw)))
        print(f"Admin created: {email} / {pw}" if not os.environ.get("ADMIN_PASSWORD") else f"Admin created: {email}")
    if demo and not db.scalar(select(m.Category.id)):
        cats = [m.Category(name=n) for n in ("Fashion", "Electronics", "Home", "Beauty", "Sports")]
        whs = [m.Warehouse(name=f"#WR-00{i}") for i in (1, 2, 3)]
        db.add_all(cats + whs + [m.Attribute(name="Size", values=["S", "M", "L", "XL"]), m.Attribute(name="Color", values=["Black", "White", "Red"])]); db.flush()
        prods = []
        for i in range(60):
            q = [82, 10, 0, 45, 120][i % 5]
            prods.append(m.Product(name=f"Product {i + 1}", category=cats[i % 5], warehouse=whs[i % 3], price=rnd.choice([20, 40, 65, 99]), quantity=q, reserved=0,
                                   status="Draft" if i % 9 == 0 else "Published", seller="Eleanor Pena", updated_at=m.now() - timedelta(days=i % 20)))
        db.add_all(prods)
        db.flush()
        for product in prods:
            provision_initial_stock(db, product, on_hand=product.quantity)
        db.add_all([m.Review(product=prods[i], reviewer=["Eleanor Pena", "Cody Fisher", "Jane Cooper"][i % 3], rating=(i % 5) + 1, comment="Good quality and fast delivery.", status=["Pending", "Approved", "Rejected"][i % 3]) for i in range(20)])
        for i in range(40):
            items = [m.OrderItem(name=p.name, quantity=rnd.randint(1, 3), price=p.price) for p in rnd.sample(prods, rnd.randint(1, 3))]
            o = m.Order(id=50100 + i, customer=["Eleanor Pena", "Cody Fisher", "Jane Cooper"][i % 3], payment="Paid" if i % 2 else "Unpaid", status=["Pending", "Processing", "Shipped", "Delivered", "Cancelled"][i % 5],
                        total=sum(x.quantity * x.price for x in items), items=items, created_at=m.now() - timedelta(days=i // 2))
            db.add(o); db.flush()
            db.add(m.Transaction(order_id=o.id, customer=o.customer, method=["Card", "Mobile Money", "Bank Transfer"][i % 3], amount=o.total, status=["Completed", "Pending", "Failed"][i % 3], created_at=o.created_at))
        for i, (n, sub, body) in enumerate([("Eleanor Pena", "Shipment status", "Can you confirm when my order ships?"), ("Cody Fisher", "Refund question", "I have not received my refund yet."), ("Jane Cooper", "Availability", "Is this item coming back in stock?")]):
            db.add(m.Conversation(name=n, subject=sub, unread=i < 2, messages=[m.ConvMessage(sender="them", body=body)]))
        db.add_all([m.Notification(title="Stock is running low", body="Product 2 has 10 pcs left"), m.Notification(title="New review awaiting approval", body="Product 3 received a review")])
    if demo and not db.scalar(select(m.Supplier.id)):
        from decimal import Decimal
        orders = db.scalars(select(m.Order).where(m.Order.status != "Cancelled")).all()
        db.add_all([m.Earning(order_id=o.id, gross=o.total, fee=(o.total * Decimal("0.10")).quantize(Decimal("0.01")), status="Available" if i % 3 else "Pending", created_at=o.created_at) for i, o in enumerate(orders)])
        db.add_all([m.Refund(order_id=o.id, customer=o.customer, amount=o.total, reason=["Item damaged", "Wrong item sent", "Changed mind"][i % 3], status=["Pending", "Approved", "Rejected"][i % 3]) for i, o in enumerate(orders[:12])])
        db.add_all([m.Withdraw(amount=100 + i * 25, method=["Bank Transfer", "Mobile Money"][i % 2], account=f"****{1000 + i}", status=["Paid", "Rejected", "Paid", "Cancelled"][i % 4]) for i in range(8)])
        db.add_all([m.Coupon(code=f"SAVE{10 + i}", type="Fixed" if i % 2 else "Percentage", value=5 + i if i % 2 else 10 + i, min_order=50, used=i * 3, usage_limit=None if i % 3 == 0 else 100, expires_at=m.now().date() + timedelta(days=90), active=i % 4 != 3) for i in range(8)])
        db.add_all([m.Supplier(name="Acme Supplies"), m.Supplier(name="Global Wholesale")])
        for i, (n, r) in enumerate([("Cody Fisher", "Manager"), ("Jane Cooper", "Support"), ("Wade Warren", "Inventory Clerk")]):
            db.add(m.User(email=f"{n.split()[0].lower()}@sellzy.com", name=n, role=r, password_hash=hash_password(secrets.token_urlsafe(16)), active=i != 2))
    db.commit(); db.close()

if __name__ == "__main__":
    run("--demo" in sys.argv)
