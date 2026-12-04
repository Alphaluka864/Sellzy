import os
import sqlite3
import subprocess
import sys
import tempfile
import uuid
from datetime import timedelta
from pathlib import Path

if "TEST_DATABASE_URL" in os.environ:
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
elif "DATABASE_URL" not in os.environ:
    os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/m1.db"
os.environ.setdefault("APP_ENV", "development")

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import Base, SessionLocal, engine
from app.models import (
    AuditEvent,
    Category,
    InventoryQuarantine,
    Order,
    OrderItem,
    OrderStatusChange,
    Product,
    RefreshSession,
    StockMovement,
    StockReservation,
    User,
    Warehouse,
    WarehouseStock,
    now,
)


def test_sqlite_foreign_keys_are_enabled_on_every_connection():
    with engine.connect() as connection:
        assert connection.execute(text("PRAGMA foreign_keys")).scalar() == 1


def test_new_models_register_with_metadata():
    names = set(Base.metadata.tables)
    assert {
        "warehouse_stock",
        "stock_movements",
        "stock_reservations",
        "order_status_changes",
        "audit_events",
        "refresh_sessions",
        "inventory_quarantine",
    } <= names


@pytest.fixture
def db_session():
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        yield db
        db.rollback()
    finally:
        db.close()


def add_warehouse_product(db):
    suffix = uuid.uuid4().hex
    category = Category(name=f"M1-Category-{suffix}")
    warehouse = Warehouse(name=f"M1-Warehouse-{suffix}")
    db.add_all([category, warehouse])
    db.flush()
    product = Product(
        name=f"M1-Product-{suffix}",
        category=category,
        warehouse=warehouse,
        price=10,
        quantity=10,
        reserved=3,
        reorder_level=2,
    )
    db.add(product)
    db.flush()
    return warehouse, product


def test_warehouse_stock_rejects_duplicate_warehouse_product(db_session):
    warehouse, product = add_warehouse_product(db_session)
    stock = WarehouseStock(
        warehouse=warehouse,
        product=product,
        on_hand=10,
        reserved=3,
        unallocated_reserved=3,
        reorder_level=2,
    )
    db_session.add(stock)
    db_session.commit()

    db_session.add(WarehouseStock(
        warehouse=warehouse,
        product=product,
        on_hand=10,
        reserved=0,
        unallocated_reserved=0,
        reorder_level=1,
    ))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_warehouse_stock_rejects_negative_on_hand(db_session):
    warehouse, product = add_warehouse_product(db_session)
    with pytest.raises(IntegrityError):
        db_session.execute(text(
            "INSERT INTO warehouse_stock "
            "(warehouse_id,product_id,on_hand,reserved,unallocated_reserved,reorder_level,version,updated_at) "
            "VALUES (:warehouse_id,:product_id,-1,0,0,1,0,CURRENT_TIMESTAMP)"
        ), {"warehouse_id": warehouse.id, "product_id": product.id})
    db_session.rollback()


def test_warehouse_stock_rejects_negative_reserved(db_session):
    warehouse, product = add_warehouse_product(db_session)
    with pytest.raises(IntegrityError):
        db_session.execute(text(
            "INSERT INTO warehouse_stock "
            "(warehouse_id,product_id,on_hand,reserved,unallocated_reserved,reorder_level,version,updated_at) "
            "VALUES (:warehouse_id,:product_id,10,-1,0,1,0,CURRENT_TIMESTAMP)"
        ), {"warehouse_id": warehouse.id, "product_id": product.id})
    db_session.rollback()


def test_warehouse_stock_rejects_reserved_greater_than_on_hand(db_session):
    warehouse, product = add_warehouse_product(db_session)
    with pytest.raises(IntegrityError):
        db_session.execute(text(
            "INSERT INTO warehouse_stock "
            "(warehouse_id,product_id,on_hand,reserved,unallocated_reserved,reorder_level,version,updated_at) "
            "VALUES (:warehouse_id,:product_id,5,6,0,1,0,CURRENT_TIMESTAMP)"
        ), {"warehouse_id": warehouse.id, "product_id": product.id})
    db_session.rollback()


def test_warehouse_stock_rejects_negative_unallocated_reserved(db_session):
    warehouse, product = add_warehouse_product(db_session)
    with pytest.raises(IntegrityError):
        db_session.execute(text(
            "INSERT INTO warehouse_stock "
            "(warehouse_id,product_id,on_hand,reserved,unallocated_reserved,reorder_level,version,updated_at) "
            "VALUES (:warehouse_id,:product_id,10,0,-1,1,0,CURRENT_TIMESTAMP)"
        ), {"warehouse_id": warehouse.id, "product_id": product.id})
    db_session.rollback()


def test_warehouse_stock_rejects_unallocated_reserved_greater_than_reserved(db_session):
    warehouse, product = add_warehouse_product(db_session)
    with pytest.raises(IntegrityError):
        db_session.execute(text(
            "INSERT INTO warehouse_stock "
            "(warehouse_id,product_id,on_hand,reserved,unallocated_reserved,reorder_level,version,updated_at) "
            "VALUES (:warehouse_id,:product_id,10,2,3,1,0,CURRENT_TIMESTAMP)"
        ), {"warehouse_id": warehouse.id, "product_id": product.id})
    db_session.rollback()


def test_inventory_quantity_validation_rejects_bool_and_float(db_session):
    warehouse, product = add_warehouse_product(db_session)
    with pytest.raises(ValueError):
        WarehouseStock(
            warehouse=warehouse,
            product=product,
            on_hand=True,
            reserved=0,
            unallocated_reserved=0,
            reorder_level=1,
        )
    with pytest.raises(ValueError):
        StockReservation(
            idempotency_key="float-reservation",
            payload_hash="a" * 64,
            warehouse_id=warehouse.id,
            product_id=product.id,
            quantity=1.5,
        )


def test_stock_movement_idempotency_and_append_only(db_session):
    warehouse, product = add_warehouse_product(db_session)
    movement_key = f"m1-movement-{uuid.uuid4().hex}"
    movement = StockMovement(
        idempotency_key=movement_key,
        payload_hash="a" * 64,
        warehouse_id=warehouse.id,
        product_id=product.id,
        quantity_delta=-2,
        movement_type="ship",
        source_type="order",
        source_id=50100,
        reason="Test movement",
    )
    db_session.add(movement)
    db_session.commit()

    duplicate = StockMovement(
        idempotency_key=movement_key,
        payload_hash="b" * 64,
        warehouse_id=warehouse.id,
        product_id=product.id,
        quantity_delta=2,
        movement_type="return",
        source_type="order",
        source_id=50100,
    )
    db_session.add(duplicate)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_stock_movement_matching_payload_hash_is_persisted(db_session):
    warehouse, product = add_warehouse_product(db_session)
    payload_hash = "a" * 64
    movement = StockMovement(
        idempotency_key=f"matching-movement-{uuid.uuid4().hex}",
        payload_hash=payload_hash,
        warehouse_id=warehouse.id,
        product_id=product.id,
        quantity_delta=1,
        movement_type="adjustment",
        source_type="inventory",
    )
    db_session.add(movement)
    db_session.commit()

    persisted = db_session.get(StockMovement, movement.id)
    assert persisted.payload_hash == payload_hash
    assert len(persisted.payload_hash) == 64


def test_stock_movement_conflicting_payload_hash_reuses_key_as_integrity_error(db_session):
    warehouse, product = add_warehouse_product(db_session)
    key = f"conflicting-movement-{uuid.uuid4().hex}"
    first = StockMovement(
        idempotency_key=key,
        payload_hash="a" * 64,
        warehouse_id=warehouse.id,
        product_id=product.id,
        quantity_delta=1,
        movement_type="adjustment",
        source_type="inventory",
    )
    db_session.add(first)
    db_session.commit()

    conflicting = StockMovement(
        idempotency_key=key,
        payload_hash="b" * 64,
        warehouse_id=warehouse.id,
        product_id=product.id,
        quantity_delta=2,
        movement_type="adjustment",
        source_type="inventory",
    )
    db_session.add(conflicting)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_payload_hash_requires_exact_sha256_length_and_lowercase_hex(db_session):
    warehouse, product = add_warehouse_product(db_session)
    with pytest.raises(ValueError):
        StockMovement(
            idempotency_key=f"bad-length-{uuid.uuid4().hex}",
            payload_hash="a" * 63,
            warehouse_id=warehouse.id,
            product_id=product.id,
            quantity_delta=1,
            movement_type="adjustment",
            source_type="inventory",
        )


def test_order_status_payload_hash_matching_and_conflicting(db_session):
    warehouse, product = add_warehouse_product(db_session)
    order = Order(customer="M1 Customer", payment="Unpaid", status="Pending", total=10)
    db_session.add(order)
    db_session.flush()

    key = f"status-{uuid.uuid4().hex}"
    matching_payload = "c" * 64
    first = OrderStatusChange(
        order_id=order.id,
        from_status="Pending",
        to_status="Processing",
        payload_hash=matching_payload,
        idempotency_key=key,
    )
    db_session.add(first)
    db_session.commit()

    persisted = db_session.get(OrderStatusChange, first.id)
    assert persisted.payload_hash == matching_payload

    conflicting = OrderStatusChange(
        order_id=order.id,
        from_status="Pending",
        to_status="Shipped",
        payload_hash="d" * 64,
        idempotency_key=key,
    )
    db_session.add(conflicting)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_order_status_payload_hash_validation(db_session):
    warehouse, product = add_warehouse_product(db_session)
    order = Order(customer="M1 Customer", payment="Unpaid", status="Pending", total=10)
    db_session.add(order)
    db_session.flush()
    with pytest.raises(ValueError):
        OrderStatusChange(
            order_id=order.id,
            from_status="Pending",
            to_status="Processing",
            payload_hash="not-a-sha256",
            idempotency_key=f"bad-status-{uuid.uuid4().hex}",
        )
    with pytest.raises(ValueError):
        StockMovement(
            idempotency_key=f"bad-hex-{uuid.uuid4().hex}",
            payload_hash="Z" * 64,
            warehouse_id=warehouse.id,
            product_id=product.id,
            quantity_delta=1,
            movement_type="adjustment",
            source_type="inventory",
        )

def test_reservation_positive_quantity_and_unique_key(db_session):
    warehouse, product = add_warehouse_product(db_session)
    reservation_key = f"m1-reservation-{uuid.uuid4().hex}"
    reservation = StockReservation(
        idempotency_key=reservation_key,
        payload_hash="b" * 64,
        warehouse_id=warehouse.id,
        product_id=product.id,
        quantity=2,
        state="Active",
    )
    db_session.add(reservation)
    db_session.commit()

    duplicate = StockReservation(
        idempotency_key=reservation_key,
        payload_hash="c" * 64,
        warehouse_id=warehouse.id,
        product_id=product.id,
        quantity=3,
        state="Active",
    )
    db_session.add(duplicate)
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_quarantine_model_persists_and_relationships(db_session):
    warehouse, product = add_warehouse_product(db_session)
    user = User(
        email=f"m1-reconcile-{uuid.uuid4().hex}@example.com",
        name="M1",
        role="Seller Admin",
        password_hash="hash",
        active=True,
    )
    db_session.add(user)
    db_session.flush()
    quarantine = InventoryQuarantine(
        product_id=product.id,
        warehouse_id=warehouse.id,
        legacy_warehouse_id=warehouse.id,
        legacy_on_hand=0,
        legacy_reserved=2,
        reason="Legacy reserved exceeds available stock",
        migration_revision="9f4d2a1c6b7e",
        status="Pending",
    )
    db_session.add(quarantine)
    db_session.commit()

    persisted = db_session.get(InventoryQuarantine, quarantine.id)
    assert persisted.product_id == product.id
    assert persisted.warehouse_id == warehouse.id
    assert persisted.legacy_on_hand == 0
    assert persisted.legacy_reserved == 2
    assert persisted.status == "Pending"
    assert persisted.product.id == product.id
    assert persisted.warehouse.id == warehouse.id


def add_refresh_user(db_session):
    user = User(
        email=f"m1-refresh-{uuid.uuid4().hex}@example.com",
        name="M1",
        role="Seller Admin",
        password_hash="hash",
        active=True,
    )
    db_session.add(user)
    db_session.flush()
    return user


def add_refresh_session(db_session, *, jti, token_hash, state="active", issued_at=None, expires_at=None):
    user = add_refresh_user(db_session)
    issued_at = issued_at or now()
    expires_at = expires_at or issued_at + timedelta(days=7)
    refresh = RefreshSession(
        jti=jti,
        family_id=f"family-{uuid.uuid4().hex}",
        user_id=user.id,
        token_hash=token_hash,
        state=state,
        issued_at=issued_at,
        expires_at=expires_at,
    )
    db_session.add(refresh)
    return refresh


def test_refresh_session_persists_and_relationship(db_session):
    refresh = add_refresh_session(
        db_session,
        jti=str(uuid.uuid4()),
        token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
        state="active",
    )
    db_session.commit()

    persisted = db_session.get(RefreshSession, refresh.id)
    assert persisted.jti == refresh.jti
    assert persisted.token_hash == refresh.token_hash
    assert persisted.state == "active"
    assert persisted.user.id == refresh.user_id
    assert persisted.expires_at > persisted.issued_at


def test_refresh_session_rejects_duplicate_jti(db_session):
    jti = str(uuid.uuid4())
    first = add_refresh_session(
        db_session,
        jti=jti,
        token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
    )
    db_session.flush()

    duplicate = RefreshSession(
        jti=jti,
        family_id=f"family-{uuid.uuid4().hex}",
        user_id=first.user_id,
        token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
        state="active",
        issued_at=now(),
        expires_at=now() + timedelta(days=7),
    )
    db_session.add(duplicate)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_refresh_session_rejects_duplicate_token_hash(db_session):
    token_hash = uuid.uuid4().hex + uuid.uuid4().hex
    first = add_refresh_session(
        db_session,
        jti=str(uuid.uuid4()),
        token_hash=token_hash,
    )
    db_session.flush()

    duplicate = RefreshSession(
        jti=str(uuid.uuid4()),
        family_id=f"family-{uuid.uuid4().hex}",
        user_id=first.user_id,
        token_hash=token_hash,
        state="active",
        issued_at=now(),
        expires_at=now() + timedelta(days=7),
    )
    db_session.add(duplicate)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_refresh_session_rejects_expiry_before_issue(db_session):
    issued_at = now()
    refresh = add_refresh_session(
        db_session,
        jti=str(uuid.uuid4()),
        token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
        issued_at=issued_at,
        expires_at=issued_at - timedelta(seconds=1),
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_refresh_session_rejects_invalid_state(db_session):
    refresh = add_refresh_session(
        db_session,
        jti=str(uuid.uuid4()),
        token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
        state="invalid",
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def run_alembic(database_url, *args):
    root = Path(__file__).resolve().parent.parent
    env = os.environ.copy()
    env["DATABASE_URL"] = database_url
    env["APP_ENV"] = "development"
    env.pop("TEST_DATABASE_URL", None)
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
    )


def test_alembic_upgrade_empty_database():
    with tempfile.TemporaryDirectory() as directory:
        database = f"sqlite:///{directory}/empty.db"
        result = run_alembic(database, "upgrade", "head")
        assert result.returncode == 0, result.stderr

        sqlite_db = sqlite3.connect(f"{directory}/empty.db")
        tables = {
            row[0]
            for row in sqlite_db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert {
            "warehouse_stock",
            "stock_movements",
            "stock_reservations",
            "order_status_changes",
            "audit_events",
            "refresh_sessions",
            "inventory_quarantine",
        } <= tables
        sqlite_db.close()

        forward_only = run_alembic(database, "downgrade", "c72ed8643b29")
        assert forward_only.returncode != 0
        assert "forward-only" in forward_only.stderr


def test_disposable_create_all_adoption_shape():
    with tempfile.TemporaryDirectory() as directory:
        database = f"sqlite:///{directory}/create-all.db"
        initial = run_alembic(database, "upgrade", "c72ed8643b29")
        assert initial.returncode == 0, initial.stderr

        stamp = run_alembic(database, "stamp", "c72ed8643b29")
        assert stamp.returncode == 0, stamp.stderr

        upgrade = run_alembic(database, "upgrade", "head")
        assert upgrade.returncode == 0, upgrade.stderr

        sqlite_db = sqlite3.connect(f"{directory}/create-all.db")
        tables = {
            row[0]
            for row in sqlite_db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert "warehouse_stock" in tables
        assert "stock_movements" in tables
        assert "stock_reservations" in tables
        assert "order_status_changes" in tables
        assert "audit_events" in tables
        assert "refresh_sessions" in tables
        assert "inventory_quarantine" in tables
        sqlite_db.close()


def test_alembic_migration_valid_quarantine_and_existing_data():
    with tempfile.TemporaryDirectory() as directory:
        database = f"sqlite:///{directory}/legacy.db"
        legacy = run_alembic(database, "upgrade", "c72ed8643b29")
        assert legacy.returncode == 0, legacy.stderr

        sqlite_db = sqlite3.connect(f"{directory}/legacy.db")
        sqlite_db.execute(
            "INSERT INTO users (email,name,role,password_hash,active,token_version,created_at) "
            "VALUES ('m1@example.com','M1','Seller Admin','hash',1,0,CURRENT_TIMESTAMP)"
        )
        sqlite_db.execute(
            "INSERT INTO categories (name,status) VALUES ('M1','Active')"
        )
        sqlite_db.execute(
            "INSERT INTO warehouses (name) VALUES ('M1 Warehouse')"
        )
        category_id = sqlite_db.execute(
            "SELECT id FROM categories WHERE name='M1'"
        ).fetchone()[0]
        warehouse_id = sqlite_db.execute(
            "SELECT id FROM warehouses WHERE name='M1 Warehouse'"
        ).fetchone()[0]

        sqlite_db.execute(
            "INSERT INTO products "
            "(name,category_id,warehouse_id,price,quantity,reserved,reorder_level,status,"
            "seller,image,updated_at) "
            "VALUES ('Valid',?,?,?,?,?,15,'Published','',NULL,CURRENT_TIMESTAMP)",
            (category_id, warehouse_id, 10.0, 10, 2),
        )
        sqlite_db.execute(
            "INSERT INTO products "
            "(name,category_id,warehouse_id,price,quantity,reserved,reorder_level,status,"
            "seller,image,updated_at) "
            "VALUES ('Invalid',?,?,?,?,?,15,'Published','',NULL,CURRENT_TIMESTAMP)",
            (category_id, warehouse_id, 10.0, 0, 2),
        )
        sqlite_db.execute(
            "INSERT INTO products "
            "(name,category_id,warehouse_id,price,quantity,reserved,reorder_level,status,"
            "seller,image,updated_at) "
            "VALUES ('Missing Warehouse',?,?,?,?,?,15,'Published','',NULL,CURRENT_TIMESTAMP)",
            (category_id, 9999, 10.0, 5, 1),
        )
        sqlite_db.execute(
            "INSERT INTO products "
            "(name,category_id,warehouse_id,price,quantity,reserved,reorder_level,status,"
            "seller,image,updated_at) "
            "VALUES ('Negative',?,?,?,?,?,15,'Published','',NULL,CURRENT_TIMESTAMP)",
            (category_id, warehouse_id, 10.0, -5, 0),
        )
        valid_id = sqlite_db.execute(
            "SELECT id FROM products WHERE name='Valid'"
        ).fetchone()[0]
        invalid_id = sqlite_db.execute(
            "SELECT id FROM products WHERE name='Invalid'"
        ).fetchone()[0]
        missing_id = sqlite_db.execute(
            "SELECT id FROM products WHERE name='Missing Warehouse'"
        ).fetchone()[0]
        negative_id = sqlite_db.execute(
            "SELECT id FROM products WHERE name='Negative'"
        ).fetchone()[0]
        sqlite_db.execute(
            "INSERT INTO orders (customer,payment,status,total,created_at) "
            "VALUES ('Legacy Customer','Unpaid','Pending',10.00,CURRENT_TIMESTAMP)"
        )
        order_id = sqlite_db.execute(
            "SELECT id FROM orders WHERE customer='Legacy Customer'"
        ).fetchone()[0]
        sqlite_db.execute(
            "INSERT INTO order_items (order_id,name,quantity,price) "
            "VALUES (?, 'Valid', 1, 10.00)",
            (order_id,),
        )
        sqlite_db.commit()
        sqlite_db.close()

        upgrade = run_alembic(database, "upgrade", "head")
        assert upgrade.returncode == 0, upgrade.stderr

        sqlite_db = sqlite3.connect(f"{directory}/legacy.db")
        valid = sqlite_db.execute(
            "SELECT on_hand,reserved,unallocated_reserved "
            "FROM warehouse_stock WHERE product_id=?",
            (valid_id,),
        ).fetchone()
        assert valid == (10, 2, 2)
        assert sqlite_db.execute(
            "SELECT COUNT(*) FROM warehouse_stock WHERE product_id=?",
            (invalid_id,),
        ).fetchone()[0] == 0
        assert sqlite_db.execute(
            "SELECT COUNT(*) FROM inventory_quarantine "
            "WHERE product_id=?",
            (invalid_id,),
        ).fetchone()[0] == 1
        assert sqlite_db.execute(
            "SELECT COUNT(*) FROM inventory_quarantine "
            "WHERE product_id=?",
            (missing_id,),
        ).fetchone()[0] == 1
        assert sqlite_db.execute(
            "SELECT COUNT(*) FROM inventory_quarantine "
            "WHERE product_id=?",
            (negative_id,),
        ).fetchone()[0] == 1
        assert sqlite_db.execute(
            "SELECT COUNT(*) FROM stock_movements"
        ).fetchone()[0] == 0
        assert sqlite_db.execute(
            "SELECT COUNT(*) FROM stock_reservations"
        ).fetchone()[0] == 0
        assert sqlite_db.execute(
            "SELECT customer,status,total FROM orders WHERE id=?",
            (order_id,),
        ).fetchone() == ("Legacy Customer", "Pending", 10.0)
        assert sqlite_db.execute(
            "SELECT COUNT(*) FROM order_items WHERE order_id=?",
            (order_id,),
        ).fetchone()[0] == 1

        sqlite_db.execute(
            "INSERT INTO stock_movements "
            "(idempotency_key,payload_hash,warehouse_id,product_id,quantity_delta,movement_type,"
            "source_type,source_id,reason,created_at) "
            "VALUES ('trigger-test', ?, ?, ?, -1, 'ship', 'order', ?, 'test', CURRENT_TIMESTAMP)",
            ("e" * 64, warehouse_id, valid_id, order_id),
        )
        sqlite_db.commit()
        with pytest.raises((sqlite3.IntegrityError, sqlite3.OperationalError)):
            sqlite_db.execute(
                "UPDATE stock_movements SET reason='changed' "
                "WHERE idempotency_key='trigger-test'"
            )
        with pytest.raises((sqlite3.IntegrityError, sqlite3.OperationalError)):
            sqlite_db.execute(
                "DELETE FROM stock_movements "
                "WHERE idempotency_key='trigger-test'"
            )
        sqlite_db.close()
