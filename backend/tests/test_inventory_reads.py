import csv
import os
import sqlite3
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select, text
from sqlalchemy.orm import sessionmaker

from app.db import Base, get_db
from app.deps import iso
from app.inventory import (
    InventoryStockAlreadyExists,
    adjust_stock,
    provision_initial_stock,
)
from app.main import app
from app.models import (
    Category,
    InventoryQuarantine,
    Order,
    OrderItem,
    Product,
    StockMovement,
    StockReservation,
    User,
    Warehouse,
    WarehouseStock,
)
from app.security import make_token


@pytest.fixture
def inventory_db():
    with tempfile.TemporaryDirectory() as directory:
        engine = create_engine(
            f"sqlite:///{directory}/inventory-reads.db",
            connect_args={"check_same_thread": False},
        )

        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")

        Base.metadata.create_all(engine)
        factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        try:
            yield engine, factory
        finally:
            engine.dispose()


@pytest.fixture
def api_client(inventory_db):
    _, factory = inventory_db
    previous = app.dependency_overrides.get(get_db)

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app)
    finally:
        if previous is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous


def create_product(
    factory,
    *,
    name=None,
    legacy_quantity=99,
    legacy_reserved=0,
    on_hand=10,
    reserved=3,
    unallocated_reserved=None,
    reorder_level=5,
    with_stock=True,
):
    db = factory()
    suffix = uuid.uuid4().hex
    category = Category(name=f"Read category {suffix}")
    warehouse = Warehouse(name=f"Read WH {suffix[:12]}")
    actor = User(
        email=f"{suffix}@example.test",
        name="Inventory Reader",
        role="Inventory Clerk",
        password_hash="test-hash",
    )
    db.add_all([category, warehouse, actor])
    db.flush()
    product = Product(
        name=name or f"Read product {suffix}",
        category_id=category.id,
        warehouse_id=warehouse.id,
        price=17.25,
        quantity=legacy_quantity,
        reserved=legacy_reserved,
        reorder_level=77,
    )
    db.add(product)
    db.flush()
    stock = None
    if with_stock:
        stock = WarehouseStock(
            product_id=product.id,
            warehouse_id=warehouse.id,
            on_hand=on_hand,
            reserved=reserved,
            unallocated_reserved=(
                reserved if unallocated_reserved is None else unallocated_reserved
            ),
            reorder_level=reorder_level,
        )
        db.add(stock)
    db.commit()
    ids = actor.id, product.id, warehouse.id, stock.id if stock else None
    db.close()
    return ids


def auth_header(factory, user_id):
    return {"Authorization": f"Bearer {make_token(user_id, 'access')}"}


def test_adjustment_is_reflected_in_catalog_and_inventory_reads(inventory_db, api_client):
    _, factory = inventory_db
    actor_id, product_id, warehouse_id, _ = create_product(factory)
    db = factory()
    actor = db.get(User, actor_id)
    product = db.get(Product, product_id)
    warehouse = db.get(Warehouse, warehouse_id)
    adjust_stock(
        db,
        product_id=product_id,
        warehouse_id=warehouse_id,
        quantity_delta=2,
        reason="Cycle count",
        idempotency_key=uuid.uuid4().hex,
        actor=actor,
    )
    db.close()
    headers = auth_header(factory, actor_id)

    detail = api_client.get(f"/api/products/{product_id}", headers=headers).json()
    products = api_client.get(
        "/api/products/stock?page_size=100", headers=headers
    ).json()
    inventory = api_client.get(
        "/api/inventory?page_size=100", headers=headers
    ).json()

    assert detail["quantity"] == 12
    assert detail["inventory_status"] == "verified"
    product_row = next(item for item in products["items"] if item["id"] == f"#{product_id}")
    inventory_row = next(item for item in inventory["items"] if item["id"] == product_id)
    assert product_row["quantity"] == 12
    assert inventory_row["on_hand"] == 12
    assert inventory_row["reserved"] == 3
    assert inventory_row["available"] == 9


def test_dashboard_low_stock_uses_warehouse_stock(inventory_db, api_client):
    _, factory = inventory_db
    actor_id, product_id, _, _ = create_product(
        factory,
        name="Dashboard stock source",
        legacy_quantity=100,
        legacy_reserved=0,
        on_hand=5,
        reserved=2,
        unallocated_reserved=2,
        reorder_level=5,
    )

    dashboard = api_client.get(
        "/api/dashboard", headers=auth_header(factory, actor_id)
    ).json()

    assert dashboard["summary"]["low_stock"] == 1
    assert dashboard["summary"]["inventory_status"]["verified"] == 1
    assert dashboard["low_stock"] == [
        {
            "id": f"#{product_id}",
            "name": "Dashboard stock source",
            "quantity": 5,
            "inventory_status": "verified",
        }
    ]


def test_stock_export_uses_warehouse_stock(inventory_db, api_client):
    _, factory = inventory_db
    actor_id, product_id, _, _ = create_product(
        factory, name="Export stock source", legacy_quantity=999, on_hand=7
    )

    response = api_client.get(
        "/api/products/stock/export", headers=auth_header(factory, actor_id)
    )
    rows = list(csv.DictReader(response.text.splitlines()))
    product_row = next(row for row in rows if row["ID"] == f"#{product_id}")

    assert product_row["Quantity"] == "7"
    assert product_row["Inventory status"] == "verified"


def test_quarantined_stock_is_not_reported_as_verified_zero(inventory_db, api_client):
    _, factory = inventory_db
    actor_id, product_id, warehouse_id, _ = create_product(
        factory, name="Quarantined stock", legacy_quantity=0, on_hand=8
    )
    db = factory()
    db.add(
        InventoryQuarantine(
            product_id=product_id,
            warehouse_id=warehouse_id,
            legacy_on_hand=0,
            legacy_reserved=0,
            reason="Legacy data needs review",
            migration_revision="9f4d2a1c6b7e",
        )
    )
    db.commit()
    db.close()

    headers = auth_header(factory, actor_id)
    detail = api_client.get(f"/api/products/{product_id}", headers=headers).json()
    inventory = api_client.get("/api/inventory", headers=headers).json()
    summary = api_client.get(
        "/api/products/stock/summary", headers=headers
    ).json()

    assert detail["quantity"] is None
    assert detail["stock_level"] == "unavailable"
    assert detail["inventory_status"] == "quarantined"
    assert inventory["items"][0]["on_hand"] is None
    assert inventory["items"][0]["inventory_status"] == "quarantined"
    assert summary["out_of_stock"] == 0
    assert summary["quarantined"] == 1


def test_missing_stock_is_distinct_from_verified_zero(inventory_db, api_client):
    _, factory = inventory_db
    actor_id, missing_id, _, _ = create_product(
        factory,
        name="Missing stock record",
        legacy_quantity=0,
        with_stock=False,
    )
    _, zero_id, _, _ = create_product(
        factory,
        name="Verified zero stock",
        legacy_quantity=12,
        on_hand=0,
        reserved=0,
        unallocated_reserved=0,
    )

    products = api_client.get(
        "/api/products/stock?page_size=100", headers=auth_header(factory, actor_id)
    ).json()["items"]
    missing = next(row for row in products if row["id"] == f"#{missing_id}")
    zero = next(row for row in products if row["id"] == f"#{zero_id}")

    assert missing["quantity"] is None
    assert missing["inventory_status"] == "missing"
    assert zero["quantity"] == 0
    assert zero["stock_level"] == "out"
    assert zero["inventory_status"] == "verified"
    summary = api_client.get(
        "/api/products/stock/summary", headers=auth_header(factory, actor_id)
    ).json()
    assert summary["verified"] == 1
    assert summary["missing"] == 1
    assert summary["out_of_stock"] == 1


def test_product_metadata_and_order_snapshots_remain_unchanged(inventory_db, api_client):
    _, factory = inventory_db
    actor_id, product_id, warehouse_id, _ = create_product(
        factory, name="Metadata remains", legacy_quantity=42, on_hand=10
    )
    db = factory()
    order = Order(customer="Snapshot Buyer", total=34.50)
    db.add(order)
    db.flush()
    item = OrderItem(
        order_id=order.id,
        name="Historical product name",
        quantity=2,
        price=17.25,
    )
    db.add(item)
    db.commit()
    order_item_id = item.id
    actor = db.get(User, actor_id)
    adjust_stock(
        db,
        product_id=product_id,
        warehouse_id=warehouse_id,
        quantity_delta=1,
        reason="Count correction",
        idempotency_key=uuid.uuid4().hex,
        actor=actor,
    )
    persisted_item = db.get(OrderItem, order_item_id)
    persisted_product = db.get(Product, product_id)

    assert persisted_product.name == "Metadata remains"
    assert str(persisted_product.price) == "17.25"
    assert persisted_product.quantity == 42
    assert persisted_item.name == "Historical product name"
    assert persisted_item.quantity == 2
    assert str(persisted_item.price) == "17.25"
    db.close()


def test_catalog_inventory_queries_do_not_scale_per_product(inventory_db, api_client):
    engine, factory = inventory_db
    actor_id, _, _, _ = create_product(factory, name="Query-count base")
    for index in range(9):
        create_product(factory, name=f"Query-count {index}")

    statements = []

    def count_selects(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(engine, "before_cursor_execute", count_selects)
    try:
        response = api_client.get(
            "/api/products/stock?page_size=100",
            headers=auth_header(factory, actor_id),
        )
    finally:
        event.remove(engine, "before_cursor_execute", count_selects)

    assert response.status_code == 200
    assert response.json()["total"] == 10
    assert len(statements) <= 3


@pytest.mark.parametrize("initial_quantity", [5, 0])
def test_product_creation_provisions_verified_stock_atomically(
    inventory_db, api_client, initial_quantity
):
    _, factory = inventory_db
    actor_id, _, warehouse_id, _ = create_product(factory)
    db = factory()
    existing_product = db.scalar(select(Product))
    category_name = db.get(Category, existing_product.category_id).name
    warehouse = db.get(Warehouse, warehouse_id)
    warehouse_name = warehouse.name
    db.close()
    headers = auth_header(factory, actor_id)

    response = api_client.post(
        "/api/products/stock",
        headers=headers,
        json={
            "name": f"New provisioned product {initial_quantity}",
            "category": category_name,
            "price": 12.5,
            "quantity": initial_quantity,
            "warehouse": warehouse_name,
            "status": "Published",
        },
    )

    assert response.status_code == 201, response.text
    data = response.json()
    assert data["quantity"] == initial_quantity
    assert data["inventory_status"] == "verified"
    assert data["stock_level"] == ("out" if initial_quantity == 0 else "low")

    verify = factory()
    created = verify.scalar(
        select(Product).where(Product.name == f"New provisioned product {initial_quantity}")
    )
    stock = verify.scalar(
        select(WarehouseStock).where(
            WarehouseStock.product_id == created.id,
            WarehouseStock.warehouse_id == warehouse_id,
        )
    )
    assert stock.on_hand == initial_quantity
    assert stock.reserved == 0
    assert stock.unallocated_reserved == 0
    assert verify.scalar(select(StockMovement.id).where(StockMovement.product_id == created.id)) is None
    assert verify.scalar(select(StockReservation.id).where(StockReservation.product_id == created.id)) is None
    verify.close()


@pytest.mark.parametrize("initial_quantity", [True, 2.0, -1, "2"])
def test_product_creation_rejects_non_integer_or_negative_quantity(
    inventory_db, api_client, initial_quantity
):
    _, factory = inventory_db
    actor_id, _, warehouse_id, _ = create_product(factory)
    db = factory()
    existing = db.scalar(select(Product))
    category_name = db.get(Category, existing.category_id).name
    warehouse_name = db.get(Warehouse, warehouse_id).name
    before_products = db.scalar(select(func.count(Product.id)))
    db.close()

    response = api_client.post(
        "/api/products/stock",
        headers=auth_header(factory, actor_id),
        json={
            "name": f"Invalid initial quantity {uuid.uuid4().hex}",
            "category": category_name,
            "price": 12.5,
            "quantity": initial_quantity,
            "warehouse": warehouse_name,
            "status": "Published",
        },
    )

    verify = factory()
    assert response.status_code == 422
    assert verify.scalar(select(func.count(Product.id))) == before_products
    verify.close()


def test_catalog_last_updated_uses_warehouse_stock_timestamp(
    inventory_db, api_client
):
    _, factory = inventory_db
    actor_id, product_id, _, stock_id = create_product(factory)
    db = factory()
    product = db.get(Product, product_id)
    stock = db.get(WarehouseStock, stock_id)
    product.updated_at = datetime(2000, 1, 1)
    stock.updated_at = datetime(2001, 1, 1)
    actor = db.get(User, actor_id)
    db.commit()

    adjust_stock(
        db,
        product_id=product_id,
        warehouse_id=stock.warehouse_id,
        quantity_delta=1,
        reason="Timestamp verification",
        idempotency_key=uuid.uuid4().hex,
        actor=actor,
    )
    db.refresh(stock)
    expected_stock_timestamp = iso(stock.updated_at)
    metadata_timestamp = iso(product.updated_at)
    db.close()

    response = api_client.get(
        f"/api/products/{product_id}",
        headers=auth_header(factory, actor_id),
    )

    assert response.status_code == 200
    assert response.json()["updated_at"] == expected_stock_timestamp
    assert response.json()["updated_at"] != metadata_timestamp


def test_product_and_stock_creation_roll_back_together(inventory_db, api_client):
    engine, factory = inventory_db
    actor_id, _, warehouse_id, _ = create_product(factory)
    db = factory()
    existing = db.scalar(select(Product))
    category = db.get(Category, existing.category_id)
    warehouse = db.get(Warehouse, warehouse_id)
    before_products = db.scalar(select(func.count(Product.id)))
    db.execute(
        text(
            "CREATE TRIGGER reject_initial_stock BEFORE INSERT ON warehouse_stock "
            "BEGIN SELECT RAISE(ABORT, 'test stock provisioning failure'); END"
        )
    )
    db.commit()
    db.close()

    response = api_client.post(
        "/api/products/stock",
        headers=auth_header(factory, actor_id),
        json={
            "name": "Must roll back",
            "category": category.name,
            "price": 9,
            "quantity": 4,
            "warehouse": warehouse.name,
            "status": "Published",
        },
    )

    verify = factory()
    assert response.status_code == 409, response.text
    assert verify.scalar(select(func.count(Product.id))) == before_products
    assert verify.scalar(select(Product.id).where(Product.name == "Must roll back")) is None
    verify.close()


def test_existing_product_warehouse_stock_is_never_overwritten(inventory_db):
    _, factory = inventory_db
    _, product_id, _, _ = create_product(factory, on_hand=10)
    db = factory()
    product = db.get(Product, product_id)

    with pytest.raises(InventoryStockAlreadyExists):
        provision_initial_stock(db, product, on_hand=999)

    stock = db.scalar(
        select(WarehouseStock).where(WarehouseStock.product_id == product_id)
    )
    assert stock.on_hand == 10
    assert db.scalar(
        select(func.count(WarehouseStock.id)).where(
            WarehouseStock.product_id == product_id
        )
    ) == 1
    db.close()


def test_product_creation_keeps_stock_permission(inventory_db, api_client):
    _, factory = inventory_db
    actor_id, _, warehouse_id, _ = create_product(factory)
    db = factory()
    actor = db.get(User, actor_id)
    actor.role = "Support"
    warehouse = db.get(Warehouse, warehouse_id)
    category = db.scalar(select(Category))
    warehouse_name = warehouse.name
    category_name = category.name
    db.commit()
    before_products = db.scalar(select(func.count(Product.id)))
    db.close()

    response = api_client.post(
        "/api/products/stock",
        headers=auth_header(factory, actor_id),
        json={
            "name": "Permission denied product",
            "category": category_name,
            "price": 2,
            "quantity": 1,
            "warehouse": warehouse_name,
            "status": "Published",
        },
    )

    verify = factory()
    assert response.status_code == 403
    assert verify.scalar(select(func.count(Product.id))) == before_products
    verify.close()


def test_demo_seed_provisions_stock_repeatably_without_overwriting():
    backend = Path(__file__).resolve().parent.parent
    with tempfile.TemporaryDirectory() as directory:
        database_path = Path(directory) / "seed.db"
        env = {
            **os.environ,
            "DATABASE_URL": f"sqlite:///{database_path}",
            "APP_ENV": "development",
            "ADMIN_PASSWORD": "seed-test-password",
        }
        for _ in range(2):
            result = subprocess.run(
                [sys.executable, "-m", "app.seed", "--demo"],
                cwd=backend,
                env=env,
                capture_output=True,
                text=True,
            )
            assert result.returncode == 0, result.stderr

        connection = sqlite3.connect(database_path)
        assert connection.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 60
        assert connection.execute("SELECT COUNT(*) FROM warehouse_stock").fetchone()[0] == 60
        assert connection.execute("SELECT COUNT(*) FROM stock_movements").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM stock_reservations").fetchone()[0] == 0
        assert connection.execute(
            "SELECT COUNT(*) FROM warehouse_stock WHERE reserved != 0 OR unallocated_reserved != 0"
        ).fetchone()[0] == 0

        connection.execute("UPDATE warehouse_stock SET on_hand=777 WHERE product_id=1")
        connection.commit()
        connection.close()

        result = subprocess.run(
            [sys.executable, "-m", "app.seed", "--demo"],
            cwd=backend,
            env=env,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr
        connection = sqlite3.connect(database_path)
        assert connection.execute(
            "SELECT on_hand FROM warehouse_stock WHERE product_id=1"
        ).fetchone()[0] == 777
        assert connection.execute("SELECT COUNT(*) FROM warehouse_stock").fetchone()[0] == 60
        connection.close()
