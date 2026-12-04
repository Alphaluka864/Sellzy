from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates
from .db import Base

def now(): return datetime.now(timezone.utc).replace(tzinfo=None)  # naive UTC: identical behaviour on SQLite and Postgres
Money = Numeric(12, 2)

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(40), default="Support")
    password_hash: Mapped[str] = mapped_column(String(255))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    token_version: Mapped[int] = mapped_column(Integer, default=0)  # bumped on password change: invalidates every issued token
    last_login: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    refresh_sessions: Mapped[list["RefreshSession"]] = relationship(back_populates="user")

class Category(Base):
    __tablename__ = "categories"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="Active")
    products: Mapped[list["Product"]] = relationship(back_populates="category")

class Attribute(Base):
    __tablename__ = "attributes"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    values: Mapped[list] = mapped_column(JSON, default=list)

class Warehouse(Base):
    __tablename__ = "warehouses"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(40), unique=True)
    stock_rows: Mapped[list["WarehouseStock"]] = relationship(back_populates="warehouse")

class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), index=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"))
    price: Mapped[Decimal] = mapped_column(Money)
    quantity: Mapped[int] = mapped_column(Integer, default=0)
    reserved: Mapped[int] = mapped_column(Integer, default=0)
    reorder_level: Mapped[int] = mapped_column(Integer, default=15)
    status: Mapped[str] = mapped_column(String(20), default="Published")
    seller: Mapped[str] = mapped_column(String(120), default="")
    image: Mapped[str | None] = mapped_column(String(500), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)
    category: Mapped[Category] = relationship(back_populates="products")
    warehouse: Mapped[Warehouse] = relationship()
    stock_rows: Mapped[list["WarehouseStock"]] = relationship(back_populates="product")

class Review(Base):
    __tablename__ = "reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    reviewer: Mapped[str] = mapped_column(String(120))
    rating: Mapped[int] = mapped_column(Integer)
    comment: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="Pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    product: Mapped[Product] = relationship()

class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer: Mapped[str] = mapped_column(String(120))
    payment: Mapped[str] = mapped_column(String(20), default="Unpaid")
    status: Mapped[str] = mapped_column(String(20), default="Pending")
    total: Mapped[Decimal] = mapped_column(Money)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    items: Mapped[list["OrderItem"]] = relationship(cascade="all, delete-orphan")

class OrderItem(Base):
    __tablename__ = "order_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    name: Mapped[str] = mapped_column(String(160))
    quantity: Mapped[int] = mapped_column(Integer)
    price: Mapped[Decimal] = mapped_column(Money)

class Transaction(Base):
    __tablename__ = "transactions"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    customer: Mapped[str] = mapped_column(String(120))
    method: Mapped[str] = mapped_column(String(40))
    amount: Mapped[Decimal] = mapped_column(Money)
    status: Mapped[str] = mapped_column(String(20), default="Completed")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    subject: Mapped[str] = mapped_column(String(200))
    unread: Mapped[bool] = mapped_column(Boolean, default=True)
    messages: Mapped[list["ConvMessage"]] = relationship(order_by="ConvMessage.id", cascade="all, delete-orphan")

class ConvMessage(Base):
    __tablename__ = "conv_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), index=True)
    sender: Mapped[str] = mapped_column(String(4))  # "me" | "them"
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="")
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

from datetime import date as _date
from sqlalchemy import Date

class Earning(Base):
    __tablename__ = "earnings"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    gross: Mapped[Decimal] = mapped_column(Money)
    fee: Mapped[Decimal] = mapped_column(Money)
    status: Mapped[str] = mapped_column(String(20), default="Pending")  # Pending -> Available once cleared
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

class Withdraw(Base):
    __tablename__ = "withdraws"
    id: Mapped[int] = mapped_column(primary_key=True)
    amount: Mapped[Decimal] = mapped_column(Money)
    method: Mapped[str] = mapped_column(String(40))
    account: Mapped[str] = mapped_column(String(20))  # masked only (****1234); full account numbers are never stored
    status: Mapped[str] = mapped_column(String(20), default="Pending")
    requested_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

class Refund(Base):
    __tablename__ = "refunds"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    customer: Mapped[str] = mapped_column(String(120))
    amount: Mapped[Decimal] = mapped_column(Money)
    reason: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="Pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

class Coupon(Base):
    __tablename__ = "coupons"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    type: Mapped[str] = mapped_column(String(12))
    value: Mapped[Decimal] = mapped_column(Money)
    min_order: Mapped[Decimal] = mapped_column(Money, default=0)
    used: Mapped[int] = mapped_column(Integer, default=0)
    usage_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    expires_at: Mapped[_date | None] = mapped_column(Date, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

class Supplier(Base):
    __tablename__ = "suppliers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)

class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    quantity: Mapped[int] = mapped_column(Integer)
    expected_date: Mapped[_date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="Placed")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    supplier: Mapped[Supplier] = relationship()
    product: Mapped[Product] = relationship()


class LoginAttempt(Base):
    """Failed sign-ins, stored in the database so lockouts hold across restarts and multiple server instances. Values are keyed hashes, not raw emails/IPs."""
    __tablename__ = "login_attempts"
    id: Mapped[int] = mapped_column(primary_key=True)
    email_hash: Mapped[str] = mapped_column(String(64), index=True)
    ip_hash: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)


def _require_integer(name: str, value: int, *, minimum: int = 0, positive: bool = False) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    if positive and value <= 0:
        raise ValueError(f"{name} must be positive")
    if not positive and value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    return value


def _require_payload_hash(value: str) -> str:
    if not isinstance(value, str) or len(value) != 64:
        raise ValueError("payload_hash must be a 64-character SHA-256 hexadecimal hash")
    if any(ch not in "0123456789abcdef" for ch in value):
        raise ValueError("payload_hash must contain only lowercase hexadecimal characters")
    return value


class WarehouseStock(Base):
    __tablename__ = "warehouse_stock"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "product_id", name="uq_warehouse_stock_warehouse_product"),
        CheckConstraint("on_hand >= 0", name="ck_warehouse_stock_on_hand_nonnegative"),
        CheckConstraint("reserved >= 0", name="ck_warehouse_stock_reserved_nonnegative"),
        CheckConstraint("unallocated_reserved >= 0", name="ck_warehouse_stock_unallocated_nonnegative"),
        CheckConstraint("unallocated_reserved <= reserved", name="ck_warehouse_stock_unallocated_reserved"),
        CheckConstraint("reserved <= on_hand", name="ck_warehouse_stock_reserved_on_hand"),
        CheckConstraint("reorder_level >= 0", name="ck_warehouse_stock_reorder_level"),
        Index("ix_warehouse_stock_product_warehouse", "product_id", "warehouse_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    on_hand: Mapped[int] = mapped_column(Integer, default=0)
    reserved: Mapped[int] = mapped_column(Integer, default=0)
    unallocated_reserved: Mapped[int] = mapped_column(Integer, default=0)
    reorder_level: Mapped[int] = mapped_column(Integer, default=15)
    version: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)

    warehouse: Mapped[Warehouse] = relationship(back_populates="stock_rows")
    product: Mapped[Product] = relationship(back_populates="stock_rows")

    @validates("on_hand", "reserved", "unallocated_reserved", "reorder_level")
    def validate_stock_integer(self, key: str, value: int) -> int:
        return _require_integer(key, value)


class StockMovement(Base):
    __tablename__ = "stock_movements"
    __table_args__ = (
        CheckConstraint("quantity_delta != 0", name="ck_stock_movements_quantity_delta_nonzero"),
        CheckConstraint("length(payload_hash) = 64", name="ck_stock_movements_payload_hash_length"),
        Index("ix_stock_movements_product_warehouse_created", "product_id", "warehouse_id", "created_at"),
        Index("ix_stock_movements_source", "source_type", "source_id"),
        Index("ix_stock_movements_actor_created", "actor_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True)
    payload_hash: Mapped[str] = mapped_column(String(64))
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    quantity_delta: Mapped[int] = mapped_column(Integer)
    movement_type: Mapped[str] = mapped_column(String(40))
    source_type: Mapped[str] = mapped_column(String(40))
    source_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)
    actor_role: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    warehouse: Mapped[Warehouse] = relationship()
    product: Mapped[Product] = relationship()
    actor: Mapped[User | None] = relationship()

    @validates("quantity_delta")
    def validate_quantity_delta(self, key: str, value: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("quantity_delta must be an integer")
        if value == 0:
            raise ValueError("quantity_delta cannot be zero")
        return value

    @validates("payload_hash")
    def validate_payload_hash(self, key: str, value: str) -> str:
        return _require_payload_hash(value)


class StockReservation(Base):
    __tablename__ = "stock_reservations"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_stock_reservations_quantity_positive"),
        CheckConstraint("state IN ('Active', 'Released', 'Consumed', 'Expired')", name="ck_stock_reservations_state"),
        CheckConstraint("length(payload_hash) = 64", name="ck_stock_reservations_payload_hash_length"),
        Index("ix_stock_reservations_order_state", "order_id", "state"),
        Index("ix_stock_reservations_item_state", "order_item_id", "state"),
        Index("ix_stock_reservations_stock_state", "warehouse_id", "product_id", "state"),
        Index("ix_stock_reservations_expiry_state", "expires_at", "state"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True)
    payload_hash: Mapped[str] = mapped_column(String(64))
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id", ondelete="RESTRICT"), nullable=True)
    order_item_id: Mapped[int | None] = mapped_column(ForeignKey("order_items.id", ondelete="RESTRICT"), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(20), default="Active")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    released_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    expired_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    warehouse: Mapped[Warehouse] = relationship()
    product: Mapped[Product] = relationship()
    order: Mapped[Order | None] = relationship()
    order_item: Mapped[OrderItem | None] = relationship()
    creator: Mapped[User | None] = relationship()

    @validates("quantity")
    def validate_reservation_quantity(self, key: str, value: int) -> int:
        return _require_integer(key, value, positive=True)

    @validates("payload_hash")
    def validate_payload_hash(self, key: str, value: str) -> str:
        return _require_payload_hash(value)


class OrderStatusChange(Base):
    __tablename__ = "order_status_changes"
    __table_args__ = (
        Index("ix_order_status_changes_order_created", "order_id", "created_at"),
        Index("ix_order_status_changes_actor_created", "actor_id", "created_at"),
        Index("ix_order_status_changes_request", "request_id"),
        UniqueConstraint("order_id", "idempotency_key", name="uq_order_status_change_order_key"),
        CheckConstraint("length(payload_hash) = 64", name="ck_order_status_changes_payload_hash_length"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str] = mapped_column(String(20))
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)
    actor_role: Mapped[str | None] = mapped_column(String(40), nullable=True)
    permission_used: Mapped[str | None] = mapped_column(String(100), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload_hash: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    order: Mapped[Order] = relationship()
    actor: Mapped[User | None] = relationship()

    @validates("payload_hash")
    def validate_payload_hash(self, key: str, value: str) -> str:
        return _require_payload_hash(value)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        CheckConstraint("result IN ('success', 'denied', 'failed')", name="ck_audit_events_result"),
        Index("ix_audit_events_actor_created", "actor_id", "created_at"),
        Index("ix_audit_events_entity_created", "entity_type", "entity_id", "created_at"),
        Index("ix_audit_events_action_created", "action", "created_at"),
        Index("ix_audit_events_request", "request_id"),
        Index("ix_audit_events_correlation", "correlation_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[str] = mapped_column(String(36), unique=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)
    actor_role: Mapped[str | None] = mapped_column(String(40), nullable=True)
    permission_used: Mapped[str | None] = mapped_column(String(100), nullable=True)
    action: Mapped[str] = mapped_column(String(100))
    entity_type: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[str] = mapped_column(String(100))
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    result: Mapped[str] = mapped_column(String(20))
    old_values: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    new_values: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    actor: Mapped[User | None] = relationship()


class RefreshSession(Base):
    __tablename__ = "refresh_sessions"
    __table_args__ = (
        CheckConstraint("expires_at > issued_at", name="ck_refresh_sessions_expiry"),
        CheckConstraint("state IN ('active', 'rotated', 'revoked', 'expired')", name="ck_refresh_sessions_state"),
        Index("ix_refresh_sessions_user_state_expiry", "user_id", "state", "expires_at"),
        Index("ix_refresh_sessions_family_state", "family_id", "state"),
        Index("ix_refresh_sessions_expiry_state", "expires_at", "state"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    jti: Mapped[str] = mapped_column(String(36), unique=True)
    family_id: Mapped[str] = mapped_column(String(36))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    state: Mapped[str] = mapped_column(String(20), default="active")
    issued_at: Mapped[datetime] = mapped_column(DateTime)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    replaced_by_jti: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)

    user: Mapped[User] = relationship(back_populates="refresh_sessions")


class InventoryQuarantine(Base):
    __tablename__ = "inventory_quarantine"
    __table_args__ = (
        CheckConstraint("status IN ('Pending', 'Reconciled', 'Rejected')", name="ck_inventory_quarantine_status"),
        Index("ix_inventory_quarantine_warehouse_status", "warehouse_id", "status"),
        Index("ix_inventory_quarantine_revision_status", "migration_revision", "status"),
        UniqueConstraint("product_id", "migration_revision", name="uq_inventory_quarantine_product_revision"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    warehouse_id: Mapped[int | None] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=True)
    legacy_warehouse_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    legacy_on_hand: Mapped[int | None] = mapped_column(Integer, nullable=True)
    legacy_reserved: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reason: Mapped[str] = mapped_column(String(255))
    migration_revision: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(20), default="Pending")
    detected_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    reconciled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    reconciled_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)
    reconciliation_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    product: Mapped[Product] = relationship()
    warehouse: Mapped[Warehouse | None] = relationship()
    reconciler: Mapped[User | None] = relationship()
