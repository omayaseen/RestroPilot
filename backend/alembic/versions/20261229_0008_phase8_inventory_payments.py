"""Phase 8: branch-level inventory, immutable stock adjustments, Razorpay payments & webhooks.

Revision ID: 20261229_0008
Revises: 20261229_0007
Create Date: 2026-12-29 17:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261229_0008"
down_revision: str | None = "20261229_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

inventory_adjustment_reason_enum = postgresql.ENUM(
    "initial_setup",
    "manual_restock",
    "manual_deduction",
    "manual_set",
    "order_deduction",
    "order_restore",
    "spoilage",
    name="inventory_adjustment_reason",
    create_type=False,
)

payment_provider_enum = postgresql.ENUM(
    "manual",
    "razorpay",
    name="payment_provider",
    create_type=False,
)

payment_transaction_status_enum = postgresql.ENUM(
    "created",
    "authorized",
    "captured",
    "failed",
    "refunded",
    "partially_refunded",
    name="payment_transaction_status",
    create_type=False,
)

payment_method_enum = postgresql.ENUM(
    "pay_at_counter",
    "cash_on_delivery",
    "pending_online",
    name="payment_method",
    create_type=False,
)


def upgrade() -> None:
    # Transactional replacement of payment_status enum to add failed / refunded / partially_refunded
    op.execute("ALTER TABLE orders ALTER COLUMN payment_status DROP DEFAULT")
    op.execute("ALTER TYPE payment_status RENAME TO payment_status_old")
    op.execute(
        "CREATE TYPE payment_status AS ENUM ("
        "'pending_payment', 'pay_at_counter', 'pay_on_delivery', 'paid', "
        "'failed', 'refunded', 'partially_refunded'"
        ")"
    )
    op.execute(
        "ALTER TABLE orders ALTER COLUMN payment_status TYPE payment_status "
        "USING payment_status::text::payment_status"
    )
    op.execute("ALTER TABLE orders ALTER COLUMN payment_status SET DEFAULT 'pending_payment'")
    op.execute("DROP TYPE payment_status_old")

    bind = op.get_bind()
    inventory_adjustment_reason_enum.create(bind, checkfirst=True)
    payment_provider_enum.create(bind, checkfirst=True)
    payment_transaction_status_enum.create(bind, checkfirst=True)

    # Branch Menu Item Inventory
    op.create_table(
        "branch_menu_item_inventory",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("brand_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("menu_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("is_tracked", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("quantity_on_hand", sa.Integer(), server_default="0", nullable=False),
        sa.Column("low_stock_threshold", sa.Integer(), server_default="5", nullable=False),
        sa.Column("unit", sa.String(length=32), server_default="portions", nullable=False),
        sa.Column("auto_disable_on_zero", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("auto_disabled_by_stock", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("updated_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_branch_menu_item_inventory"),
        sa.UniqueConstraint(
            "branch_id", "menu_item_id", name="uq_branch_item_inventory_branch_item"
        ),
        sa.UniqueConstraint(
            "id", "tenant_id", "branch_id", name="uq_branch_item_inventory_id_tenant_branch"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_branch_menu_item_inventory_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id", "tenant_id", "brand_id"],
            ["branches.id", "branches.tenant_id", "branches.brand_id"],
            name="fk_branch_item_inv_branch_tenant_brand",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["menu_item_id", "tenant_id", "brand_id"],
            ["menu_items.id", "menu_items.tenant_id", "menu_items.brand_id"],
            name="fk_branch_item_inv_item_tenant_brand",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"],
            ["users.id"],
            name="fk_branch_menu_item_inventory_updated_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.CheckConstraint("quantity_on_hand >= 0", name="ck_branch_item_inv_qty_non_negative"),
        sa.CheckConstraint("low_stock_threshold >= 0", name="ck_branch_item_inv_threshold_non_neg"),
    )
    op.create_index(
        "ix_branch_menu_item_inventory_tenant_id", "branch_menu_item_inventory", ["tenant_id"]
    )
    op.create_index(
        "ix_branch_menu_item_inventory_brand_id", "branch_menu_item_inventory", ["brand_id"]
    )
    op.create_index(
        "ix_branch_menu_item_inventory_branch_id", "branch_menu_item_inventory", ["branch_id"]
    )
    op.create_index(
        "ix_branch_menu_item_inventory_menu_item_id",
        "branch_menu_item_inventory",
        ["menu_item_id"],
    )
    op.create_index(
        "ix_branch_item_inv_tenant_branch",
        "branch_menu_item_inventory",
        ["tenant_id", "branch_id"],
    )

    # Immutable Inventory Adjustments Ledger
    op.create_table(
        "inventory_adjustments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("inventory_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("menu_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reason", inventory_adjustment_reason_enum, nullable=False),
        sa.Column("quantity_delta", sa.Integer(), nullable=False),
        sa.Column("quantity_before", sa.Integer(), nullable=False),
        sa.Column("quantity_after", sa.Integer(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("performed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("performed_by_name_snapshot", sa.String(length=200), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_inventory_adjustments"),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_inventory_adjustments_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["inventory_id", "tenant_id", "branch_id"],
            [
                "branch_menu_item_inventory.id",
                "branch_menu_item_inventory.tenant_id",
                "branch_menu_item_inventory.branch_id",
            ],
            name="fk_inv_adj_inventory_tenant_branch",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["menu_item_id"],
            ["menu_items.id"],
            name="fk_inventory_adjustments_menu_item_id_menu_items",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name="fk_inventory_adjustments_order_id_orders",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["performed_by_user_id"],
            ["users.id"],
            name="fk_inventory_adjustments_performed_by_user_id_users",
            ondelete="SET NULL",
        ),
    )
    op.create_index("ix_inventory_adjustments_tenant_id", "inventory_adjustments", ["tenant_id"])
    op.create_index("ix_inventory_adjustments_branch_id", "inventory_adjustments", ["branch_id"])
    op.create_index(
        "ix_inventory_adjustments_inventory_id", "inventory_adjustments", ["inventory_id"]
    )
    op.create_index(
        "ix_inventory_adjustments_menu_item_id", "inventory_adjustments", ["menu_item_id"]
    )
    op.create_index("ix_inventory_adjustments_order_id", "inventory_adjustments", ["order_id"])
    op.create_index("ix_inventory_adjustments_reason", "inventory_adjustments", ["reason"])
    op.create_index("ix_inventory_adjustments_created_at", "inventory_adjustments", ["created_at"])
    op.create_index(
        "ix_inv_adj_tenant_branch_created",
        "inventory_adjustments",
        ["tenant_id", "branch_id", "created_at"],
    )
    op.create_index("ix_inv_adj_order_reason", "inventory_adjustments", ["order_id", "reason"])

    # Payment Transactions
    op.create_table(
        "payment_transactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("provider", payment_provider_enum, nullable=False),
        sa.Column("payment_method", payment_method_enum, nullable=False),
        sa.Column(
            "status",
            payment_transaction_status_enum,
            server_default="created",
            nullable=False,
        ),
        sa.Column("amount", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("currency_code", sa.String(length=3), server_default="USD", nullable=False),
        sa.Column("provider_order_id", sa.String(length=120), nullable=True),
        sa.Column("provider_payment_id", sa.String(length=120), nullable=True),
        sa.Column("provider_signature", sa.String(length=256), nullable=True),
        sa.Column("failure_code", sa.String(length=100), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column(
            "refunded_amount",
            sa.Numeric(precision=10, scale=2),
            server_default="0.00",
            nullable=False,
        ),
        sa.Column("refund_reference", sa.String(length=120), nullable=True),
        sa.Column("refund_status", sa.String(length=40), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "provider_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_payment_transactions"),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_payment_transactions_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_id", "tenant_id"],
            ["orders.id", "orders.tenant_id"],
            name="fk_payment_tx_order_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id", "tenant_id"],
            ["branches.id", "branches.tenant_id"],
            name="fk_payment_tx_branch_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["customer_user_id"],
            ["users.id"],
            name="fk_payment_transactions_customer_user_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["verified_by_user_id"],
            ["users.id"],
            name="fk_payment_transactions_verified_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.CheckConstraint("amount > 0", name="ck_payment_tx_amount_positive"),
        sa.CheckConstraint(
            "refunded_amount >= 0 AND refunded_amount <= amount",
            name="ck_payment_tx_refund_range",
        ),
    )
    op.create_index("ix_payment_transactions_tenant_id", "payment_transactions", ["tenant_id"])
    op.create_index("ix_payment_transactions_branch_id", "payment_transactions", ["branch_id"])
    op.create_index("ix_payment_transactions_order_id", "payment_transactions", ["order_id"])
    op.create_index(
        "ix_payment_transactions_customer_user_id", "payment_transactions", ["customer_user_id"]
    )
    op.create_index("ix_payment_transactions_status", "payment_transactions", ["status"])
    op.create_index(
        "ix_payment_transactions_provider_order_id",
        "payment_transactions",
        ["provider_order_id"],
    )
    op.create_index(
        "ix_payment_tx_tenant_branch_created",
        "payment_transactions",
        ["tenant_id", "branch_id", "created_at"],
    )
    op.create_index(
        "uq_payment_tx_provider_payment_id",
        "payment_transactions",
        ["provider_payment_id"],
        unique=True,
        postgresql_where=sa.text("provider_payment_id IS NOT NULL"),
    )
    op.create_index(
        "uq_payment_tx_one_captured_per_order",
        "payment_transactions",
        ["order_id"],
        unique=True,
        postgresql_where=sa.text("status = 'captured'"),
    )

    # Idempotent Payment Webhook Events
    op.create_table(
        "payment_webhook_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("event_id", sa.String(length=128), nullable=False),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("payment_transaction_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("signature_valid", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("processed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("processing_error", sa.Text(), nullable=True),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_payment_webhook_events"),
        sa.UniqueConstraint("event_id", name="uq_payment_webhook_events_event_id"),
    )
    op.create_index("ix_payment_webhook_events_provider", "payment_webhook_events", ["provider"])
    op.create_index(
        "ix_payment_webhook_events_event_id", "payment_webhook_events", ["event_id"], unique=True
    )
    op.create_index(
        "ix_payment_webhook_events_event_type", "payment_webhook_events", ["event_type"]
    )
    op.create_index("ix_payment_webhook_events_tenant_id", "payment_webhook_events", ["tenant_id"])
    op.create_index("ix_payment_webhook_events_order_id", "payment_webhook_events", ["order_id"])


def downgrade() -> None:
    op.drop_table("payment_webhook_events")
    op.drop_table("payment_transactions")
    op.drop_table("inventory_adjustments")
    op.drop_table("branch_menu_item_inventory")

    bind = op.get_bind()
    payment_transaction_status_enum.drop(bind, checkfirst=True)
    payment_provider_enum.drop(bind, checkfirst=True)
    inventory_adjustment_reason_enum.drop(bind, checkfirst=True)

    op.execute("ALTER TABLE orders ALTER COLUMN payment_status DROP DEFAULT")
    op.execute("ALTER TYPE payment_status RENAME TO payment_status_v2")
    op.execute(
        "CREATE TYPE payment_status AS ENUM ("
        "'pending_payment', 'pay_at_counter', 'pay_on_delivery', 'paid'"
        ")"
    )
    op.execute(
        "ALTER TABLE orders ALTER COLUMN payment_status TYPE payment_status USING ("
        "CASE payment_status::text "
        "WHEN 'failed' THEN 'pending_payment' "
        "WHEN 'refunded' THEN 'paid' "
        "WHEN 'partially_refunded' THEN 'paid' "
        "ELSE payment_status::text END"
        ")::payment_status"
    )
    op.execute("ALTER TABLE orders ALTER COLUMN payment_status SET DEFAULT 'pending_payment'")
    op.execute("DROP TYPE payment_status_v2")
