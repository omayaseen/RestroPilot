"""Phase 5: order lifecycle statuses, status history audit log, and operations metadata.

Revision ID: 20261229_0005
Revises: 20261229_0004
Create Date: 2026-12-29 12:55:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261229_0005"
down_revision: str | None = "20261229_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

order_status_v2_enum = postgresql.ENUM(
    "placed",
    "accepted",
    "rejected",
    "preparing",
    "ready",
    "out_for_delivery",
    "delivered",
    "completed",
    "cancelled",
    name="order_status",
    create_type=False,
)


def upgrade() -> None:
    # Transactional replacement of order_status enum preserving existing rows.
    op.execute("ALTER TABLE orders ALTER COLUMN status DROP DEFAULT")
    op.execute("ALTER TYPE order_status RENAME TO order_status_old")
    op.execute(
        "CREATE TYPE order_status AS ENUM ("
        "'placed', 'accepted', 'rejected', 'preparing', 'ready', "
        "'out_for_delivery', 'delivered', 'completed', 'cancelled'"
        ")"
    )
    op.execute(
        "ALTER TABLE orders ALTER COLUMN status TYPE order_status USING ("
        "CASE status::text "
        "WHEN 'pending' THEN 'placed' "
        "WHEN 'confirmed' THEN 'accepted' "
        "ELSE status::text END"
        ")::order_status"
    )
    op.execute("ALTER TABLE orders ALTER COLUMN status SET DEFAULT 'placed'")
    op.execute("DROP TYPE order_status_old")

    # Add operational metadata columns & composite indexes on orders
    op.add_column("orders", sa.Column("version", sa.Integer(), server_default="1", nullable=False))
    op.add_column(
        "orders",
        sa.Column(
            "status_updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column("orders", sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "orders", sa.Column("paid_by_user_id", postgresql.UUID(as_uuid=True), nullable=True)
    )
    op.add_column("orders", sa.Column("served_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "orders", sa.Column("served_by_user_id", postgresql.UUID(as_uuid=True), nullable=True)
    )
    op.create_foreign_key(
        "fk_orders_paid_by_user_id_users",
        "orders",
        "users",
        ["paid_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_orders_served_by_user_id_users",
        "orders",
        "users",
        ["served_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_orders_tenant_branch_created",
        "orders",
        ["tenant_id", "branch_id", "created_at"],
    )
    op.create_index(
        "ix_orders_tenant_branch_status",
        "orders",
        ["tenant_id", "branch_id", "status"],
    )

    # Order status history audit log
    op.create_table(
        "order_status_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_status", order_status_v2_enum, nullable=True),
        sa.Column("to_status", order_status_v2_enum, nullable=False),
        sa.Column("changed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("changed_by_name_snapshot", sa.String(length=200), nullable=True),
        sa.Column("changed_by_role", sa.String(length=32), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_order_status_history_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_id", "tenant_id"],
            ["orders.id", "orders.tenant_id"],
            name="fk_order_status_history_order_tenant",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["changed_by_user_id"],
            ["users.id"],
            name="fk_order_status_history_changed_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_order_status_history"),
    )
    op.create_index("ix_order_status_history_tenant_id", "order_status_history", ["tenant_id"])
    op.create_index("ix_order_status_history_order_id", "order_status_history", ["order_id"])
    op.create_index("ix_order_status_history_created_at", "order_status_history", ["created_at"])


def downgrade() -> None:
    op.drop_table("order_status_history")

    op.drop_index("ix_orders_tenant_branch_status", table_name="orders")
    op.drop_index("ix_orders_tenant_branch_created", table_name="orders")
    op.drop_constraint("fk_orders_served_by_user_id_users", "orders", type_="foreignkey")
    op.drop_constraint("fk_orders_paid_by_user_id_users", "orders", type_="foreignkey")
    op.drop_column("orders", "served_by_user_id")
    op.drop_column("orders", "served_at")
    op.drop_column("orders", "paid_by_user_id")
    op.drop_column("orders", "paid_at")
    op.drop_column("orders", "status_updated_at")
    op.drop_column("orders", "version")

    op.execute("ALTER TABLE orders ALTER COLUMN status DROP DEFAULT")
    op.execute("ALTER TYPE order_status RENAME TO order_status_v2")
    op.execute(
        "CREATE TYPE order_status AS ENUM ("
        "'pending', 'confirmed', 'preparing', 'ready', 'completed', 'cancelled'"
        ")"
    )
    op.execute(
        "ALTER TABLE orders ALTER COLUMN status TYPE order_status USING ("
        "CASE status::text "
        "WHEN 'placed' THEN 'pending' "
        "WHEN 'accepted' THEN 'confirmed' "
        "WHEN 'rejected' THEN 'cancelled' "
        "WHEN 'out_for_delivery' THEN 'ready' "
        "WHEN 'delivered' THEN 'completed' "
        "ELSE status::text END"
        ")::order_status"
    )
    op.execute("ALTER TABLE orders ALTER COLUMN status SET DEFAULT 'pending'")
    op.execute("DROP TYPE order_status_v2")
