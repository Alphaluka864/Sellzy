"""M1 database foundation

Revision ID: 9f4d2a1c6b7e
Revises: c72ed8643b29
Create Date: 2026-12-03

"""
from datetime import datetime, timezone
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9f4d2a1c6b7e"
down_revision: Union[str, Sequence[str], None] = "c72ed8643b29"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

MIGRATION_REVISION = "9f4d2a1c6b7e"


def upgrade() -> None:
    op.create_table(
        "warehouse_stock",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("on_hand", sa.Integer(), nullable=False),
        sa.Column("reserved", sa.Integer(), nullable=False),
        sa.Column("unallocated_reserved", sa.Integer(), nullable=False),
        sa.Column("reorder_level", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("on_hand >= 0", name="ck_warehouse_stock_on_hand_nonnegative"),
        sa.CheckConstraint("reserved >= 0", name="ck_warehouse_stock_reserved_nonnegative"),
        sa.CheckConstraint("unallocated_reserved >= 0", name="ck_warehouse_stock_unallocated_nonnegative"),
        sa.CheckConstraint("unallocated_reserved <= reserved", name="ck_warehouse_stock_unallocated_reserved"),
        sa.CheckConstraint("reserved <= on_hand", name="ck_warehouse_stock_reserved_on_hand"),
        sa.CheckConstraint("reorder_level >= 0", name="ck_warehouse_stock_reorder_level"),
        sa.UniqueConstraint("warehouse_id", "product_id", name="uq_warehouse_stock_warehouse_product"),
    )
    op.create_index("ix_warehouse_stock_product_warehouse", "warehouse_stock", ["product_id", "warehouse_id"])

    op.create_table(
        "stock_movements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("idempotency_key", sa.String(64), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("quantity_delta", sa.Integer(), nullable=False),
        sa.Column("movement_type", sa.String(40), nullable=False),
        sa.Column("source_type", sa.String(40), nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=True),
        sa.Column("reason", sa.String(255), nullable=True),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("actor_role", sa.String(40), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("quantity_delta != 0", name="ck_stock_movements_quantity_delta_nonzero"),
        sa.UniqueConstraint("idempotency_key", name="uq_stock_movements_idempotency_key"),
    )
    op.create_index("ix_stock_movements_product_warehouse_created", "stock_movements", ["product_id", "warehouse_id", "created_at"])
    op.create_index("ix_stock_movements_source", "stock_movements", ["source_type", "source_id"])
    op.create_index("ix_stock_movements_actor_created", "stock_movements", ["actor_id", "created_at"])

    op.create_table(
        "stock_reservations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("idempotency_key", sa.String(64), nullable=False),
        sa.Column("payload_hash", sa.String(64), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("order_item_id", sa.Integer(), sa.ForeignKey("order_items.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("released_at", sa.DateTime(), nullable=True),
        sa.Column("consumed_at", sa.DateTime(), nullable=True),
        sa.Column("expired_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint("quantity > 0", name="ck_stock_reservations_quantity_positive"),
        sa.CheckConstraint("state IN ('Active', 'Released', 'Consumed', 'Expired')", name="ck_stock_reservations_state"),
        sa.UniqueConstraint("idempotency_key", name="uq_stock_reservations_idempotency_key"),
    )
    op.create_index("ix_stock_reservations_order_state", "stock_reservations", ["order_id", "state"])
    op.create_index("ix_stock_reservations_item_state", "stock_reservations", ["order_item_id", "state"])
    op.create_index("ix_stock_reservations_stock_state", "stock_reservations", ["warehouse_id", "product_id", "state"])
    op.create_index("ix_stock_reservations_expiry_state", "stock_reservations", ["expires_at", "state"])

    op.create_table(
        "order_status_changes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("from_status", sa.String(20), nullable=True),
        sa.Column("to_status", sa.String(20), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("actor_role", sa.String(40), nullable=True),
        sa.Column("permission_used", sa.String(100), nullable=True),
        sa.Column("request_id", sa.String(64), nullable=True),
        sa.Column("idempotency_key", sa.String(64), nullable=True),
        sa.Column("reason", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("order_id", "idempotency_key", name="uq_order_status_change_order_key"),
    )
    op.create_index("ix_order_status_changes_order_created", "order_status_changes", ["order_id", "created_at"])
    op.create_index("ix_order_status_changes_actor_created", "order_status_changes", ["actor_id", "created_at"])
    op.create_index("ix_order_status_changes_request", "order_status_changes", ["request_id"])

    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_id", sa.String(36), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("actor_role", sa.String(40), nullable=True),
        sa.Column("permission_used", sa.String(100), nullable=True),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("entity_type", sa.String(50), nullable=False),
        sa.Column("entity_id", sa.String(100), nullable=False),
        sa.Column("request_id", sa.String(64), nullable=True),
        sa.Column("correlation_id", sa.String(64), nullable=True),
        sa.Column("ip_hash", sa.String(64), nullable=True),
        sa.Column("user_agent_hash", sa.String(64), nullable=True),
        sa.Column("result", sa.String(20), nullable=False),
        sa.Column("old_values", sa.JSON(), nullable=True),
        sa.Column("new_values", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("result IN ('success', 'denied', 'failed')", name="ck_audit_events_result"),
        sa.UniqueConstraint("event_id", name="uq_audit_events_event_id"),
    )
    op.create_index("ix_audit_events_actor_created", "audit_events", ["actor_id", "created_at"])
    op.create_index("ix_audit_events_entity_created", "audit_events", ["entity_type", "entity_id", "created_at"])
    op.create_index("ix_audit_events_action_created", "audit_events", ["action", "created_at"])
    op.create_index("ix_audit_events_request", "audit_events", ["request_id"])
    op.create_index("ix_audit_events_correlation", "audit_events", ["correlation_id"])

    op.create_table(
        "refresh_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("jti", sa.String(36), nullable=False),
        sa.Column("family_id", sa.String(36), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("issued_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("rotated_at", sa.DateTime(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.Column("replaced_by_jti", sa.String(36), nullable=True),
        sa.Column("created_ip_hash", sa.String(64), nullable=True),
        sa.Column("user_agent_hash", sa.String(64), nullable=True),
        sa.CheckConstraint("expires_at > issued_at", name="ck_refresh_sessions_expiry"),
        sa.CheckConstraint("state IN ('active', 'rotated', 'revoked', 'expired')", name="ck_refresh_sessions_state"),
        sa.UniqueConstraint("jti", name="uq_refresh_sessions_jti"),
        sa.UniqueConstraint("token_hash", name="uq_refresh_sessions_token_hash"),
    )
    op.create_index("ix_refresh_sessions_user_state_expiry", "refresh_sessions", ["user_id", "state", "expires_at"])
    op.create_index("ix_refresh_sessions_family_state", "refresh_sessions", ["family_id", "state"])
    op.create_index("ix_refresh_sessions_expiry_state", "refresh_sessions", ["expires_at", "state"])

    op.create_table(
        "inventory_quarantine",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("legacy_warehouse_id", sa.Integer(), nullable=True),
        sa.Column("legacy_on_hand", sa.Integer(), nullable=True),
        sa.Column("legacy_reserved", sa.Integer(), nullable=True),
        sa.Column("reason", sa.String(255), nullable=False),
        sa.Column("migration_revision", sa.String(32), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("detected_at", sa.DateTime(), nullable=False),
        sa.Column("reconciled_at", sa.DateTime(), nullable=True),
        sa.Column("reconciled_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("reconciliation_note", sa.Text(), nullable=True),
        sa.CheckConstraint("status IN ('Pending', 'Reconciled', 'Rejected')", name="ck_inventory_quarantine_status"),
        sa.UniqueConstraint("product_id", "migration_revision", name="uq_inventory_quarantine_product_revision"),
    )
    op.create_index("ix_inventory_quarantine_warehouse_status", "inventory_quarantine", ["warehouse_id", "status"])
    op.create_index("ix_inventory_quarantine_revision_status", "inventory_quarantine", ["migration_revision", "status"])

    bind = op.get_bind()
    detected_at = datetime.now(timezone.utc).replace(tzinfo=None)
    products = bind.execute(sa.text(
        "SELECT p.id, p.warehouse_id, p.quantity, p.reserved, p.reorder_level, "
        "w.id AS existing_warehouse_id "
        "FROM products p LEFT JOIN warehouses w ON w.id = p.warehouse_id"
    )).mappings().all()

    for product in products:
        product_id = product["id"]
        warehouse_id = product["warehouse_id"]
        on_hand = product["quantity"]
        reserved = product["reserved"]
        reorder_level = product["reorder_level"]
        existing_warehouse_id = product["existing_warehouse_id"]

        reason = None
        if existing_warehouse_id is None:
            reason = "Missing warehouse reference"
        elif on_hand is None or reserved is None:
            reason = "Missing legacy quantity or reservation"
        elif on_hand < 0:
            reason = "Negative legacy on-hand quantity"
        elif reserved < 0:
            reason = "Negative legacy reserved quantity"
        elif reserved > on_hand:
            reason = "Legacy reserved quantity exceeds on-hand"
        elif reorder_level is not None and reorder_level < 0:
            reason = "Negative legacy reorder level"

        if reason is not None:
            bind.execute(sa.text(
                "INSERT INTO inventory_quarantine "
                "(product_id, warehouse_id, legacy_warehouse_id, legacy_on_hand, legacy_reserved, "
                "reason, migration_revision, status, detected_at) "
                "VALUES (:product_id, :warehouse_id, :legacy_warehouse_id, :legacy_on_hand, "
                ":legacy_reserved, :reason, :revision, 'Pending', :detected_at)"
            ), {
                "product_id": product_id,
                "warehouse_id": existing_warehouse_id,
                "legacy_warehouse_id": warehouse_id,
                "legacy_on_hand": on_hand,
                "legacy_reserved": reserved,
                "reason": reason,
                "revision": MIGRATION_REVISION,
                "detected_at": detected_at,
            })
            continue

        bind.execute(sa.text(
            "INSERT INTO warehouse_stock "
            "(warehouse_id, product_id, on_hand, reserved, unallocated_reserved, reorder_level, version, updated_at) "
            "VALUES (:warehouse_id, :product_id, :on_hand, :reserved, :reserved, :reorder_level, 0, :updated_at)"
        ), {
            "warehouse_id": existing_warehouse_id,
            "product_id": product_id,
            "on_hand": on_hand,
            "reserved": reserved,
            "reorder_level": reorder_level if reorder_level is not None else 15,
            "updated_at": detected_at,
        })

    bindialect = bind.dialect.name
    if bindialect == "sqlite":
        op.execute(
            """
            CREATE TRIGGER prevent_stock_movement_update
            BEFORE UPDATE ON stock_movements
            BEGIN
                SELECT RAISE(ABORT, 'stock movements are append-only');
            END
            """
        )
        op.execute(
            """
            CREATE TRIGGER prevent_stock_movement_delete
            BEFORE DELETE ON stock_movements
            BEGIN
                SELECT RAISE(ABORT, 'stock movements are append-only');
            END
            """
        )
    elif bindialect == "postgresql":
        op.execute(
            """
            CREATE OR REPLACE FUNCTION prevent_stock_movement_mutation()
            RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'stock movements are append-only';
            END;
            $$ LANGUAGE plpgsql
            """
        )
        op.execute(
            """
            CREATE TRIGGER prevent_stock_movement_update
            BEFORE UPDATE ON stock_movements
            FOR EACH ROW EXECUTE FUNCTION prevent_stock_movement_mutation()
            """
        )
        op.execute(
            """
            CREATE TRIGGER prevent_stock_movement_delete
            BEFORE DELETE ON stock_movements
            FOR EACH ROW EXECUTE FUNCTION prevent_stock_movement_mutation()
            """
        )


def downgrade() -> None:
    raise RuntimeError(
        "M1 database foundation is forward-only in production: "
        "operational stock, reservation, audit, and session history must not be deleted."
    )
