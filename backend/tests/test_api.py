import os, tempfile
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tempfile.mkdtemp()}/t.db"
os.environ["ADMIN_PASSWORD"] = "test-password-123"
_static = tempfile.mkdtemp(); os.makedirs(f"{_static}/assets")
open(f"{_static}/index.html", "w").write("<html>spa</html>"); open(f"{_static}/assets/app.js", "w").write("console.log(1)")
os.environ["STATIC_DIR"] = _static
from fastapi.testclient import TestClient
from app import seed
from app.db import SessionLocal
from app.main import app
from app.models import Product, StockMovement
from sqlalchemy import func, select

seed.run(demo=True)
c = TestClient(app)

PW = "test-password-123"

def auth():
    r = c.post("/api/token", json={"username": "admin@sellzy.com", "email": "admin@sellzy.com", "password": PW})
    assert r.status_code == 200 and "access" in r.json()
    return {"Authorization": f"Bearer {r.json()['access']}"}, r.json()

def test_auth_required_and_login():
    assert c.get("/api/products/stock").status_code == 401
    assert c.post("/api/token", json={"email": "admin@sellzy.com", "password": "wrong"}).status_code == 401
    h, _ = auth()
    assert c.get("/api/users/me", headers=h).json()["role"] == "Seller Admin"
    assert c.get("/api/users/me", headers={"Authorization": "Bearer not.a.token"}).status_code == 401

def today():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).date()

def test_date_filters_actually_match():
    h, _ = auth()
    t = today().isoformat()
    assert c.get(f"/api/products/stock?date={t}", headers=h).json()["total"] >= 1
    assert c.get(f"/api/orders?date={t}", headers=h).json()["total"] >= 1
    assert c.get("/api/products/stock?date=1999-01-01", headers=h).json()["total"] == 0
    assert c.get(f"/api/finance/earnings?date={t}", headers=h).json()["total"] >= 1

def test_stock_shapes_and_filters():
    h, _ = auth()
    s = c.get("/api/products/stock/summary", headers=h).json()
    assert s["total"] == 60
    assert s["in_stock"] + s["low_stock"] + s["out_of_stock"] == 60
    assert s["verified"] == 60 and s["missing"] == 0
    p = c.get("/api/products/stock?page=1&page_size=10", headers=h).json()
    assert len(p["items"]) == 10 and p["total"] == 60 and p["pages"] == 6
    assert {"id", "name", "category", "price", "quantity", "stock_level", "warehouse", "seller", "updated_at", "status"} <= set(p["items"][0])
    zero_stock = c.get("/api/products/stock?stock_range=0&page_size=100", headers=h).json()
    assert zero_stock["total"] == 12
    assert all(item["stock_level"] == "out" for item in zero_stock["items"])
    assert c.get("/api/products/stock?date=nope", headers=h).status_code == 422
    assert c.get("/api/products?status=Draft&page_size=100", headers=h).json()["total"] == 7
    assert c.get("/api/products/stock/export", headers=h).text.startswith("ID,Product")

def test_create_view_adjust():
    h, _ = auth()
    r = c.post("/api/products/stock", headers=h, json={"name": "New Thing", "category": "Fashion", "price": 12.5, "quantity": 3, "warehouse": "#WR-009", "status": "Published"})
    assert r.status_code == 201 and r.json()["stock_level"] == "low"
    assert r.json()["inventory_status"] == "verified" and r.json()["quantity"] == 3
    assert r.json()["name"] == "New Thing"
    pid = r.json()["id"].lstrip("#")
    assert c.get(f"/api/products/{pid}", headers=h).json()["name"] == "New Thing"
    assert c.post("/api/products/stock", headers=h, json={"name": "x", "category": "Nope", "price": 1, "quantity": 1, "warehouse": "w", "status": "Published"}).status_code == 422
    db = SessionLocal()
    before = db.scalar(select(func.count(StockMovement.id)))
    legacy_update = c.patch(f"/api/inventory/{pid}", headers=h, json={"on_hand": 0})
    assert legacy_update.status_code == 409
    assert "Use POST" in legacy_update.json()["detail"]
    assert c.get(f"/api/products/{pid}", headers=h).json()["quantity"] == 3
    assert db.get(Product, int(pid)).quantity == 3
    assert db.scalar(select(func.count(StockMovement.id))) == before
    db.close()
    assert "#WR-009" in [w["name"] for w in c.get("/api/warehouses", headers=h).json()]

def test_catalog_orders_comms():
    h, _ = auth()
    assert c.post("/api/categories", headers=h, json={"name": "Fashion"}).status_code == 409
    assert c.get("/api/categories?page_size=100", headers=h).json()["total"] >= 5
    assert c.post("/api/attributes", headers=h, json={"name": "Material", "values": ["Cotton", " "]}).json()["values"] == ["Cotton"]
    rv = c.get("/api/products/reviews?status=Pending", headers=h).json()["items"][0]
    assert c.patch(f"/api/products/reviews/{rv['id']}", headers=h, json={"status": "Approved"}).json()["status"] == "Approved"
    o = c.get("/api/orders?page_size=5", headers=h).json()["items"][0]
    oid = o["id"].lstrip("#")
    assert c.get(f"/api/orders/{oid}", headers=h).json()["items"]
    assert c.patch(f"/api/orders/{oid}", headers=h, json={"status": "Shipped"}).json()["status"] == "Shipped"
    assert c.patch(f"/api/orders/{oid}", headers=h, json={"status": "Bogus"}).status_code == 422
    assert c.get("/api/transactions?method=Card", headers=h).json()["total"] > 0
    dash = c.get("/api/dashboard", headers=h).json()
    assert len(dash["revenue_series"]) == 7 and len(dash["recent_orders"]) == 5
    feed = c.get("/api/messages", headers=h).json(); assert feed["unread"] == 2
    cid = feed["items"][0]["id"]
    assert len(c.get(f"/api/inbox/conversations/{cid}", headers=h).json()["messages"]) == 1
    assert c.get("/api/messages", headers=h).json()["unread"] == 1
    assert c.post(f"/api/inbox/conversations/{cid}/messages", headers=h, json={"body": "On its way"}).status_code == 201
    assert c.get("/api/notifications", headers=h).json()["unread"] >= 2
    c.post("/api/notifications/read-all", headers=h)
    assert c.get("/api/notifications", headers=h).json()["unread"] == 0

# ---------------- part 2 ----------------
def test_finance_flow():
    h, _ = auth()
    b = c.get("/api/finance/earnings/summary", headers=h).json()
    assert b["total"] > 0 and b["available"] > 0 and b["pending"] > 0 and b["withdrawn"] > 0
    e = c.get("/api/finance/earnings?page_size=3", headers=h).json()
    assert e["items"][0]["net"] == round(e["items"][0]["gross"] - e["items"][0]["fee"], 2)
    too_much = {"amount": b["available"] + 1, "method": "Bank Transfer", "account": "1234567890"}
    assert c.post("/api/finance/withdraws", headers=h, json=too_much).status_code == 422
    ok = c.post("/api/finance/withdraws", headers=h, json={"amount": 50, "method": "Bank Transfer", "account": "1234 5678 90"})
    assert ok.status_code == 201 and ok.json()["account"] == "****7890" and "1234567890" not in ok.text
    assert c.get("/api/finance/earnings/summary", headers=h).json()["available"] == round(b["available"] - 50, 2)
    wid = ok.json()["id"]
    assert c.patch(f"/api/finance/withdraws/{wid}", headers=h, json={"status": "Paid"}).status_code == 422  # sellers may only cancel
    assert c.patch(f"/api/finance/withdraws/{wid}", headers=h, json={"status": "Cancelled"}).json()["status"] == "Cancelled"
    assert c.patch(f"/api/finance/withdraws/{wid}", headers=h, json={"status": "Cancelled"}).status_code == 409
    assert c.get("/api/finance/earnings/summary", headers=h).json()["available"] == b["available"]
    assert c.get("/api/finance/withdraws?status=Paid", headers=h).json()["total"] > 0
    r = c.get("/api/finance/refunds?status=Pending", headers=h).json()["items"][0]
    rid = r["id"]
    assert c.patch(f"/api/finance/refunds/{rid}", headers=h, json={"status": "Approved"}).json()["status"] == "Approved"
    assert c.patch(f"/api/finance/refunds/{rid}", headers=h, json={"status": "Rejected"}).status_code == 409

def test_staff_and_permissions():
    h, _ = auth()
    new = {"name": "Sam Lee", "email": "Sam@Sellzy.com", "role": "Support", "password": "longenough1"}
    r = c.post("/api/staff", headers=h, json=new); assert r.status_code == 201 and r.json()["email"] == "sam@sellzy.com"
    assert c.post("/api/staff", headers=h, json=new).status_code == 409
    assert c.post("/api/staff", headers=h, json={**new, "email": "b@x.com", "password": "short"}).status_code == 422
    assert c.post("/api/staff", headers=h, json={**new, "email": "b@x.com", "role": "Seller Admin"}).status_code == 422
    me = c.get("/api/users/me", headers=h).json()
    assert c.patch(f"/api/staff/{me['id']}", headers=h, json={"active": False}).status_code == 409
    assert c.patch(f"/api/staff/{r.json()['id']}", headers=h, json={"active": False}).json()["active"] is False
    login = c.post("/api/token", json={"email": "sam@sellzy.com", "password": "longenough1"})
    assert login.status_code == 401  # deactivated users cannot sign in
    c.patch(f"/api/staff/{r.json()['id']}", headers=h, json={"active": True})
    sh = {"Authorization": "Bearer " + c.post("/api/token", json={"email": "sam@sellzy.com", "password": "longenough1"}).json()["access"]}
    assert c.get("/api/staff", headers=sh).status_code == 403  # Support cannot list staff
    assert c.post("/api/coupons", headers=sh, json={"code": "NOPE", "type": "Fixed", "value": 5}).status_code == 403
    assert c.post("/api/finance/withdraws", headers=sh, json={"amount": 1, "method": "Bank Transfer", "account": "1234567890"}).status_code == 403

def test_coupons_reports_purchasing():
    h, _ = auth()
    assert c.post("/api/coupons", headers=h, json={"code": "big", "type": "Percentage", "value": 150}).status_code == 422
    r = c.post("/api/coupons", headers=h, json={"code": "welcome10", "type": "Percentage", "value": 10, "usage_limit": None, "expires_at": None}); assert r.status_code == 201 and r.json()["code"] == "WELCOME10"
    assert c.post("/api/coupons", headers=h, json={"code": "WELCOME10", "type": "Fixed", "value": 5}).status_code == 409
    assert c.patch(f"/api/coupons/{r.json()['id']}", headers=h, json={"active": False}).json()["active"] is False
    assert c.delete(f"/api/coupons/{r.json()['id']}", headers=h).status_code == 204
    from datetime import timedelta
    t = today(); f = t - timedelta(days=29)
    q = f"from={f}&to={t}&group_by=day"
    rep = c.get(f"/api/reports/sales?{q}", headers=h).json()
    assert len(rep["series"]) == 30 and rep["summary"]["orders"] == sum(s["orders"] for s in rep["series"]) and 0 < len(rep["top_products"]) <= 5
    assert abs(rep["summary"]["revenue"] - sum(s["revenue"] for s in rep["series"])) < 0.05
    assert len(c.get(f"/api/reports/sales?from={f}&to={t}&group_by=month", headers=h).json()["series"]) in (1, 2)
    assert c.get(f"/api/reports/sales?from={t}&to={f}", headers=h).status_code == 422
    assert c.get(f"/api/reports/sales/export?{q}", headers=h).text.startswith("Period,Revenue")
    sup = c.get("/api/suppliers", headers=h).json()["items"][0]
    po = {"supplier": str(sup["id"]), "items": [{"product": "#5", "quantity": 20}], "expected_date": None, "notes": "rush"}
    assert c.post("/api/purchase-orders", headers=h, json=po).status_code == 201
    assert c.post("/api/purchase-orders", headers=h, json={**po, "supplier": "9999"}).status_code == 422
    assert c.post("/api/purchase-orders", headers=h, json={**po, "items": [{"product": "99999", "quantity": 1}]}).status_code == 422
    assert c.get("/api/purchase-orders", headers=h).json()["total"] == 1

def test_frontend_is_served_safely():
    assert c.get("/").text == "<html>spa</html>"
    assert c.get("/products/stock").text == "<html>spa</html>"          # client-side route falls back to index.html
    assert c.get("/assets/app.js").text == "console.log(1)"
    assert c.get("/api/nope").json() == {"detail": "Not found"}          # unknown API paths stay JSON 404s
    assert c.get("/api/products/stock").status_code == 401               # API still protected
    assert c.get("/%2e%2e/%2e%2e/etc/passwd").text == "<html>spa</html>"  # path traversal gets the app shell, not a file
    assert c.get("/health").json() == {"status": "ok"}


# ---------------- production hardening ----------------
def login_as(email, pw):
    cl = TestClient(app)
    r = cl.post("/api/token", json={"email": email, "password": pw}); assert r.status_code == 200, r.text
    return cl, {"Authorization": f"Bearer {r.json()['access']}"}

def test_cookie_session_lifecycle():
    fresh = TestClient(app)
    r = fresh.post("/api/token", json={"email": "admin@sellzy.com", "password": PW})
    assert r.status_code == 200 and "refresh" not in r.json()                     # refresh token is never in the response body
    sc = r.headers["set-cookie"].lower()
    assert "httponly" in sc and "samesite=strict" in sc and "path=/api/token" in sc
    assert fresh.post("/api/token/refresh").json()["access"]                       # cookie alone renews the session
    assert TestClient(app).post("/api/token/refresh").status_code == 401           # no cookie
    bad = TestClient(app).post("/api/token/refresh", headers={"Cookie": f"sellzy_refresh={r.json()['access']}"})
    assert bad.status_code == 401                                                  # an access token is not a refresh token
    out = fresh.post("/api/logout"); assert out.status_code == 204 and "max-age=0" in out.headers["set-cookie"].lower()
    assert fresh.post("/api/token/refresh").status_code == 401

def test_lockout_is_per_account_and_stored_in_db():
    body = {"email": "ghost@example.com", "password": "nope"}
    for _ in range(5): assert c.post("/api/token", json=body).status_code == 401
    r = c.post("/api/token", json=body); assert r.status_code == 429 and r.headers["retry-after"] == "900"
    assert c.post("/api/token", json={"email": "admin@sellzy.com", "password": PW}).status_code == 200  # other accounts unaffected

def test_change_password_revokes_old_tokens():
    h, _ = auth()
    assert c.post("/api/staff", headers=h, json={"name": "Pat", "email": "pat@sellzy.com", "role": "Inventory Clerk", "password": "first-password-1"}).status_code == 201
    s, oh = login_as("pat@sellzy.com", "first-password-1")
    pw = lambda cur, new: s.post("/api/users/me/password", headers=oh, json={"current_password": cur, "new_password": new})
    assert pw("wrong-password", "second-password-2").status_code == 400
    assert pw("first-password-1", "short").status_code == 422
    assert pw("first-password-1", "first-password-1").status_code == 422
    ok = pw("first-password-1", "second-password-2"); assert ok.status_code == 200
    assert s.get("/api/users/me", headers=oh).status_code == 401                   # every previously issued token is dead
    assert s.get("/api/users/me", headers={"Authorization": f"Bearer {ok.json()['access']}"}).status_code == 200
    assert TestClient(app).post("/api/token", json={"email": "pat@sellzy.com", "password": "first-password-1"}).status_code == 401

def test_role_matrix():
    h, _ = auth()
    c.post("/api/staff", headers=h, json={"name": "Sue", "email": "sue@sellzy.com", "role": "Support", "password": "support-password-1"})
    c.post("/api/staff", headers=h, json={"name": "Ian", "email": "ian@sellzy.com", "role": "Inventory Clerk", "password": "clerk-password-12"})
    sue, sh = login_as("sue@sellzy.com", "support-password-1")
    ian, ih = login_as("ian@sellzy.com", "clerk-password-12")
    pid = c.get("/api/products/stock?page_size=1", headers=h).json()["items"][0]["id"].lstrip("#")
    rv = c.get("/api/products/reviews?status=Pending", headers=h).json()["items"][0]["id"]
    assert sue.patch(f"/api/inventory/{pid}", headers=sh, json={"on_hand": 50}).status_code == 403   # support cannot change stock
    assert ian.patch(f"/api/inventory/{pid}", headers=ih, json={"on_hand": 50}).status_code == 409   # authorized clerk receives legacy-write conflict
    assert ian.patch(f"/api/products/reviews/{rv}", headers=ih, json={"status": "Approved"}).status_code == 403
    assert sue.patch(f"/api/products/reviews/{rv}", headers=sh, json={"status": "Approved"}).status_code == 200
    for who, hd in ((sue, sh), (ian, ih)):
        assert who.get("/api/finance/earnings/summary", headers=hd).status_code == 403
        assert who.get("/api/reports/sales?from=2026-01-01&to=2026-01-31", headers=hd).status_code == 403
        assert who.get("/api/staff", headers=hd).status_code == 403
        assert who.get("/api/dashboard", headers=hd).status_code == 200
    sup = c.get("/api/suppliers", headers=h).json()["items"][0]["id"]
    po = {"supplier": sup, "items": [{"product": pid, "quantity": 5}]}
    assert ian.post("/api/purchase-orders", headers=ih, json=po).status_code == 201
    assert sue.post("/api/purchase-orders", headers=sh, json=po).status_code == 403

def test_security_headers_and_caching():
    r = c.get("/api/products/stock", headers=auth()[0])
    assert r.headers["cache-control"] == "no-store" and r.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"] and r.headers["x-frame-options"] == "DENY"
    page = c.get("/"); assert "script-src 'self'" in page.headers["content-security-policy"] and page.headers["cache-control"] == "no-cache"
    assert c.get("/assets/app.js").headers["cache-control"].startswith("public, max-age=31536000")
    assert c.get("/health").json() == {"status": "ok"}
    assert c.get("/api/health").json() == {"status": "ok"}

def test_production_mode_hardening():
    import pathlib, subprocess, sys
    root = pathlib.Path(__file__).resolve().parent.parent
    env = {**os.environ, "APP_ENV": "production", "SECRET_KEY": "k" * 40, "STATIC_DIR": "/nonexistent", "CORS_ORIGINS": "", "ALLOW_SQLITE_IN_PRODUCTION": "1"}
    code = "from fastapi.testclient import TestClient; from app.main import app; c=TestClient(app); r=c.get('/health'); print(c.get('/docs').status_code, c.get('/openapi.json').status_code, r.headers.get('strict-transport-security'))"
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, cwd=root)
    assert out.stdout.split()[:2] == ["404", "404"] and "max-age=31536000" in out.stdout, out.stderr[-400:]   # no API docs, HSTS on
    weak = subprocess.run([sys.executable, "-c", "import app.main"], env={**env, "SECRET_KEY": "short"}, capture_output=True, text=True, cwd=root)
    assert weak.returncode != 0 and "SECRET_KEY" in weak.stderr                                             # refuses to start with a weak secret
    nopw = subprocess.run([sys.executable, "-m", "app.seed"], env={**{k: v for k, v in env.items() if k != "ADMIN_PASSWORD"}, "ADMIN_EMAIL": "someone-new@example.com"}, capture_output=True, text=True, cwd=root)
    assert nopw.returncode != 0 and "ADMIN_PASSWORD" in nopw.stderr + nopw.stdout                          # no generated admin password in production
    lite = subprocess.run([sys.executable, "-c", "import app.main"], env={k: v for k, v in env.items() if k != "ALLOW_SQLITE_IN_PRODUCTION"} | {"DATABASE_URL": "sqlite:///x.db"}, capture_output=True, text=True, cwd=root)
    assert lite.returncode != 0 and "SQLite is not allowed" in lite.stderr                                  # no throw-away database in production
    demo = subprocess.run([sys.executable, "-m", "app.seed", "--demo"], env=env, capture_output=True, text=True, cwd=root)
    assert demo.returncode != 0 and "Refusing" in demo.stderr + demo.stdout                                 # no demo data in production
