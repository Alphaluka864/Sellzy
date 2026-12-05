import concurrent.futures
import sqlite3
import tempfile
import threading
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.db import Base, get_db
from app.inventory import (
    InventoryAdjustmentError,
    adjustment_payload_hash,
    adjust_stock,
)
from app.main import app
from app.models import (
    Category,
    InventoryQuarantine,
    Product,
    StockMovement,
    StockReservation,
    User,
    Warehouse,
    WarehouseStock,
)
from app.security import make_token


@pytest.fixture
def db_factory():
    with tempfile.TemporaryDirectory() as directory:
        engine = create_engine(f"sqlite:///{directory}/inventory.db", connect_args={"check_same_thread": False})

        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")

        Base.metadata.create_all(engine)
        factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        try:
            yield factory
        finally:
            engine.dispose()


def make_records(
    db,
    *,
    on_hand=10,
    reserved=3,
    unallocated_reserved=None,
    role="Inventory Clerk",
    with_stock=True,
):
    suffix = uuid.uuid4().hex
    category = Category(name=f"Adjustment category {suffix}")
    warehouse = Warehouse(name=f"Adjustment warehouse {suffix}")
    actor = User(
        email=f"{suffix}@example.test",
        name="Inventory Actor",
        role=role,
        password_hash="test-hash",
    )
    db.add_all([category, warehouse, actor])
    db.flush()
    product = Product(
        name=f"Adjustment product {suffix}",
        category_id=category.id,
        warehouse_id=warehouse.id,
        price=10,
        quantity=on_hand,
        reserved=reserved,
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
            unallocated_reserved=reserved if unallocated_reserved is None else unallocated_reserved,
        )
        db.add(stock)
    db.commit()
    return actor, product, warehouse, stock


def call_adjust(db, actor, product, warehouse, *, delta=2, key=None, reason="Cycle count"):
    return adjust_stock(
        db,
        product_id=product.id,
        warehouse_id=warehouse.id,
        quantity_delta=delta,
        reason=reason,
        idempotency_key=key or uuid.uuid4().hex,
        actor=actor,
    )


def assert_invariants(stock):
    assert 0 <= stock.unallocated_reserved <= stock.reserved <= stock.on_hand


def test_positive_adjustment_updates_stock_and_records_actor(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(db)

    movement = call_adjust(db, actor, product, warehouse, delta=4)

    db.refresh(stock)
    assert stock.on_hand == 14
    assert stock.reserved == stock.unallocated_reserved == 3
    assert stock.version == 1
    assert movement.quantity_delta == 4
    assert movement.actor_id == actor.id
    assert movement.actor_role == "Inventory Clerk"
    assert db.scalar(select(func.count(StockMovement.id))) == 1
    assert_invariants(stock)
    db.close()


def test_adjustment_rejects_another_warehouse_without_changing_stock(db_factory):
    db = db_factory()
    actor, product, assigned_warehouse, assigned_stock = make_records(db)
    other_warehouse = Warehouse(name=f"Other warehouse {uuid.uuid4().hex}")
    db.add(other_warehouse)
    db.flush()
    other_stock = WarehouseStock(
        product_id=product.id,
        warehouse_id=other_warehouse.id,
        on_hand=7,
        reserved=1,
        unallocated_reserved=1,
    )
    db.add(other_stock)
    db.commit()
    assigned_warehouse_id = assigned_warehouse.id
    other_warehouse_id = other_warehouse.id

    with pytest.raises(InventoryAdjustmentError) as error:
        adjust_stock(
            db,
            product_id=product.id,
            warehouse_id=other_warehouse_id,
            quantity_delta=2,
            reason="Cycle count",
            idempotency_key=uuid.uuid4().hex,
            actor=actor,
        )

    db.refresh(assigned_stock)
    db.refresh(other_stock)
    assert error.value.status_code == 409
    assert "assigned warehouse" in error.value.detail
    assert assigned_stock.on_hand == 10
    assert other_stock.on_hand == 7
    assert db.scalar(select(func.count(StockMovement.id))) == 0
    assert db.scalar(
        select(func.count(WarehouseStock.id)).where(
            WarehouseStock.product_id == product.id,
            WarehouseStock.warehouse_id == assigned_warehouse_id,
        )
    ) == 1
    assert db.scalar(
        select(func.count(WarehouseStock.id)).where(
            WarehouseStock.product_id == product.id,
            WarehouseStock.warehouse_id == other_warehouse_id,
        )
    ) == 1
    db.close()


def test_mismatched_adjustment_does_not_create_warehouse_stock(db_factory):
    db = db_factory()
    actor, product, _, assigned_stock = make_records(db)
    other_warehouse = Warehouse(name=f"Other warehouse {uuid.uuid4().hex}")
    db.add(other_warehouse)
    db.commit()

    with pytest.raises(InventoryAdjustmentError) as error:
        adjust_stock(
            db,
            product_id=product.id,
            warehouse_id=other_warehouse.id,
            quantity_delta=2,
            reason="Cycle count",
            idempotency_key=uuid.uuid4().hex,
            actor=actor,
        )

    db.refresh(assigned_stock)
    assert error.value.status_code == 409
    assert assigned_stock.on_hand == 10
    assert db.scalar(select(func.count(StockMovement.id))) == 0
    assert db.scalar(
        select(func.count(WarehouseStock.id)).where(
            WarehouseStock.product_id == product.id,
            WarehouseStock.warehouse_id == other_warehouse.id,
        )
    ) == 0
    db.close()


def test_adjustment_rechecks_assignment_when_product_is_stale_in_session(db_factory):
    db = db_factory()
    actor, product, assigned_warehouse, stock = make_records(db)
    other_warehouse = Warehouse(name=f"Other warehouse {uuid.uuid4().hex}")
    db.add(other_warehouse)
    db.commit()
    product_id = product.id
    actor_id = actor.id
    other_warehouse_id = other_warehouse.id
    database_path = db.get_bind().url.database

    connection = sqlite3.connect(database_path)
    connection.execute(
        "UPDATE products SET warehouse_id=? WHERE id=?",
        (other_warehouse_id, product_id),
    )
    connection.commit()
    connection.close()

    assert product.warehouse_id == assigned_warehouse.id
    with pytest.raises(InventoryAdjustmentError) as error:
        adjust_stock(
            db,
            product_id=product_id,
            warehouse_id=assigned_warehouse.id,
            quantity_delta=1,
            reason="Cycle count",
            idempotency_key=uuid.uuid4().hex,
            actor=db.get(User, actor_id),
        )

    db.refresh(stock)
    assert error.value.status_code == 409
    assert stock.on_hand == 10
    assert db.scalar(select(func.count(StockMovement.id))) == 0
    db.close()


def test_adjustment_rejects_missing_product(db_factory):
    db = db_factory()
    actor, product, warehouse, _ = make_records(db)

    with pytest.raises(InventoryAdjustmentError) as error:
        adjust_stock(
            db,
            product_id=product.id + 1000,
            warehouse_id=warehouse.id,
            quantity_delta=1,
            reason="Cycle count",
            idempotency_key=uuid.uuid4().hex,
            actor=actor,
        )

    assert error.value.status_code == 404
    assert error.value.detail == "Product not found"
    assert db.scalar(select(func.count(StockMovement.id))) == 0
    db.close()


def test_adjustment_rejects_invalid_product_warehouse_relationship(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(db)
    product_id = product.id
    actor_id = actor.id
    warehouse_id = warehouse.id
    stock_id = stock.id
    database_path = db.get_bind().url.database
    db.close()

    connection = sqlite3.connect(database_path)
    connection.execute("PRAGMA foreign_keys=OFF")
    connection.execute(
        "UPDATE products SET warehouse_id=? WHERE id=?",
        (warehouse_id + 1000, product_id),
    )
    connection.commit()
    connection.close()

    db = db_factory()
    actor = db.get(User, actor_id)
    stock = db.get(WarehouseStock, stock_id)
    with pytest.raises(InventoryAdjustmentError) as error:
        adjust_stock(
            db,
            product_id=product_id,
            warehouse_id=warehouse_id,
            quantity_delta=1,
            reason="Cycle count",
            idempotency_key=uuid.uuid4().hex,
            actor=actor,
        )

    db.refresh(stock)
    assert error.value.status_code == 409
    assert error.value.detail == "Product's assigned warehouse is unavailable"
    assert stock.on_hand == 10
    assert db.scalar(select(func.count(StockMovement.id))) == 0
    db.close()


def test_negative_adjustment_preserves_reserved_quantities(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(db, on_hand=10, reserved=3)

    call_adjust(db, actor, product, warehouse, delta=-4)

    db.refresh(stock)
    assert stock.on_hand == 6
    assert stock.reserved == stock.unallocated_reserved == 3
    assert_invariants(stock)
    db.close()


def test_adjustment_cannot_reduce_stock_below_reserved(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(db)

    with pytest.raises(InventoryAdjustmentError) as error:
        call_adjust(db, actor, product, warehouse, delta=-8)

    db.refresh(stock)
    assert error.value.status_code == 409
    assert stock.on_hand == 10
    assert db.scalar(select(func.count(StockMovement.id))) == 0
    db.close()


def test_adjustment_cannot_make_stock_negative(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(db, on_hand=3, reserved=0)

    with pytest.raises(InventoryAdjustmentError) as error:
        call_adjust(db, actor, product, warehouse, delta=-4)

    db.refresh(stock)
    assert error.value.status_code == 409
    assert stock.on_hand == 3
    assert db.scalar(select(func.count(StockMovement.id))) == 0
    db.close()


def test_quarantined_inventory_is_rejected(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(db)
    db.add(
        InventoryQuarantine(
            product_id=product.id,
            warehouse_id=warehouse.id,
            legacy_on_hand=10,
            legacy_reserved=3,
            reason="Legacy data is inconsistent",
            migration_revision="9f4d2a1c6b7e",
        )
    )
    db.commit()

    with pytest.raises(InventoryAdjustmentError) as error:
        call_adjust(db, actor, product, warehouse)

    db.refresh(stock)
    assert error.value.status_code == 409
    assert stock.on_hand == 10
    assert db.scalar(select(func.count(StockMovement.id))) == 0
    db.close()


def test_unreconciled_owned_reservations_are_rejected(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(
        db, reserved=3, unallocated_reserved=0
    )

    with pytest.raises(InventoryAdjustmentError) as error:
        call_adjust(db, actor, product, warehouse)

    db.refresh(stock)
    assert error.value.status_code == 409
    assert stock.on_hand == 10
    assert db.scalar(select(func.count(StockMovement.id))) == 0
    db.close()


def test_reconciled_owned_reservations_allow_adjustment(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(
        db, reserved=3, unallocated_reserved=1
    )
    db.add(
        StockReservation(
            idempotency_key=uuid.uuid4().hex,
            payload_hash="a" * 64,
            warehouse_id=warehouse.id,
            product_id=product.id,
            quantity=2,
            state="Active",
        )
    )
    db.commit()

    call_adjust(db, actor, product, warehouse, delta=1)

    db.refresh(stock)
    assert stock.on_hand == 11
    assert stock.reserved - stock.unallocated_reserved == 2
    assert_invariants(stock)
    db.close()


def test_missing_stock_record_is_rejected(db_factory):
    db = db_factory()
    actor, product, warehouse, _ = make_records(db, with_stock=False)

    with pytest.raises(InventoryAdjustmentError) as error:
        call_adjust(db, actor, product, warehouse)

    assert error.value.status_code == 404
    db.close()


@pytest.mark.parametrize("delta", [0, True, 1.5])
def test_invalid_delta_types_and_zero_are_rejected(db_factory, delta):
    db = db_factory()
    actor, product, warehouse, _ = make_records(db)

    with pytest.raises(InventoryAdjustmentError) as error:
        call_adjust(db, actor, product, warehouse, delta=delta)

    assert error.value.status_code == 422
    db.close()


def test_blank_reason_is_rejected(db_factory):
    db = db_factory()
    actor, product, warehouse, _ = make_records(db)

    with pytest.raises(InventoryAdjustmentError) as error:
        call_adjust(db, actor, product, warehouse, reason="   ")

    assert error.value.status_code == 422
    db.close()


def test_missing_idempotency_key_is_rejected(db_factory):
    db = db_factory()
    actor, product, warehouse, _ = make_records(db)

    with pytest.raises(InventoryAdjustmentError) as error:
        call_adjust(db, actor, product, warehouse, key=" ")

    assert error.value.status_code == 422
    db.close()


def test_adjustment_payload_hash_is_deterministic():
    first = adjustment_payload_hash(
        product_id=12,
        warehouse_id=4,
        quantity_delta=-3,
        reason=" Cycle count ",
    )
    second = adjustment_payload_hash(
        product_id=12,
        warehouse_id=4,
        quantity_delta=-3,
        reason="Cycle count",
    )

    assert first == second
    assert len(first) == 64
    assert first != adjustment_payload_hash(
        product_id=12,
        warehouse_id=4,
        quantity_delta=-2,
        reason="Cycle count",
    )
    assert first != adjustment_payload_hash(
        product_id=13,
        warehouse_id=4,
        quantity_delta=-3,
        reason="Cycle count",
    )
    assert first != adjustment_payload_hash(
        product_id=12,
        warehouse_id=5,
        quantity_delta=-3,
        reason="Cycle count",
    )
    assert first != adjustment_payload_hash(
        product_id=12,
        warehouse_id=4,
        quantity_delta=-3,
        reason="Damaged goods",
    )


def test_matching_idempotency_replay_returns_original_movement(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(db)
    key = uuid.uuid4().hex

    first = call_adjust(db, actor, product, warehouse, key=key, reason=" Cycle count ")
    replay = call_adjust(db, actor, product, warehouse, key=key, reason="Cycle count")

    db.refresh(stock)
    assert replay.id == first.id
    assert stock.on_hand == 12
    assert db.scalar(select(func.count(StockMovement.id))) == 1
    assert_invariants(stock)
    db.close()


def test_conflicting_idempotency_payload_is_rejected(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(db)
    key = uuid.uuid4().hex
    call_adjust(db, actor, product, warehouse, key=key)

    with pytest.raises(InventoryAdjustmentError) as error:
        call_adjust(db, actor, product, warehouse, delta=3, key=key)

    db.refresh(stock)
    assert error.value.status_code == 409
    assert stock.on_hand == 12
    assert db.scalar(select(func.count(StockMovement.id))) == 1
    db.close()


def test_changed_reason_with_same_idempotency_key_is_rejected(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(db)
    key = uuid.uuid4().hex
    call_adjust(db, actor, product, warehouse, key=key)

    with pytest.raises(InventoryAdjustmentError) as error:
        call_adjust(db, actor, product, warehouse, key=key, reason="Damage correction")

    db.refresh(stock)
    assert error.value.status_code == 409
    assert stock.on_hand == 12
    assert db.scalar(select(func.count(StockMovement.id))) == 1
    db.close()


def test_movement_insert_failure_rolls_back_stock_update(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(db)
    db.execute(
        text(
            "CREATE TRIGGER reject_test_adjustment BEFORE INSERT ON stock_movements "
            "BEGIN SELECT RAISE(ABORT, 'test movement failure'); END"
        )
    )
    db.commit()

    with pytest.raises(IntegrityError):
        call_adjust(db, actor, product, warehouse)

    db.refresh(stock)
    assert stock.on_hand == 10
    assert db.scalar(select(func.count(StockMovement.id))) == 0
    db.close()


def test_concurrent_duplicate_adjustments_create_one_movement(db_factory):
    setup = db_factory()
    actor, product, warehouse, stock = make_records(setup)
    values = (actor.id, product.id, warehouse.id)
    setup.close()
    key = uuid.uuid4().hex
    barrier = threading.Barrier(2)

    def worker():
        db = db_factory()
        try:
            user = db.get(User, values[0])
            prod = db.get(Product, values[1])
            wh = db.get(Warehouse, values[2])
            barrier.wait(timeout=5)
            return call_adjust(db, user, prod, wh, delta=-4, key=key).id
        finally:
            db.close()

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: worker(), range(2)))

    verify = db_factory()
    persisted = verify.get(WarehouseStock, stock.id)
    assert results[0] == results[1]
    assert persisted.on_hand == 6
    assert verify.scalar(select(func.count(StockMovement.id))) == 1
    assert_invariants(persisted)
    verify.close()


def test_adjustment_endpoint_requires_stock_permission_and_returns_movement(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(db, role="Inventory Clerk")
    factory = db_factory

    def override_get_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    body = {
        "warehouse_id": warehouse.id,
        "quantity_delta": 2,
        "reason": "Cycle count",
    }
    try:
        denied_actor = User(
            email=f"support-{uuid.uuid4().hex}@example.test",
            name="Support Actor",
            role="Support",
            password_hash="test-hash",
        )
        db.add(denied_actor)
        db.commit()
        denied = client.post(
            f"/api/inventory/{product.id}/adjustments",
            headers={"Authorization": f"Bearer {make_token(denied_actor.id, 'access')}", "Idempotency-Key": uuid.uuid4().hex},
            json=body,
        )
        assert denied.status_code == 403

        response = client.post(
            f"/api/inventory/{product.id}/adjustments",
            headers={"Authorization": f"Bearer {make_token(actor.id, 'access')}", "Idempotency-Key": uuid.uuid4().hex},
            json=body,
        )
        assert response.status_code == 200
        assert response.json()["actor_id"] == actor.id
        assert response.json()["quantity_delta"] == 2
        assert response.json()["payload_hash"] == adjustment_payload_hash(
            product_id=product.id,
            warehouse_id=warehouse.id,
            quantity_delta=2,
            reason="Cycle count",
        )
        db.refresh(stock)
        assert stock.on_hand == 12
    finally:
        if previous is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous
        db.close()


def test_adjustment_endpoint_rejects_boolean_and_float_delta(db_factory):
    db = db_factory()
    actor, product, warehouse, _ = make_records(db)

    def override_get_db():
        session = db_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    headers = {
        "Authorization": f"Bearer {make_token(actor.id, 'access')}",
        "Idempotency-Key": uuid.uuid4().hex,
    }
    try:
        base = {"warehouse_id": warehouse.id, "reason": "Cycle count"}
        assert client.post(f"/api/inventory/{product.id}/adjustments", headers=headers, json={**base, "quantity_delta": True}).status_code == 422
        headers["Idempotency-Key"] = uuid.uuid4().hex
        assert client.post(f"/api/inventory/{product.id}/adjustments", headers=headers, json={**base, "quantity_delta": 1.5}).status_code == 422
    finally:
        app.dependency_overrides.pop(get_db, None)
        db.close()


def test_adjustment_endpoint_requires_reason_and_idempotency_key(db_factory):
    db = db_factory()
    actor, product, warehouse, _ = make_records(db)

    def override_get_db():
        session = db_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    headers = {"Authorization": f"Bearer {make_token(actor.id, 'access')}"}
    base = {"warehouse_id": warehouse.id, "quantity_delta": 1}
    try:
        missing_reason = client.post(
            f"/api/inventory/{product.id}/adjustments",
            headers={**headers, "Idempotency-Key": uuid.uuid4().hex},
            json=base,
        )
        assert missing_reason.status_code == 422

        missing_key = client.post(
            f"/api/inventory/{product.id}/adjustments",
            headers=headers,
            json={**base, "reason": "Cycle count"},
        )
        assert missing_key.status_code == 422
    finally:
        app.dependency_overrides.pop(get_db, None)
        db.close()


def test_adjustment_endpoint_maps_idempotency_conflict_to_http_409(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(db)

    def override_get_db():
        session = db_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    key = uuid.uuid4().hex
    headers = {
        "Authorization": f"Bearer {make_token(actor.id, 'access')}",
        "Idempotency-Key": key,
    }
    body = {
        "warehouse_id": warehouse.id,
        "quantity_delta": 2,
        "reason": "Cycle count",
    }
    try:
        first = client.post(f"/api/inventory/{product.id}/adjustments", headers=headers, json=body)
        replay = client.post(f"/api/inventory/{product.id}/adjustments", headers=headers, json=body)
        conflict = client.post(
            f"/api/inventory/{product.id}/adjustments",
            headers=headers,
            json={**body, "quantity_delta": 3},
        )
        reason_conflict = client.post(
            f"/api/inventory/{product.id}/adjustments",
            headers=headers,
            json={**body, "reason": "Damage correction"},
        )
        supplied_hash = client.post(
            f"/api/inventory/{product.id}/adjustments",
            headers=headers,
            json={**body, "payload_hash": "0" * 64},
        )

        assert first.status_code == replay.status_code == 200
        assert first.json() == replay.json()
        assert conflict.status_code == 409
        assert reason_conflict.status_code == 409
        assert supplied_hash.status_code == 422
        db.refresh(stock)
        assert stock.on_hand == 12
        assert db.scalar(select(func.count(StockMovement.id))) == 1
    finally:
        app.dependency_overrides.pop(get_db, None)
        db.close()


def test_adjustment_endpoint_rejects_unassigned_warehouse(db_factory):
    db = db_factory()
    actor, product, assigned_warehouse, stock = make_records(db)
    other_warehouse = Warehouse(name=f"Other warehouse {uuid.uuid4().hex}")
    db.add(other_warehouse)
    db.commit()

    def override_get_db():
        session = db_factory()
        try:
            yield session
        finally:
            session.close()

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    try:
        response = client.post(
            f"/api/inventory/{product.id}/adjustments",
            headers={
                "Authorization": f"Bearer {make_token(actor.id, 'access')}",
                "Idempotency-Key": uuid.uuid4().hex,
            },
            json={
                "warehouse_id": other_warehouse.id,
                "quantity_delta": 2,
                "reason": "Cycle count",
            },
        )

        assert response.status_code == 409
        assert "assigned warehouse" in response.json()["detail"]
        db.refresh(stock)
        assert stock.on_hand == 10
        assert db.scalar(select(func.count(StockMovement.id))) == 0
    finally:
        if previous is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous
        db.close()
