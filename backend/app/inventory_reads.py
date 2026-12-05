from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import and_, case, func, select

from .models import (
    Category,
    InventoryQuarantine,
    Product,
    StockReservation,
    Warehouse,
    WarehouseStock,
)


@dataclass(frozen=True)
class InventoryRead:
    product: Product
    category_name: str
    warehouse_name: str
    inventory_status: str
    on_hand: int | None
    reserved: int | None
    reorder_level: int | None
    updated_at: datetime


def inventory_read(result) -> InventoryRead:
    return InventoryRead(*result)


def inventory_statement():
    active_reservations = (
        select(
            StockReservation.product_id.label("product_id"),
            StockReservation.warehouse_id.label("warehouse_id"),
            func.sum(StockReservation.quantity).label("active_quantity"),
        )
        .where(StockReservation.state == "Active")
        .group_by(StockReservation.product_id, StockReservation.warehouse_id)
        .subquery()
    )
    unresolved_quarantine = (
        select(InventoryQuarantine.product_id.label("product_id"))
        .where(InventoryQuarantine.status != "Reconciled")
        .distinct()
        .subquery()
    )
    inventory_status = case(
        (unresolved_quarantine.c.product_id.is_not(None), "quarantined"),
        (WarehouseStock.id.is_(None), "missing"),
        (
            func.coalesce(active_reservations.c.active_quantity, 0)
            != WarehouseStock.reserved - WarehouseStock.unallocated_reserved,
            "unreconciled",
        ),
        else_="verified",
    )
    is_verified = inventory_status == "verified"
    return (
        select(
            Product,
            Category.name.label("category_name"),
            Warehouse.name.label("warehouse_name"),
            inventory_status.label("inventory_status"),
            case((is_verified, WarehouseStock.on_hand), else_=None).label("on_hand"),
            case((is_verified, WarehouseStock.reserved), else_=None).label("reserved"),
            case((is_verified, WarehouseStock.reorder_level), else_=None).label("reorder_level"),
            func.coalesce(WarehouseStock.updated_at, Product.updated_at).label("updated_at"),
        )
        .join(Category, Product.category_id == Category.id)
        .join(Warehouse, Product.warehouse_id == Warehouse.id)
        .outerjoin(
            WarehouseStock,
            and_(
                WarehouseStock.product_id == Product.id,
                WarehouseStock.warehouse_id == Product.warehouse_id,
            ),
        )
        .outerjoin(
            active_reservations,
            and_(
                active_reservations.c.product_id == Product.id,
                active_reservations.c.warehouse_id == Product.warehouse_id,
            ),
        )
        .outerjoin(unresolved_quarantine, unresolved_quarantine.c.product_id == Product.id)
    )
