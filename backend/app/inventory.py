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
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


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
