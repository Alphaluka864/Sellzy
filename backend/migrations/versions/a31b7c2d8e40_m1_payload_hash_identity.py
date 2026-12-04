"""M1 payload-hash idempotency identity

Revision ID: a31b7c2d8e40
Revises: 9f4d2a1c6b7e
Create Date: 2026-12-03

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a31b7c2d8e40"
down_revision: Union[str, Sequence[str], None] = "9f4d2a1c6b7e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    movement_count = bind.scalar(sa.text("SELECT COUNT(*) FROM stock_movements"))
    status_count = bind.scalar(sa.text("SELECT COUNT(*) FROM order_status_changes"))
    if movement_count or status_count:
        raise RuntimeError(
            "M1 payload-hash migration cannot safely backfill existing stock movements "
            "or order-status changes. M1 domain operations have not been implemented, "
            "so existing operational records require explicit reconciliation."
        )

    with op.batch_alter_table("stock_movements", schema=None) as batch_op:
        batch_op.add_column(sa.Column("payload_hash", sa.String(length=64), nullable=False))
        batch_op.create_check_constraint(
            "ck_stock_movements_payload_hash_length",
            "length(payload_hash) = 64",
        )

    with op.batch_alter_table("stock_reservations", schema=None) as batch_op:
        batch_op.create_check_constraint(
            "ck_stock_reservations_payload_hash_length",
            "length(payload_hash) = 64",
        )

    with op.batch_alter_table("order_status_changes", schema=None) as batch_op:
        batch_op.add_column(sa.Column("payload_hash", sa.String(length=64), nullable=False))
        batch_op.create_check_constraint(
            "ck_order_status_changes_payload_hash_length",
            "length(payload_hash) = 64",
        )

    bindialect = bind.dialect.name
    if bindialect == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS prevent_stock_movement_update")
        op.execute("DROP TRIGGER IF EXISTS prevent_stock_movement_delete")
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
        op.execute("DROP TRIGGER IF EXISTS prevent_stock_movement_update ON stock_movements")
        op.execute("DROP TRIGGER IF EXISTS prevent_stock_movement_delete ON stock_movements")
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
        "M1 payload-hash migration is forward-only in production: "
        "idempotency identity and operational history must not be deleted."
    )
