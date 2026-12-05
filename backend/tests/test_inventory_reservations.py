import concurrent.futures
import sqlite3
import tempfile
import threading
import uuid

import pytest
from sqlalchemy import create_engine, event, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.inventory import (
    InventoryAdjustmentError,
    consume_stock_reservation,
    reservation_consumption_payload_hash,
    reservation_payload_hash,
    release_stock_reservation,
    reserve_stock,
)
from app.models import (
    Category,
    InventoryQuarantine,
    Order,
    Product,
    StockMovement,
    StockReservation,
    User,
    Warehouse,
    WarehouseStock,
)


@pytest.fixture
def db_factory():
    with tempfile.TemporaryDirectory() as directory:
        engine = create_engine(
            f"sqlite:///{directory}/reservations.db",
            connect_args={"check_same_thread": False, "timeout": 30},
        )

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
    reserved=0,
    unallocated_reserved=0,
):
    suffix = uuid.uuid4().hex
    category = Category(name=f"Reservation category {suffix}")
    warehouse = Warehouse(name=f"Reservation warehouse {suffix}")
    actor = User(
        email=f"{suffix}@example.test",
        name="Reservation Actor",
        role="Inventory Clerk",
        password_hash="test-hash",
    )
    db.add_all([category, warehouse, actor])
    db.flush()
    product = Product(
        name=f"Reservation product {suffix}",
        category_id=category.id,
        warehouse_id=warehouse.id,
        price=10,
    )
    db.add(product)
    db.flush()
    stock = WarehouseStock(
        product_id=product.id,
        warehouse_id=warehouse.id,
        on_hand=on_hand,
        reserved=reserved,
        unallocated_reserved=unallocated_reserved,
    )
    db.add(stock)
    db.commit()
    return actor, product, warehouse, stock


def make_reservation(db, actor, product, warehouse, *, quantity, state="Active"):
    reservation = StockReservation(
        idempotency_key=f"release-{uuid.uuid4().hex}",
        payload_hash=reservation_payload_hash(
            product_id=product.id,
            warehouse_id=warehouse.id,
            quantity=quantity,
            created_by=actor.id,
        ),
        warehouse_id=warehouse.id,
        product_id=product.id,
        quantity=quantity,
        state=state,
        created_by=actor.id,
    )
    db.add(reservation)
    db.commit()
    return reservation


def test_reservation_payload_hash_is_deterministic_and_semantic():
    first = reservation_payload_hash(
        product_id=12,
        warehouse_id=4,
        quantity=3,
        created_by=7,
    )
    same = reservation_payload_hash(
        product_id=12,
        warehouse_id=4,
        quantity=3,
        created_by=7,
    )

    assert first == same
    assert len(first) == 64
    assert first != reservation_payload_hash(
        product_id=12,
        warehouse_id=4,
        quantity=4,
        created_by=7,
    )
    assert first != reservation_payload_hash(
        product_id=12,
        warehouse_id=4,
        quantity=3,
        created_by=8,
    )
    assert first != reservation_payload_hash(
        product_id=12,
        warehouse_id=5,
        quantity=3,
        created_by=7,
    )
    assert first != reservation_payload_hash(
        product_id=12,
        warehouse_id=4,
        quantity=3,
        created_by=None,
    )


def test_reservation_increments_reserved_and_persists_expected_fields(db_factory):
    db = db_factory()
    actor, product, warehouse, _ = make_records(
        db,
        on_hand=10,
        reserved=3,
        unallocated_reserved=1,
    )
    existing = StockReservation(
        idempotency_key=f"existing-{uuid.uuid4().hex}",
        payload_hash=reservation_payload_hash(
            product_id=product.id,
            warehouse_id=warehouse.id,
            quantity=2,
            created_by=actor.id,
        ),
        warehouse_id=warehouse.id,
        product_id=product.id,
        quantity=2,
        state="Active",
        created_by=actor.id,
    )
    db.add(existing)
    db.commit()

    reservation = reserve_stock(
        db,
        product_id=product.id,
        quantity=4,
        idempotency_key=uuid.uuid4().hex,
        created_by=actor.id,
    )
    reservation_id = reservation.id
    product_id = product.id
    warehouse_id = warehouse.id
    actor_id = actor.id
    db.close()

    verify = db_factory()
    persisted = verify.get(StockReservation, reservation_id)
    stock = verify.scalar(
        select(WarehouseStock).where(
            WarehouseStock.product_id == product_id,
            WarehouseStock.warehouse_id == warehouse_id,
        )
    )
    active_total = verify.scalar(
        select(func.coalesce(func.sum(StockReservation.quantity), 0)).where(
            StockReservation.product_id == product_id,
            StockReservation.warehouse_id == warehouse_id,
            StockReservation.state == "Active",
        )
    )
    assert persisted.state == "Active"
    assert persisted.product_id == product_id
    assert persisted.warehouse_id == warehouse_id
    assert persisted.quantity == 4
    assert persisted.created_by == actor_id
    assert persisted.order_id is None
    assert persisted.order_item_id is None
    assert persisted.expires_at is None
    assert stock.on_hand == 10
    assert stock.reserved == 7
    assert stock.unallocated_reserved == 1
    assert stock.reserved - stock.unallocated_reserved == active_total == 6
    assert verify.scalar(select(func.count(StockMovement.id))) == 0
    verify.close()


def test_reservation_without_creator_persists_null_attribution(db_factory):
    db = db_factory()
    _, product, warehouse, _ = make_records(db)

    reservation = reserve_stock(
        db,
        product_id=product.id,
        quantity=1,
        idempotency_key=uuid.uuid4().hex,
    )
    reservation_id = reservation.id
    db.close()

    verify = db_factory()
    persisted = verify.get(StockReservation, reservation_id)
    assert persisted.created_by is None
    assert persisted.warehouse_id == warehouse.id
    verify.close()


def test_reservation_does_not_commit_unrelated_pending_order_changes(db_factory):
    db = db_factory()
    _, product, _, stock = make_records(db)
    pending_order = Order(customer="Pending order", total=12)
    db.add(pending_order)
    db.flush()

    with pytest.raises(InventoryAdjustmentError) as error:
        reserve_stock(
            db,
            product_id=product.id,
            quantity=1,
            idempotency_key=uuid.uuid4().hex,
        )

    assert error.value.status_code == 409
    assert "fresh session" in error.value.detail
    db.close()

    verify = db_factory()
    stock = verify.get(WarehouseStock, stock.id)
    assert stock.reserved == 0
    assert verify.scalar(select(func.count(Order.id))) == 0
    assert verify.scalar(select(func.count(StockReservation.id))) == 0
    verify.close()


@pytest.mark.parametrize("quantity", [0, -1, True, 2.0, "2"])
def test_reservation_rejects_invalid_quantity(db_factory, quantity):
    db = db_factory()
    _, product, _, stock = make_records(db)

    with pytest.raises(InventoryAdjustmentError) as error:
        reserve_stock(
            db,
            product_id=product.id,
            quantity=quantity,
            idempotency_key=uuid.uuid4().hex,
        )

    assert error.value.status_code == 422
    db.refresh(stock)
    assert stock.reserved == 0
    assert db.scalar(select(func.count(StockReservation.id))) == 0
    db.close()


@pytest.mark.parametrize("key", ["", "  ", None, 123, "x" * 65])
def test_reservation_rejects_invalid_idempotency_key(db_factory, key):
    db = db_factory()
    _, product, _, _ = make_records(db)

    with pytest.raises(InventoryAdjustmentError) as error:
        reserve_stock(
            db,
            product_id=product.id,
            quantity=1,
            idempotency_key=key,
        )

    assert error.value.status_code == 422
    db.close()


def test_reservation_rejects_missing_product(db_factory):
    db = db_factory()
    actor, product, _, stock = make_records(db)

    with pytest.raises(InventoryAdjustmentError) as error:
        reserve_stock(
            db,
            product_id=product.id + 1000,
            quantity=1,
            idempotency_key=uuid.uuid4().hex,
            created_by=actor.id,
        )

    assert error.value.status_code == 404
    assert error.value.detail == "Product not found"
    db.refresh(stock)
    assert stock.reserved == 0
    assert db.scalar(select(func.count(StockReservation.id))) == 0
    db.close()


def test_reservation_rejects_invalid_assigned_warehouse(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(db)
    product_id = product.id
    warehouse_id = warehouse.id
    actor_id = actor.id
    stock_id = stock.id
    database_path = db.get_bind().url.database
    db.close()

    connection = sqlite3.connect(database_path)
    connection.execute(
        "UPDATE products SET warehouse_id=? WHERE id=?",
        (warehouse_id + 1000, product_id),
    )
    connection.commit()
    connection.close()

    db = db_factory()
    with pytest.raises(InventoryAdjustmentError) as error:
        reserve_stock(
            db,
            product_id=product_id,
            quantity=1,
            idempotency_key=uuid.uuid4().hex,
            created_by=actor_id,
        )

    assert error.value.status_code == 409
    assert error.value.detail == "Product's assigned warehouse is unavailable"
    db.close()
    db = db_factory()
    stock = db.get(WarehouseStock, stock_id)
    db.refresh(stock)
    assert stock.reserved == 0
    assert db.scalar(select(func.count(StockReservation.id))) == 0
    db.close()


def test_reservation_rejects_insufficient_available_stock(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(
        db,
        on_hand=5,
        reserved=2,
        unallocated_reserved=0,
    )
    owned = StockReservation(
        idempotency_key=f"owned-{uuid.uuid4().hex}",
        payload_hash=reservation_payload_hash(
            product_id=product.id,
            warehouse_id=warehouse.id,
            quantity=2,
            created_by=actor.id,
        ),
        warehouse_id=warehouse.id,
        product_id=product.id,
        quantity=2,
        state="Active",
        created_by=actor.id,
    )
    db.add(owned)
    db.commit()

    with pytest.raises(InventoryAdjustmentError) as error:
        reserve_stock(
            db,
            product_id=product.id,
            quantity=4,
            idempotency_key=uuid.uuid4().hex,
            created_by=actor.id,
        )

    assert error.value.status_code == 409
    db.refresh(stock)
    assert stock.on_hand == 5
    assert stock.reserved == 2
    assert db.scalar(select(func.count(StockReservation.id))) == 1
    db.close()


def test_reservation_rejects_quarantined_inventory(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(db)
    db.add(
        InventoryQuarantine(
            product_id=product.id,
            warehouse_id=warehouse.id,
            legacy_on_hand=10,
            legacy_reserved=0,
            reason="Legacy data needs review",
            migration_revision="9f4d2a1c6b7e",
        )
    )
    db.commit()

    with pytest.raises(InventoryAdjustmentError) as error:
        reserve_stock(
            db,
            product_id=product.id,
            quantity=1,
            idempotency_key=uuid.uuid4().hex,
            created_by=actor.id,
        )

    assert error.value.status_code == 409
    db.refresh(stock)
    assert stock.reserved == 0
    assert db.scalar(select(func.count(StockReservation.id))) == 0
    db.close()


def test_reservation_rejects_unreconciled_inventory(db_factory):
    db = db_factory()
    actor, product, _, stock = make_records(
        db,
        reserved=2,
        unallocated_reserved=0,
    )

    with pytest.raises(InventoryAdjustmentError) as error:
        reserve_stock(
            db,
            product_id=product.id,
            quantity=1,
            idempotency_key=uuid.uuid4().hex,
            created_by=actor.id,
        )

    assert error.value.status_code == 409
    db.refresh(stock)
    assert stock.reserved == 2
    assert db.scalar(select(func.count(StockReservation.id))) == 0
    db.close()


def test_matching_reservation_idempotency_key_replays_original(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(db)
    key = uuid.uuid4().hex

    first = reserve_stock(
        db,
        product_id=product.id,
        quantity=3,
        idempotency_key=key,
        created_by=actor.id,
    )
    replay = reserve_stock(
        db,
        product_id=product.id,
        quantity=3,
        idempotency_key=key,
        created_by=actor.id,
    )
    reservation_id = first.id
    product_id = product.id
    warehouse_id = warehouse.id
    db.close()

    verify = db_factory()
    persisted = verify.get(StockReservation, reservation_id)
    stock = verify.scalar(
        select(WarehouseStock).where(
            WarehouseStock.product_id == product_id,
            WarehouseStock.warehouse_id == warehouse_id,
        )
    )
    assert replay.id == persisted.id
    assert stock.reserved == 3
    assert verify.scalar(
        select(func.count(StockReservation.id)).where(
            StockReservation.idempotency_key == key
        )
    ) == 1
    assert verify.scalar(select(func.count(StockMovement.id))) == 0
    verify.close()


@pytest.mark.parametrize(
    ("quantity", "created_by"),
    [(4, 1), (3, None)],
)
def test_conflicting_reservation_idempotency_payload_rejected(
    db_factory, quantity, created_by
):
    db = db_factory()
    actor, product, _, stock = make_records(db)
    key = uuid.uuid4().hex
    reserve_stock(
        db,
        product_id=product.id,
        quantity=3,
        idempotency_key=key,
        created_by=actor.id,
    )

    with pytest.raises(InventoryAdjustmentError) as error:
        reserve_stock(
            db,
            product_id=product.id,
            quantity=quantity,
            idempotency_key=key,
            created_by=created_by,
        )

    assert error.value.status_code == 409
    db.refresh(stock)
    assert stock.reserved == 3
    assert db.scalar(select(func.count(StockReservation.id))) == 1
    db.close()


def test_reservation_insert_failure_rolls_back_reserved_increment(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(db)
    db.execute(
        text(
            "CREATE TRIGGER reject_test_reservation "
            "BEFORE INSERT ON stock_reservations "
            "BEGIN SELECT RAISE(ABORT, 'test reservation failure'); END"
        )
    )
    db.commit()
    product_id = product.id
    warehouse_id = warehouse.id
    actor_id = actor.id
    db.close()

    db = db_factory()
    with pytest.raises(IntegrityError):
        reserve_stock(
            db,
            product_id=product_id,
            quantity=3,
            idempotency_key=uuid.uuid4().hex,
            created_by=actor_id,
        )
    db.close()

    verify = db_factory()
    stock = verify.scalar(
        select(WarehouseStock).where(
            WarehouseStock.product_id == product_id,
            WarehouseStock.warehouse_id == warehouse_id,
        )
    )
    assert stock.on_hand == 10
    assert stock.reserved == 0
    assert verify.scalar(select(func.count(StockReservation.id))) == 0
    assert verify.scalar(select(func.count(StockMovement.id))) == 0
    verify.close()


def test_concurrent_duplicate_reservations_create_one_record(db_factory):
    setup = db_factory()
    actor, product, warehouse, stock = make_records(setup)
    values = actor.id, product.id, warehouse.id
    setup.close()
    key = uuid.uuid4().hex
    barrier = threading.Barrier(2)

    def worker():
        db = db_factory()
        try:
            barrier.wait(timeout=5)
            reservation = reserve_stock(
                db,
                product_id=values[1],
                quantity=4,
                idempotency_key=key,
                created_by=values[0],
            )
            return reservation.id
        finally:
            db.close()

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: worker(), range(2)))

    verify = db_factory()
    stock = verify.get(WarehouseStock, stock.id)
    assert results[0] == results[1]
    assert stock.reserved == 4
    assert verify.scalar(select(func.count(StockReservation.id))) == 1
    assert verify.scalar(select(func.count(StockMovement.id))) == 0
    verify.close()


def test_concurrent_distinct_reservations_cannot_oversubscribe(db_factory):
    setup = db_factory()
    actor, product, _, stock = make_records(setup, on_hand=10)
    actor_id, product_id, stock_id = actor.id, product.id, stock.id
    setup.close()
    barrier = threading.Barrier(2)

    def worker(key):
        db = db_factory()
        try:
            barrier.wait(timeout=5)
            reservation = reserve_stock(
                db,
                product_id=product_id,
                quantity=6,
                idempotency_key=key,
                created_by=actor_id,
            )
            return ("created", reservation.id)
        except InventoryAdjustmentError as error:
            return ("rejected", error.status_code)
        finally:
            db.close()

    keys = uuid.uuid4().hex, uuid.uuid4().hex
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(worker, keys))

    verify = db_factory()
    stock = verify.get(WarehouseStock, stock_id)
    assert sorted(result[0] for result in results) == ["created", "rejected"]
    assert next(result[1] for result in results if result[0] == "rejected") == 409
    assert stock.on_hand == 10
    assert stock.reserved == 6
    assert verify.scalar(
        select(func.coalesce(func.sum(StockReservation.quantity), 0)).where(
            StockReservation.product_id == product_id,
            StockReservation.state == "Active",
        )
    ) == stock.reserved
    assert verify.scalar(select(func.count(StockMovement.id))) == 0
    verify.close()


@pytest.mark.parametrize("reservation_id", [0, -1, True, 1.0, "1"])
def test_release_rejects_invalid_reservation_id(db_factory, reservation_id):
    db = db_factory()
    with pytest.raises(InventoryAdjustmentError) as error:
        release_stock_reservation(db, reservation_id=reservation_id)

    assert error.value.status_code == 422
    db.close()


def test_release_reservation_updates_projection_and_persists_timestamp(db_factory):
    db = db_factory()
    actor, product, warehouse, _ = make_records(
        db,
        on_hand=10,
        reserved=5,
        unallocated_reserved=2,
    )
    reservation = make_reservation(
        db,
        actor,
        product,
        warehouse,
        quantity=3,
    )

    released = release_stock_reservation(db, reservation_id=reservation.id)
    reservation_id = reservation.id
    db.close()

    verify = db_factory()
    persisted = verify.get(StockReservation, reservation_id)
    stock = verify.scalar(
        select(WarehouseStock).where(
            WarehouseStock.product_id == product.id,
            WarehouseStock.warehouse_id == warehouse.id,
        )
    )
    assert released.id == reservation_id
    assert persisted.state == "Released"
    assert persisted.released_at is not None
    assert persisted.released_at >= persisted.created_at
    assert stock.on_hand == 10
    assert stock.reserved == 2
    assert stock.unallocated_reserved == 2
    assert verify.scalar(select(func.count(StockMovement.id))) == 0
    verify.close()


def test_repeated_release_returns_original_reservation_without_decrementing_again(
    db_factory,
):
    db = db_factory()
    actor, product, warehouse, _ = make_records(db, on_hand=10, reserved=4)
    reservation = make_reservation(
        db,
        actor,
        product,
        warehouse,
        quantity=4,
    )

    first = release_stock_reservation(db, reservation_id=reservation.id)
    first_released_at = first.released_at
    replay = release_stock_reservation(db, reservation_id=reservation.id)
    reservation_id = reservation.id
    db.close()

    verify = db_factory()
    persisted = verify.get(StockReservation, reservation_id)
    stock = verify.scalar(
        select(WarehouseStock).where(
            WarehouseStock.product_id == product.id,
            WarehouseStock.warehouse_id == warehouse.id,
        )
    )
    assert replay.id == first.id == persisted.id
    assert persisted.state == "Released"
    assert persisted.released_at == first_released_at
    assert stock.on_hand == 10
    assert stock.reserved == 0
    assert stock.unallocated_reserved == 0
    assert stock.version == 1
    assert verify.scalar(select(func.count(StockMovement.id))) == 0
    verify.close()


@pytest.mark.parametrize("state", ["Consumed", "Expired"])
def test_release_rejects_terminal_reservation_states(db_factory, state):
    db = db_factory()
    actor, product, warehouse, stock = make_records(db, on_hand=10)
    reservation = make_reservation(
        db,
        actor,
        product,
        warehouse,
        quantity=3,
        state=state,
    )
    reservation_id = reservation.id
    db.close()

    db = db_factory()
    with pytest.raises(InventoryAdjustmentError) as error:
        release_stock_reservation(db, reservation_id=reservation_id)

    assert error.value.status_code == 409
    db.close()

    verify = db_factory()
    persisted = verify.get(StockReservation, reservation_id)
    persisted_stock = verify.get(WarehouseStock, stock.id)
    assert persisted.state == state
    assert persisted.released_at is None
    assert persisted_stock.reserved == 0
    assert verify.scalar(select(func.count(StockMovement.id))) == 0
    verify.close()


def test_release_rejects_missing_reservation(db_factory):
    db = db_factory()
    with pytest.raises(InventoryAdjustmentError) as error:
        release_stock_reservation(db, reservation_id=999999)

    assert error.value.status_code == 404
    db.close()


def test_release_rejects_missing_stock_record(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(db, on_hand=10)
    reservation = make_reservation(
        db,
        actor,
        product,
        warehouse,
        quantity=3,
    )
    reservation_id = reservation.id
    db.delete(stock)
    db.commit()
    db.close()

    db = db_factory()
    with pytest.raises(InventoryAdjustmentError) as error:
        release_stock_reservation(db, reservation_id=reservation_id)

    assert error.value.status_code == 409
    db.close()

    verify = db_factory()
    persisted = verify.get(StockReservation, reservation_id)
    assert persisted.state == "Active"
    assert persisted.released_at is None
    assert verify.scalar(select(func.count(WarehouseStock.id))) == 0
    assert verify.scalar(select(func.count(StockMovement.id))) == 0
    verify.close()


def test_release_rejects_unreconciled_reservation_totals_without_changes(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(
        db,
        on_hand=10,
        reserved=5,
        unallocated_reserved=1,
    )
    reservation = make_reservation(
        db,
        actor,
        product,
        warehouse,
        quantity=2,
    )
    reservation_id = reservation.id
    db.close()

    db = db_factory()
    with pytest.raises(InventoryAdjustmentError) as error:
        release_stock_reservation(db, reservation_id=reservation_id)

    assert error.value.status_code == 409
    db.close()

    verify = db_factory()
    persisted = verify.get(StockReservation, reservation_id)
    persisted_stock = verify.get(WarehouseStock, stock.id)
    assert persisted.state == "Active"
    assert persisted.released_at is None
    assert persisted_stock.on_hand == 10
    assert persisted_stock.reserved == 5
    assert persisted_stock.unallocated_reserved == 1
    assert verify.scalar(select(func.count(StockMovement.id))) == 0
    verify.close()


def test_release_stock_update_failure_rolls_back_reservation_state(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(
        db,
        on_hand=10,
        reserved=3,
    )
    reservation = make_reservation(
        db,
        actor,
        product,
        warehouse,
        quantity=3,
    )
    db.execute(
        text(
            "CREATE TRIGGER reject_test_stock_release "
            "BEFORE UPDATE OF reserved ON warehouse_stock "
            "WHEN NEW.reserved < OLD.reserved "
            "BEGIN SELECT RAISE(ABORT, 'test stock release failure'); END"
        )
    )
    db.commit()
    reservation_id = reservation.id
    stock_id = stock.id
    db.close()

    db = db_factory()
    with pytest.raises(IntegrityError):
        release_stock_reservation(db, reservation_id=reservation_id)
    db.close()

    verify = db_factory()
    persisted = verify.get(StockReservation, reservation_id)
    persisted_stock = verify.get(WarehouseStock, stock_id)
    assert persisted.state == "Active"
    assert persisted.released_at is None
    assert persisted_stock.on_hand == 10
    assert persisted_stock.reserved == 3
    assert persisted_stock.unallocated_reserved == 0
    assert verify.scalar(select(func.count(StockMovement.id))) == 0
    verify.close()


def test_concurrent_duplicate_releases_decrement_stock_once(db_factory):
    setup = db_factory()
    actor, product, warehouse, stock = make_records(
        setup,
        on_hand=10,
        reserved=4,
    )
    reservation = make_reservation(
        setup,
        actor,
        product,
        warehouse,
        quantity=4,
    )
    values = reservation.id, stock.id
    setup.close()
    barrier = threading.Barrier(2)

    def worker():
        db = db_factory()
        try:
            barrier.wait(timeout=5)
            released = release_stock_reservation(db, reservation_id=values[0])
            return released.id
        finally:
            db.close()

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: worker(), range(2)))

    verify = db_factory()
    persisted = verify.get(StockReservation, values[0])
    persisted_stock = verify.get(WarehouseStock, values[1])
    assert results == [values[0], values[0]]
    assert persisted.state == "Released"
    assert persisted.released_at is not None
    assert persisted_stock.on_hand == 10
    assert persisted_stock.reserved == 0
    assert persisted_stock.unallocated_reserved == 0
    assert persisted_stock.version == 1
    assert verify.scalar(select(func.count(StockMovement.id))) == 0
    verify.close()


def test_reservation_consumption_payload_hash_binds_immutable_details():
    first = reservation_consumption_payload_hash(
        reservation_id=3,
        product_id=12,
        warehouse_id=4,
        quantity=2,
        created_by=7,
    )
    assert first == reservation_consumption_payload_hash(
        reservation_id=3,
        product_id=12,
        warehouse_id=4,
        quantity=2,
        created_by=7,
    )
    assert len(first) == 64
    assert first != reservation_consumption_payload_hash(
        reservation_id=4,
        product_id=12,
        warehouse_id=4,
        quantity=2,
        created_by=7,
    )
    assert first != reservation_consumption_payload_hash(
        reservation_id=3,
        product_id=12,
        warehouse_id=4,
        quantity=3,
        created_by=7,
    )


@pytest.mark.parametrize("reservation_id", [0, -1, True, 1.0, "1"])
def test_consumption_rejects_invalid_reservation_id(db_factory, reservation_id):
    db = db_factory()
    with pytest.raises(InventoryAdjustmentError) as error:
        consume_stock_reservation(
            db,
            reservation_id=reservation_id,
            idempotency_key=uuid.uuid4().hex,
        )

    assert error.value.status_code == 422
    db.close()


@pytest.mark.parametrize("key", ["", "  ", None, 123, "x" * 65])
def test_consumption_rejects_invalid_idempotency_key(db_factory, key):
    db = db_factory()
    with pytest.raises(InventoryAdjustmentError) as error:
        consume_stock_reservation(
            db,
            reservation_id=1,
            idempotency_key=key,
        )

    assert error.value.status_code == 422
    db.close()


def test_consume_reservation_updates_stock_state_and_movement(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(
        db,
        on_hand=10,
        reserved=5,
        unallocated_reserved=2,
    )
    reservation = make_reservation(
        db,
        actor,
        product,
        warehouse,
        quantity=3,
    )
    reservation_id = reservation.id
    product_id = product.id
    warehouse_id = warehouse.id
    actor_id = actor.id
    stock_id = stock.id
    key = uuid.uuid4().hex

    movement = consume_stock_reservation(
        db,
        reservation_id=reservation_id,
        idempotency_key=key,
    )
    movement_id = movement.id
    db.close()

    verify = db_factory()
    persisted_reservation = verify.get(StockReservation, reservation_id)
    persisted_movement = verify.get(StockMovement, movement_id)
    stock = verify.get(WarehouseStock, stock_id)
    active_total = verify.scalar(
        select(func.coalesce(func.sum(StockReservation.quantity), 0)).where(
            StockReservation.product_id == product_id,
            StockReservation.warehouse_id == warehouse_id,
            StockReservation.state == "Active",
        )
    )
    assert persisted_reservation.state == "Consumed"
    assert persisted_reservation.consumed_at is not None
    assert persisted_reservation.released_at is None
    assert persisted_movement.idempotency_key == key
    assert persisted_movement.payload_hash == reservation_consumption_payload_hash(
        reservation_id=reservation_id,
        product_id=product_id,
        warehouse_id=warehouse_id,
        quantity=3,
        created_by=actor_id,
    )
    assert persisted_movement.product_id == product_id
    assert persisted_movement.warehouse_id == warehouse_id
    assert persisted_movement.quantity_delta == -3
    assert persisted_movement.movement_type == "Consumption"
    assert persisted_movement.source_type == "reservation"
    assert persisted_movement.source_id == reservation_id
    assert persisted_movement.actor_id == actor_id
    assert persisted_movement.actor_role == "Inventory Clerk"
    assert stock.on_hand == 7
    assert stock.reserved == 2
    assert stock.unallocated_reserved == 2
    assert stock.reserved - stock.unallocated_reserved == active_total == 0
    assert verify.scalar(select(func.count(StockMovement.id))) == 1
    verify.close()


def test_consumption_with_same_key_replays_original_movement(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(db, on_hand=10, reserved=4)
    reservation = make_reservation(
        db,
        actor,
        product,
        warehouse,
        quantity=4,
    )
    reservation_id = reservation.id
    stock_id = stock.id
    key = uuid.uuid4().hex

    first = consume_stock_reservation(
        db,
        reservation_id=reservation_id,
        idempotency_key=key,
    )
    replay = consume_stock_reservation(
        db,
        reservation_id=reservation_id,
        idempotency_key=key,
    )
    movement_id = first.id
    db.close()

    verify = db_factory()
    persisted_reservation = verify.get(StockReservation, reservation_id)
    persisted_movement = verify.get(StockMovement, movement_id)
    stock = verify.get(WarehouseStock, stock_id)
    assert replay.id == first.id == persisted_movement.id
    assert persisted_reservation.state == "Consumed"
    assert stock.on_hand == 6
    assert stock.reserved == 0
    assert stock.version == 1
    assert verify.scalar(select(func.count(StockMovement.id))) == 1
    verify.close()


def test_consumption_conflicting_key_reuse_does_not_change_second_reservation(
    db_factory,
):
    db = db_factory()
    actor_one, product_one, warehouse_one, _ = make_records(
        db,
        on_hand=10,
        reserved=2,
    )
    first_reservation = make_reservation(
        db,
        actor_one,
        product_one,
        warehouse_one,
        quantity=2,
    )
    actor_two, product_two, warehouse_two, second_stock = make_records(
        db,
        on_hand=10,
        reserved=2,
    )
    second_reservation = make_reservation(
        db,
        actor_two,
        product_two,
        warehouse_two,
        quantity=2,
    )
    first_id, second_id = first_reservation.id, second_reservation.id
    second_stock_id = second_stock.id
    key = uuid.uuid4().hex
    consume_stock_reservation(db, reservation_id=first_id, idempotency_key=key)

    with pytest.raises(InventoryAdjustmentError) as error:
        consume_stock_reservation(db, reservation_id=second_id, idempotency_key=key)

    assert error.value.status_code == 409
    db.close()

    verify = db_factory()
    second = verify.get(StockReservation, second_id)
    second_stock = verify.get(WarehouseStock, second_stock_id)
    assert second.state == "Active"
    assert second.consumed_at is None
    assert second_stock.on_hand == 10
    assert second_stock.reserved == 2
    assert verify.scalar(select(func.count(StockMovement.id))) == 1
    verify.close()


def test_consumed_reservation_rejects_a_new_idempotency_key(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(db, on_hand=10, reserved=3)
    stock_id = stock.id
    reservation = make_reservation(
        db,
        actor,
        product,
        warehouse,
        quantity=3,
    )
    reservation_id = reservation.id
    consume_stock_reservation(
        db,
        reservation_id=reservation_id,
        idempotency_key=uuid.uuid4().hex,
    )
    with pytest.raises(InventoryAdjustmentError) as error:
        consume_stock_reservation(
            db,
            reservation_id=reservation_id,
            idempotency_key=uuid.uuid4().hex,
        )

    assert error.value.status_code == 409
    db.close()

    verify = db_factory()
    persisted = verify.get(StockReservation, reservation_id)
    persisted_stock = verify.get(WarehouseStock, stock_id)
    assert persisted.state == "Consumed"
    assert persisted_stock.on_hand == 7
    assert persisted_stock.reserved == 0
    assert verify.scalar(select(func.count(StockMovement.id))) == 1
    verify.close()


@pytest.mark.parametrize("state", ["Released", "Expired"])
def test_consumption_rejects_non_active_reservations(db_factory, state):
    db = db_factory()
    actor, product, warehouse, stock = make_records(db, on_hand=10)
    reservation = make_reservation(
        db,
        actor,
        product,
        warehouse,
        quantity=2,
        state=state,
    )
    reservation_id = reservation.id
    db.close()

    db = db_factory()
    with pytest.raises(InventoryAdjustmentError) as error:
        consume_stock_reservation(
            db,
            reservation_id=reservation_id,
            idempotency_key=uuid.uuid4().hex,
        )

    assert error.value.status_code == 409
    db.close()

    verify = db_factory()
    persisted = verify.get(StockReservation, reservation_id)
    persisted_stock = verify.get(WarehouseStock, stock.id)
    assert persisted.state == state
    assert persisted_stock.on_hand == 10
    assert persisted_stock.reserved == 0
    assert verify.scalar(select(func.count(StockMovement.id))) == 0
    verify.close()


def test_consumption_rejects_missing_reservation(db_factory):
    db = db_factory()
    with pytest.raises(InventoryAdjustmentError) as error:
        consume_stock_reservation(
            db,
            reservation_id=999999,
            idempotency_key=uuid.uuid4().hex,
        )

    assert error.value.status_code == 404
    db.close()


def test_consumption_rejects_missing_stock_record(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(
        db,
        on_hand=10,
        reserved=3,
    )
    reservation = make_reservation(
        db,
        actor,
        product,
        warehouse,
        quantity=3,
    )
    reservation_id, stock_id = reservation.id, stock.id
    db.delete(stock)
    db.commit()
    db.close()

    db = db_factory()
    with pytest.raises(InventoryAdjustmentError) as error:
        consume_stock_reservation(
            db,
            reservation_id=reservation_id,
            idempotency_key=uuid.uuid4().hex,
        )

    assert error.value.status_code == 409
    db.close()

    verify = db_factory()
    persisted = verify.get(StockReservation, reservation_id)
    assert persisted.state == "Active"
    assert verify.get(WarehouseStock, stock_id) is None
    assert verify.scalar(select(func.count(StockMovement.id))) == 0
    verify.close()


def test_consumption_rejects_unreconciled_inventory_without_changes(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(
        db,
        on_hand=10,
        reserved=5,
        unallocated_reserved=1,
    )
    reservation = make_reservation(
        db,
        actor,
        product,
        warehouse,
        quantity=2,
    )
    reservation_id, stock_id = reservation.id, stock.id
    db.close()

    db = db_factory()
    with pytest.raises(InventoryAdjustmentError) as error:
        consume_stock_reservation(
            db,
            reservation_id=reservation_id,
            idempotency_key=uuid.uuid4().hex,
        )

    assert error.value.status_code == 409
    db.close()

    verify = db_factory()
    persisted = verify.get(StockReservation, reservation_id)
    persisted_stock = verify.get(WarehouseStock, stock_id)
    assert persisted.state == "Active"
    assert persisted.consumed_at is None
    assert persisted_stock.on_hand == 10
    assert persisted_stock.reserved == 5
    assert persisted_stock.unallocated_reserved == 1
    assert verify.scalar(select(func.count(StockMovement.id))) == 0
    verify.close()


def test_consumption_rejects_quarantined_inventory(db_factory):
    db = db_factory()
    actor, product, warehouse, _ = make_records(
        db,
        on_hand=10,
        reserved=2,
    )
    reservation = make_reservation(
        db,
        actor,
        product,
        warehouse,
        quantity=2,
    )
    db.add(
        InventoryQuarantine(
            product_id=product.id,
            warehouse_id=warehouse.id,
            legacy_on_hand=10,
            legacy_reserved=2,
            reason="Legacy data needs review",
            migration_revision="9f4d2a1c6b7e",
        )
    )
    db.commit()
    reservation_id = reservation.id
    db.close()

    db = db_factory()
    with pytest.raises(InventoryAdjustmentError) as error:
        consume_stock_reservation(
            db,
            reservation_id=reservation_id,
            idempotency_key=uuid.uuid4().hex,
        )

    assert error.value.status_code == 409
    db.close()


def test_movement_insert_failure_rolls_back_consumption(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(
        db,
        on_hand=10,
        reserved=3,
    )
    reservation = make_reservation(
        db,
        actor,
        product,
        warehouse,
        quantity=3,
    )
    db.execute(
        text(
            "CREATE TRIGGER reject_test_consumption_movement "
            "BEFORE INSERT ON stock_movements "
            "BEGIN SELECT RAISE(ABORT, 'test movement insert failure'); END"
        )
    )
    db.commit()
    reservation_id, stock_id = reservation.id, stock.id
    db.close()

    db = db_factory()
    with pytest.raises(IntegrityError):
        consume_stock_reservation(
            db,
            reservation_id=reservation_id,
            idempotency_key=uuid.uuid4().hex,
        )
    db.close()

    verify = db_factory()
    persisted = verify.get(StockReservation, reservation_id)
    persisted_stock = verify.get(WarehouseStock, stock_id)
    assert persisted.state == "Active"
    assert persisted.consumed_at is None
    assert persisted_stock.on_hand == 10
    assert persisted_stock.reserved == 3
    assert verify.scalar(select(func.count(StockMovement.id))) == 0
    verify.close()


def test_stock_update_failure_rolls_back_consumption(db_factory):
    db = db_factory()
    actor, product, warehouse, stock = make_records(
        db,
        on_hand=10,
        reserved=3,
    )
    reservation = make_reservation(
        db,
        actor,
        product,
        warehouse,
        quantity=3,
    )
    db.execute(
        text(
            "CREATE TRIGGER reject_test_stock_consumption "
            "BEFORE UPDATE OF on_hand ON warehouse_stock "
            "WHEN NEW.on_hand < OLD.on_hand "
            "BEGIN SELECT RAISE(ABORT, 'test stock update failure'); END"
        )
    )
    db.commit()
    reservation_id, stock_id = reservation.id, stock.id
    db.close()

    db = db_factory()
    with pytest.raises(IntegrityError):
        consume_stock_reservation(
            db,
            reservation_id=reservation_id,
            idempotency_key=uuid.uuid4().hex,
        )
    db.close()

    verify = db_factory()
    persisted = verify.get(StockReservation, reservation_id)
    persisted_stock = verify.get(WarehouseStock, stock_id)
    assert persisted.state == "Active"
    assert persisted.consumed_at is None
    assert persisted_stock.on_hand == 10
    assert persisted_stock.reserved == 3
    assert verify.scalar(select(func.count(StockMovement.id))) == 0
    verify.close()


def test_concurrent_duplicate_consumptions_create_one_movement(db_factory):
    setup = db_factory()
    actor, product, warehouse, stock = make_records(
        setup,
        on_hand=10,
        reserved=4,
    )
    reservation = make_reservation(
        setup,
        actor,
        product,
        warehouse,
        quantity=4,
    )
    reservation_id, stock_id = reservation.id, stock.id
    setup.close()
    key = uuid.uuid4().hex
    barrier = threading.Barrier(2)

    def worker():
        db = db_factory()
        try:
            barrier.wait(timeout=5)
            movement = consume_stock_reservation(
                db,
                reservation_id=reservation_id,
                idempotency_key=key,
            )
            return movement.id
        finally:
            db.close()

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: worker(), range(2)))

    verify = db_factory()
    persisted = verify.get(StockReservation, reservation_id)
    persisted_stock = verify.get(WarehouseStock, stock_id)
    assert results[0] == results[1]
    assert persisted.state == "Consumed"
    assert persisted_stock.on_hand == 6
    assert persisted_stock.reserved == 0
    assert persisted_stock.version == 1
    assert verify.scalar(select(func.count(StockMovement.id))) == 1
    verify.close()


def test_concurrent_consumptions_with_distinct_keys_cannot_consume_twice(db_factory):
    setup = db_factory()
    actor, product, warehouse, stock = make_records(
        setup,
        on_hand=10,
        reserved=4,
    )
    reservation = make_reservation(
        setup,
        actor,
        product,
        warehouse,
        quantity=4,
    )
    reservation_id, stock_id = reservation.id, stock.id
    setup.close()
    barrier = threading.Barrier(2)

    def worker(key):
        db = db_factory()
        try:
            barrier.wait(timeout=5)
            movement = consume_stock_reservation(
                db,
                reservation_id=reservation_id,
                idempotency_key=key,
            )
            return ("consumed", movement.id)
        except InventoryAdjustmentError as error:
            return ("rejected", error.status_code)
        finally:
            db.close()

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                worker,
                (uuid.uuid4().hex, uuid.uuid4().hex),
            )
        )

    verify = db_factory()
    persisted = verify.get(StockReservation, reservation_id)
    persisted_stock = verify.get(WarehouseStock, stock_id)
    assert sorted(result[0] for result in results) == ["consumed", "rejected"]
    assert next(result[1] for result in results if result[0] == "rejected") == 409
    assert persisted.state == "Consumed"
    assert persisted_stock.on_hand == 6
    assert persisted_stock.reserved == 0
    assert verify.scalar(select(func.count(StockMovement.id))) == 1
    verify.close()
