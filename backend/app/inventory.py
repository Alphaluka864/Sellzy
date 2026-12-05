import hashlib
import json

from fastapi import status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import (
    InventoryQuarantine,
    Product,
    StockMovement,
    StockReservation,
    User,
    Warehouse,
    WarehouseStock,
    now,
)


class InventoryAdjustmentError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


class InventoryStockAlreadyExists(Exception):
    pass


def _canonical_payload_hash(payload: dict[str, int | str | None]) -> str:
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def adjustment_payload_hash(
    *,
    product_id: int,
    warehouse_id: int,
    quantity_delta: int,
    reason: str,
) -> str:
    payload = {
        "operation": "stock_adjustment",
        "product_id": product_id,
        "warehouse_id": warehouse_id,
        "quantity_delta": quantity_delta,
        "reason": reason.strip(),
    }
    return _canonical_payload_hash(payload)


def reservation_payload_hash(
    *,
    product_id: int,
    warehouse_id: int,
    quantity: int,
    created_by: int | None,
) -> str:
    return _canonical_payload_hash(
        {
            "operation": "stock_reservation",
            "product_id": product_id,
            "warehouse_id": warehouse_id,
            "quantity": quantity,
            "created_by": created_by,
        }
    )


def reservation_consumption_payload_hash(
    *,
    reservation_id: int,
    product_id: int,
    warehouse_id: int,
    quantity: int,
    created_by: int | None,
) -> str:
    return _canonical_payload_hash(
        {
            "operation": "stock_reservation_consumption",
            "reservation_id": reservation_id,
            "product_id": product_id,
            "warehouse_id": warehouse_id,
            "quantity": quantity,
            "created_by": created_by,
        }
    )


def _reservation_replay(
    db: Session,
    *,
    idempotency_key: str,
    product_id: int,
    quantity: int,
    created_by: int | None,
    warehouse_id: int | None = None,
) -> StockReservation | None:
    existing = db.scalar(
        select(StockReservation).where(
            StockReservation.idempotency_key == idempotency_key
        )
    )
    if existing is None:
        return None
    expected_hash = reservation_payload_hash(
        product_id=product_id,
        warehouse_id=existing.warehouse_id if warehouse_id is None else warehouse_id,
        quantity=quantity,
        created_by=created_by,
    )
    if existing.payload_hash != expected_hash:
        raise InventoryAdjustmentError(
            409,
            "Idempotency key was already used with a different payload",
        )
    return existing


def _reservation_consumption_replay(
    db: Session,
    *,
    idempotency_key: str,
    payload_hash: str,
    reservation_id: int,
    product_id: int,
    warehouse_id: int,
    quantity: int,
    created_by: int | None,
) -> StockMovement | None:
    existing = db.scalar(
        select(StockMovement).where(
            StockMovement.idempotency_key == idempotency_key
        )
    )
    if existing is None:
        return None
    if (
        existing.payload_hash != payload_hash
        or existing.product_id != product_id
        or existing.warehouse_id != warehouse_id
        or existing.quantity_delta != -quantity
        or existing.movement_type != "Consumption"
        or existing.source_type != "reservation"
        or existing.source_id != reservation_id
        or existing.actor_id != created_by
    ):
        raise InventoryAdjustmentError(
            409,
            "Idempotency key was already used with a different operation",
        )
    return existing


def provision_initial_stock(
    db: Session,
    product: Product,
    *,
    on_hand: int,
) -> WarehouseStock:
    if isinstance(on_hand, bool) or not isinstance(on_hand, int) or on_hand < 0:
        raise ValueError("initial on_hand must be a nonnegative integer")
    if product.id is None:
        db.flush([product])

    existing_id = db.scalar(
        select(WarehouseStock.id).where(
            WarehouseStock.product_id == product.id,
            WarehouseStock.warehouse_id == product.warehouse_id,
        )
    )
    if existing_id is not None:
        raise InventoryStockAlreadyExists(
            "Warehouse stock already exists for this product and warehouse"
        )

    stock = WarehouseStock(
        product_id=product.id,
        warehouse_id=product.warehouse_id,
        on_hand=on_hand,
        reserved=0,
        unallocated_reserved=0,
        reorder_level=product.reorder_level,
    )
    db.add(stock)
    return stock


def reserve_stock(
    db: Session,
    *,
    product_id: int,
    quantity: int,
    idempotency_key: str,
    created_by: int | None = None,
) -> StockReservation:
    if isinstance(product_id, bool) or not isinstance(product_id, int) or product_id <= 0:
        raise InventoryAdjustmentError(422, "product_id must be a positive integer")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
        raise InventoryAdjustmentError(422, "quantity must be a positive integer")
    if created_by is not None and (
        isinstance(created_by, bool)
        or not isinstance(created_by, int)
        or created_by <= 0
    ):
        raise InventoryAdjustmentError(422, "created_by must be a positive integer")
    if (
        not isinstance(idempotency_key, str)
        or not idempotency_key.strip()
        or len(idempotency_key.strip()) > 64
    ):
        raise InventoryAdjustmentError(422, "A valid idempotency key is required")
    idempotency_key = idempotency_key.strip()
    if db.in_transaction() or db.new or db.dirty or db.deleted:
        raise InventoryAdjustmentError(
            409,
            "Reservation creation requires a fresh session without an active transaction",
        )

    existing = _reservation_replay(
        db,
        idempotency_key=idempotency_key,
        product_id=product_id,
        quantity=quantity,
        created_by=created_by,
    )
    if existing:
        return existing

    if created_by is not None and db.scalar(
        select(User.id).where(User.id == created_by)
    ) is None:
        raise InventoryAdjustmentError(404, "Reservation creator not found")

    product_and_warehouse = db.execute(
        select(Product, Warehouse)
        .outerjoin(Warehouse, Warehouse.id == Product.warehouse_id)
        .where(Product.id == product_id)
        .execution_options(populate_existing=True)
        .with_for_update(of=Product)
    ).one_or_none()
    if product_and_warehouse is None:
        raise InventoryAdjustmentError(404, "Product not found")
    product, assigned_warehouse = product_and_warehouse
    if assigned_warehouse is None:
        raise InventoryAdjustmentError(409, "Product's assigned warehouse is unavailable")
    warehouse_id = product.warehouse_id
    payload_hash = reservation_payload_hash(
        product_id=product_id,
        warehouse_id=warehouse_id,
        quantity=quantity,
        created_by=created_by,
    )

    existing = _reservation_replay(
        db,
        idempotency_key=idempotency_key,
        product_id=product_id,
        quantity=quantity,
        created_by=created_by,
        warehouse_id=warehouse_id,
    )
    if existing:
        return existing

    quarantined = db.scalar(
        select(InventoryQuarantine.id).where(
            InventoryQuarantine.product_id == product_id,
            InventoryQuarantine.status != "Reconciled",
        )
    )
    if quarantined:
        raise InventoryAdjustmentError(409, "Inventory is quarantined or unreconciled")

    stock = db.execute(
        select(WarehouseStock.id)
        .where(
            WarehouseStock.product_id == product_id,
            WarehouseStock.warehouse_id == warehouse_id,
        )
        .with_for_update()
    ).one_or_none()
    if stock is None:
        raise InventoryAdjustmentError(404, "Warehouse stock record not found")

    owned_reservations = (
        select(func.coalesce(func.sum(StockReservation.quantity), 0))
        .where(
            StockReservation.product_id == product_id,
            StockReservation.warehouse_id == warehouse_id,
            StockReservation.state == "Active",
        )
        .scalar_subquery()
    )
    result = db.execute(
        update(WarehouseStock)
        .where(
            WarehouseStock.id == stock.id,
            owned_reservations
            == WarehouseStock.reserved - WarehouseStock.unallocated_reserved,
            WarehouseStock.on_hand - WarehouseStock.reserved >= quantity,
            WarehouseStock.reserved + quantity <= WarehouseStock.on_hand,
        )
        .values(
            reserved=WarehouseStock.reserved + quantity,
            version=WarehouseStock.version + 1,
            updated_at=now(),
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        existing = _reservation_replay(
            db,
            idempotency_key=idempotency_key,
            product_id=product_id,
            quantity=quantity,
            created_by=created_by,
            warehouse_id=warehouse_id,
        )
        if existing:
            return existing

        current_stock = db.execute(
            select(
                WarehouseStock.on_hand,
                WarehouseStock.reserved,
                WarehouseStock.unallocated_reserved,
            ).where(WarehouseStock.id == stock.id)
        ).one_or_none()
        if current_stock is None:
            raise InventoryAdjustmentError(404, "Warehouse stock record not found")
        owned_reserved = db.scalar(
            select(func.coalesce(func.sum(StockReservation.quantity), 0)).where(
                StockReservation.product_id == product_id,
                StockReservation.warehouse_id == warehouse_id,
                StockReservation.state == "Active",
            )
        )
        if owned_reserved != current_stock.reserved - current_stock.unallocated_reserved:
            raise InventoryAdjustmentError(409, "Inventory reservations are unreconciled")
        raise InventoryAdjustmentError(409, "Insufficient available stock")

    reservation = StockReservation(
        idempotency_key=idempotency_key,
        payload_hash=payload_hash,
        warehouse_id=warehouse_id,
        product_id=product_id,
        quantity=quantity,
        state="Active",
        order_id=None,
        order_item_id=None,
        expires_at=None,
        created_by=created_by,
    )
    db.add(reservation)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = _reservation_replay(
            db,
            idempotency_key=idempotency_key,
            product_id=product_id,
            quantity=quantity,
            created_by=created_by,
            warehouse_id=warehouse_id,
        )
        if existing:
            return existing
        raise

    return reservation


def release_stock_reservation(
    db: Session,
    *,
    reservation_id: int,
) -> StockReservation:
    if (
        isinstance(reservation_id, bool)
        or not isinstance(reservation_id, int)
        or reservation_id <= 0
    ):
        raise InventoryAdjustmentError(
            422,
            "reservation_id must be a positive integer",
        )
    if db.in_transaction() or db.new or db.dirty or db.deleted:
        raise InventoryAdjustmentError(
            409,
            "Reservation release requires a fresh session without an active transaction",
        )

    try:
        if db.get_bind().dialect.name == "sqlite":
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")

        reservation = db.execute(
            select(StockReservation)
            .where(StockReservation.id == reservation_id)
            .execution_options(populate_existing=True)
            .with_for_update()
        ).scalar_one_or_none()
        if reservation is None:
            raise InventoryAdjustmentError(404, "Stock reservation not found")
        if reservation.state == "Released":
            db.commit()
            return reservation
        if reservation.state != "Active":
            raise InventoryAdjustmentError(
                409,
                "Only active stock reservations can be released",
            )

        stock = db.execute(
            select(WarehouseStock)
            .where(
                WarehouseStock.product_id == reservation.product_id,
                WarehouseStock.warehouse_id == reservation.warehouse_id,
            )
            .with_for_update()
        ).scalar_one_or_none()
        if stock is None:
            raise InventoryAdjustmentError(409, "Warehouse stock record not found")

        active_reservations_query = (
            select(func.coalesce(func.sum(StockReservation.quantity), 0))
            .where(
                StockReservation.product_id == reservation.product_id,
                StockReservation.warehouse_id == reservation.warehouse_id,
                StockReservation.state == "Active",
            )
        )
        active_reservations = active_reservations_query.scalar_subquery()
        active_total = db.scalar(active_reservations_query)
        if active_total != stock.reserved - stock.unallocated_reserved:
            raise InventoryAdjustmentError(
                409,
                "Inventory reservations are unreconciled",
            )

        released_at = now()
        state_result = db.execute(
            update(StockReservation)
            .where(
                StockReservation.id == reservation_id,
                StockReservation.state == "Active",
            )
            .values(state="Released", released_at=released_at)
            .execution_options(synchronize_session="fetch")
        )
        if state_result.rowcount != 1:
            raise InventoryAdjustmentError(
                409,
                "Stock reservation changed during release",
            )

        stock_result = db.execute(
            update(WarehouseStock)
            .where(
                WarehouseStock.id == stock.id,
                WarehouseStock.reserved >= reservation.quantity,
                WarehouseStock.unallocated_reserved
                <= WarehouseStock.reserved - reservation.quantity,
                active_reservations
                == WarehouseStock.reserved
                - WarehouseStock.unallocated_reserved
                - reservation.quantity,
            )
            .values(
                reserved=WarehouseStock.reserved - reservation.quantity,
                version=WarehouseStock.version + 1,
                updated_at=released_at,
            )
            .execution_options(synchronize_session=False)
        )
        if stock_result.rowcount != 1:
            raise InventoryAdjustmentError(
                409,
                "Inventory changed during reservation release",
            )

        db.commit()
        return reservation
    except Exception:
        db.rollback()
        raise


def consume_stock_reservation(
    db: Session,
    *,
    reservation_id: int,
    idempotency_key: str,
) -> StockMovement:
    if (
        isinstance(reservation_id, bool)
        or not isinstance(reservation_id, int)
        or reservation_id <= 0
    ):
        raise InventoryAdjustmentError(
            422,
            "reservation_id must be a positive integer",
        )
    if (
        not isinstance(idempotency_key, str)
        or not idempotency_key.strip()
        or len(idempotency_key.strip()) > 64
    ):
        raise InventoryAdjustmentError(422, "A valid idempotency key is required")
    idempotency_key = idempotency_key.strip()
    if db.in_transaction() or db.new or db.dirty or db.deleted:
        raise InventoryAdjustmentError(
            409,
            "Reservation consumption requires a fresh session without an active transaction",
        )

    payload_hash: str | None = None
    try:
        if db.get_bind().dialect.name == "sqlite":
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")

        reservation = db.execute(
            select(StockReservation)
            .where(StockReservation.id == reservation_id)
            .execution_options(populate_existing=True)
            .with_for_update()
        ).scalar_one_or_none()
        if reservation is None:
            raise InventoryAdjustmentError(404, "Stock reservation not found")

        payload_hash = reservation_consumption_payload_hash(
            reservation_id=reservation.id,
            product_id=reservation.product_id,
            warehouse_id=reservation.warehouse_id,
            quantity=reservation.quantity,
            created_by=reservation.created_by,
        )
        replay = _reservation_consumption_replay(
            db,
            idempotency_key=idempotency_key,
            payload_hash=payload_hash,
            reservation_id=reservation.id,
            product_id=reservation.product_id,
            warehouse_id=reservation.warehouse_id,
            quantity=reservation.quantity,
            created_by=reservation.created_by,
        )
        if replay is not None:
            if reservation.state != "Consumed" or reservation.consumed_at is None:
                raise InventoryAdjustmentError(
                    409,
                    "Consumption movement does not match reservation state",
                )
            db.commit()
            return replay
        if reservation.state != "Active":
            raise InventoryAdjustmentError(
                409,
                "Only active stock reservations can be consumed",
            )

        quarantined = db.scalar(
            select(InventoryQuarantine.id).where(
                InventoryQuarantine.product_id == reservation.product_id,
                InventoryQuarantine.status != "Reconciled",
            )
        )
        if quarantined:
            raise InventoryAdjustmentError(
                409,
                "Inventory is quarantined or unreconciled",
            )

        stock = db.execute(
            select(WarehouseStock)
            .where(
                WarehouseStock.product_id == reservation.product_id,
                WarehouseStock.warehouse_id == reservation.warehouse_id,
            )
            .with_for_update()
        ).scalar_one_or_none()
        if stock is None:
            raise InventoryAdjustmentError(409, "Warehouse stock record not found")

        active_reservations_query = (
            select(func.coalesce(func.sum(StockReservation.quantity), 0))
            .where(
                StockReservation.product_id == reservation.product_id,
                StockReservation.warehouse_id == reservation.warehouse_id,
                StockReservation.state == "Active",
            )
        )
        active_reservations = active_reservations_query.scalar_subquery()
        active_total = db.scalar(active_reservations_query)
        if active_total != stock.reserved - stock.unallocated_reserved:
            raise InventoryAdjustmentError(
                409,
                "Inventory reservations are unreconciled",
            )

        creator_role = None
        if reservation.created_by is not None:
            creator_role = db.scalar(
                select(User.role).where(User.id == reservation.created_by)
            )
            if creator_role is None:
                raise InventoryAdjustmentError(
                    409,
                    "Reservation creator is unavailable",
                )

        consumed_at = now()
        state_result = db.execute(
            update(StockReservation)
            .where(
                StockReservation.id == reservation.id,
                StockReservation.state == "Active",
            )
            .values(state="Consumed", consumed_at=consumed_at)
            .execution_options(synchronize_session="fetch")
        )
        if state_result.rowcount != 1:
            raise InventoryAdjustmentError(
                409,
                "Stock reservation changed during consumption",
            )

        stock_result = db.execute(
            update(WarehouseStock)
            .where(
                WarehouseStock.id == stock.id,
                WarehouseStock.on_hand >= reservation.quantity,
                WarehouseStock.reserved >= reservation.quantity,
                WarehouseStock.unallocated_reserved
                <= WarehouseStock.reserved - reservation.quantity,
                WarehouseStock.on_hand - reservation.quantity
                >= WarehouseStock.reserved - reservation.quantity,
                active_reservations
                == WarehouseStock.reserved
                - WarehouseStock.unallocated_reserved
                - reservation.quantity,
            )
            .values(
                on_hand=WarehouseStock.on_hand - reservation.quantity,
                reserved=WarehouseStock.reserved - reservation.quantity,
                version=WarehouseStock.version + 1,
                updated_at=consumed_at,
            )
            .execution_options(synchronize_session=False)
        )
        if stock_result.rowcount != 1:
            raise InventoryAdjustmentError(
                409,
                "Inventory changed during reservation consumption",
            )

        movement = StockMovement(
            idempotency_key=idempotency_key,
            payload_hash=payload_hash,
            warehouse_id=reservation.warehouse_id,
            product_id=reservation.product_id,
            quantity_delta=-reservation.quantity,
            movement_type="Consumption",
            source_type="reservation",
            source_id=reservation.id,
            reason="Stock reservation consumed",
            actor_id=reservation.created_by,
            actor_role=creator_role,
        )
        db.add(movement)
        db.commit()
        return movement
    except IntegrityError:
        db.rollback()
        if payload_hash is not None:
            replay = _reservation_consumption_replay(
                db,
                idempotency_key=idempotency_key,
                payload_hash=payload_hash,
                reservation_id=reservation_id,
                product_id=reservation.product_id,
                warehouse_id=reservation.warehouse_id,
                quantity=reservation.quantity,
                created_by=reservation.created_by,
            )
            if replay is not None and (
                reservation.state == "Consumed" and reservation.consumed_at is not None
            ):
                db.commit()
                return replay
        raise
    except Exception:
        db.rollback()
        raise


def adjust_stock(
    db: Session,
    *,
    product_id: int,
    warehouse_id: int,
    quantity_delta: int,
    reason: str,
    idempotency_key: str,
    actor: User,
) -> StockMovement:
    if isinstance(quantity_delta, bool) or not isinstance(quantity_delta, int) or quantity_delta == 0:
        raise InventoryAdjustmentError(422, "quantity_delta must be a nonzero integer")
    if not isinstance(reason, str) or len(reason.strip()) < 3 or len(reason.strip()) > 255:
        raise InventoryAdjustmentError(422, "reason must contain 3 to 255 non-whitespace characters")
    reason = reason.strip()
    if not isinstance(idempotency_key, str) or not idempotency_key.strip() or len(idempotency_key) > 64:
        raise InventoryAdjustmentError(422, "A valid idempotency key is required")
    idempotency_key = idempotency_key.strip()
    payload_hash = adjustment_payload_hash(
        product_id=product_id,
        warehouse_id=warehouse_id,
        quantity_delta=quantity_delta,
        reason=reason,
    )

    existing = db.scalar(
        select(StockMovement).where(StockMovement.idempotency_key == idempotency_key)
    )
    if existing:
        if existing.payload_hash != payload_hash:
            raise InventoryAdjustmentError(409, "Idempotency key was already used with a different payload")
        return existing

    product_and_warehouse = db.execute(
        select(Product, Warehouse)
        .outerjoin(Warehouse, Warehouse.id == Product.warehouse_id)
        .where(Product.id == product_id)
        .execution_options(populate_existing=True)
        .with_for_update(of=Product)
    ).one_or_none()
    if product_and_warehouse is None:
        raise InventoryAdjustmentError(404, "Product not found")
    product, assigned_warehouse = product_and_warehouse
    if assigned_warehouse is None:
        raise InventoryAdjustmentError(409, "Product's assigned warehouse is unavailable")
    if warehouse_id != product.warehouse_id:
        raise InventoryAdjustmentError(
            409,
            "warehouse_id must match the product's assigned warehouse",
        )

    quarantined = db.scalar(
        select(InventoryQuarantine.id).where(
            InventoryQuarantine.product_id == product_id,
            InventoryQuarantine.status != "Reconciled",
        )
    )
    if quarantined:
        raise InventoryAdjustmentError(409, "Inventory is quarantined or unreconciled")

    stock = db.execute(
        select(
            WarehouseStock.id,
            WarehouseStock.reserved,
            WarehouseStock.unallocated_reserved,
        ).where(
            WarehouseStock.product_id == product_id,
            WarehouseStock.warehouse_id == warehouse_id,
        )
    ).one_or_none()
    if stock is None:
        raise InventoryAdjustmentError(404, "Warehouse stock record not found")

    owned_reserved = db.scalar(
        select(func.coalesce(func.sum(StockReservation.quantity), 0)).where(
            StockReservation.product_id == product_id,
            StockReservation.warehouse_id == warehouse_id,
            StockReservation.state == "Active",
        )
    )
    if owned_reserved != stock.reserved - stock.unallocated_reserved:
        raise InventoryAdjustmentError(409, "Inventory reservations are unreconciled")

    result = db.execute(
        update(WarehouseStock)
        .where(
            WarehouseStock.id == stock.id,
            WarehouseStock.on_hand + quantity_delta >= WarehouseStock.reserved,
            WarehouseStock.on_hand + quantity_delta >= 0,
        )
        .values(
            on_hand=WarehouseStock.on_hand + quantity_delta,
            version=WarehouseStock.version + 1,
            updated_at=now(),
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        existing = db.scalar(
            select(StockMovement).where(StockMovement.idempotency_key == idempotency_key)
        )
        if existing:
            if existing.payload_hash != payload_hash:
                raise InventoryAdjustmentError(
                    status.HTTP_409_CONFLICT,
                    "Idempotency key was already used with a different payload",
                )
            return existing
        raise InventoryAdjustmentError(409, "Adjustment would reduce on-hand stock below reserved stock")

    movement = StockMovement(
        idempotency_key=idempotency_key,
        payload_hash=payload_hash,
        warehouse_id=warehouse_id,
        product_id=product_id,
        quantity_delta=quantity_delta,
        movement_type="Adjustment",
        source_type="manual_adjustment",
        reason=reason,
        actor_id=actor.id,
        actor_role=actor.role,
    )
    db.add(movement)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(StockMovement).where(StockMovement.idempotency_key == idempotency_key)
        )
        if existing:
            if existing.payload_hash != payload_hash:
                raise InventoryAdjustmentError(
                    status.HTTP_409_CONFLICT,
                    "Idempotency key was already used with a different payload",
                )
            return existing
        raise

    db.refresh(movement)
    return movement
