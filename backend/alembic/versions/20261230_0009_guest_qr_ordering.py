"""Add account-free guest QR table ordering support to orders."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261230_0009"
down_revision: str | None = "20261229_0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "orders",
        "customer_user_id",
        existing_type=sa.dialects.postgresql.UUID(as_uuid=True),
        nullable=True,
    )
    op.add_column(
        "orders",
        sa.Column(
            "is_guest_order",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "orders",
        sa.Column("guest_name", sa.String(length=120), nullable=True),
    )
    op.create_check_constraint(
        "ck_orders_customer_or_guest_qr",
        "orders",
        (
            "customer_user_id IS NOT NULL OR "
            "(is_guest_order IS TRUE AND table_session_id IS NOT NULL AND order_type = 'dine_in')"
        ),
    )

    op.drop_index("uq_orders_customer_idempotency", table_name="orders")
    op.create_index(
        "uq_orders_customer_idempotency",
        "orders",
        ["customer_user_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL AND customer_user_id IS NOT NULL"),
    )
    op.create_index(
        "uq_orders_session_idempotency",
        "orders",
        ["table_session_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text(
            "idempotency_key IS NOT NULL AND customer_user_id IS NULL "
            "AND table_session_id IS NOT NULL"
        ),
    )


def downgrade() -> None:
    op.drop_index("uq_orders_session_idempotency", table_name="orders")
    op.drop_index("uq_orders_customer_idempotency", table_name="orders")
    op.execute(sa.text("DELETE FROM orders WHERE customer_user_id IS NULL"))
    op.create_index(
        "uq_orders_customer_idempotency",
        "orders",
        ["customer_user_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.drop_constraint("ck_orders_customer_or_guest_qr", "orders", type_="check")
    op.drop_column("orders", "guest_name")
    op.drop_column("orders", "is_guest_order")
    op.alter_column(
        "orders",
        "customer_user_id",
        existing_type=sa.dialects.postgresql.UUID(as_uuid=True),
        nullable=False,
    )
