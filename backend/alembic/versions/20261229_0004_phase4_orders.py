"""Phase 4: customer orders and immutable item/option snapshots.

Revision ID: 20261229_0004
Revises: 20261229_0003
Create Date: 2026-12-29 12:45:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261229_0004"
down_revision: str | None = "20261229_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

order_type_enum = postgresql.ENUM(
    "dine_in", "takeaway", "delivery", name="order_type", create_type=False
)
order_status_enum = postgresql.ENUM(
    "pending",
    "confirmed",
    "preparing",
    "ready",
    "completed",
    "cancelled",
    name="order_status",
    create_type=False,
)
payment_method_enum = postgresql.ENUM(
    "pay_at_counter",
    "cash_on_delivery",
    "pending_online",
    name="payment_method",
    create_type=False,
)
payment_status_enum = postgresql.ENUM(
    "pending_payment",
    "pay_at_counter",
    "pay_on_delivery",
    "paid",
    name="payment_status",
    create_type=False,
)
option_group_type_enum = postgresql.ENUM(
    "variant", "addon", name="option_group_type", create_type=False
)


def upgrade() -> None:
    bind = op.get_bind()
    order_type_enum.create(bind, checkfirst=True)
    order_status_enum.create(bind, checkfirst=True)
    payment_method_enum.create(bind, checkfirst=True)
    payment_status_enum.create(bind, checkfirst=True)

    op.create_table(
        "orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("brand_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_number", sa.String(length=40), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=True),
        sa.Column("order_type", order_type_enum, nullable=False),
        sa.Column("status", order_status_enum, server_default="pending", nullable=False),
        sa.Column(
            "payment_method",
            payment_method_enum,
            server_default="pay_at_counter",
            nullable=False,
        ),
        sa.Column(
            "payment_status",
            payment_status_enum,
            server_default="pending_payment",
            nullable=False,
        ),
        sa.Column("currency_code", sa.String(length=3), server_default="USD", nullable=False),
        sa.Column("subtotal", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column(
            "tax_rate_percent",
            sa.Numeric(precision=5, scale=2),
            server_default="0.00",
            nullable=False,
        ),
        sa.Column(
            "tax_amount", sa.Numeric(precision=10, scale=2), server_default="0.00", nullable=False
        ),
        sa.Column(
            "delivery_fee",
            sa.Numeric(precision=10, scale=2),
            server_default="0.00",
            nullable=False,
        ),
        sa.Column(
            "discount_amount",
            sa.Numeric(precision=10, scale=2),
            server_default="0.00",
            nullable=False,
        ),
        sa.Column("total_amount", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("brand_name_snapshot", sa.String(length=200), nullable=False),
        sa.Column("branch_name_snapshot", sa.String(length=200), nullable=False),
        sa.Column("branch_code_snapshot", sa.String(length=64), nullable=False),
        sa.Column("table_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("table_label", sa.String(length=64), nullable=True),
        sa.Column(
            "dine_in_info",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "delivery_address",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "pickup_info",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("customer_notes", sa.Text(), nullable=True),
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
        sa.CheckConstraint("subtotal >= 0", name="ck_orders_subtotal_non_negative"),
        sa.CheckConstraint(
            "tax_rate_percent >= 0 AND tax_rate_percent <= 100",
            name="ck_orders_tax_rate_range",
        ),
        sa.CheckConstraint("tax_amount >= 0", name="ck_orders_tax_non_negative"),
        sa.CheckConstraint("delivery_fee >= 0", name="ck_orders_delivery_fee_non_negative"),
        sa.CheckConstraint("discount_amount >= 0", name="ck_orders_discount_non_negative"),
        sa.CheckConstraint("total_amount >= 0", name="ck_orders_total_non_negative"),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_orders_tenant_id_tenants", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["brand_id", "tenant_id"],
            ["brands.id", "brands.tenant_id"],
            name="fk_orders_brand_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id", "tenant_id", "brand_id"],
            ["branches.id", "branches.tenant_id", "branches.brand_id"],
            name="fk_orders_branch_tenant_brand",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["customer_user_id"],
            ["users.id"],
            name="fk_orders_customer_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_orders"),
        sa.UniqueConstraint("id", "tenant_id", name="uq_orders_id_tenant"),
        sa.UniqueConstraint("order_number", name="uq_orders_order_number"),
    )
    op.create_index("ix_orders_tenant_id", "orders", ["tenant_id"])
    op.create_index("ix_orders_brand_id", "orders", ["brand_id"])
    op.create_index("ix_orders_branch_id", "orders", ["branch_id"])
    op.create_index("ix_orders_customer_user_id", "orders", ["customer_user_id"])
    op.create_index("ix_orders_order_number", "orders", ["order_number"], unique=True)
    op.create_index("ix_orders_idempotency_key", "orders", ["idempotency_key"])
    op.create_index("ix_orders_order_type", "orders", ["order_type"])
    op.create_index("ix_orders_status", "orders", ["status"])
    op.create_index("ix_orders_table_id", "orders", ["table_id"])
    op.create_index(
        "uq_orders_customer_idempotency",
        "orders",
        ["customer_user_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "order_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("menu_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("item_name_snapshot", sa.String(length=200), nullable=False),
        sa.Column("item_description_snapshot", sa.Text(), nullable=True),
        sa.Column("item_version_snapshot", sa.Integer(), server_default="1", nullable=False),
        sa.Column("base_unit_price_snapshot", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column(
            "options_total_snapshot",
            sa.Numeric(precision=10, scale=2),
            server_default="0.00",
            nullable=False,
        ),
        sa.Column("unit_price_snapshot", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("line_total", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("item_notes", sa.Text(), nullable=True),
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
        sa.CheckConstraint("quantity >= 1", name="ck_order_items_quantity_positive"),
        sa.CheckConstraint(
            "base_unit_price_snapshot >= 0", name="ck_order_items_base_non_negative"
        ),
        sa.CheckConstraint("unit_price_snapshot >= 0", name="ck_order_items_unit_non_negative"),
        sa.CheckConstraint("line_total >= 0", name="ck_order_items_line_total_non_negative"),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_order_items_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_id", "tenant_id"],
            ["orders.id", "orders.tenant_id"],
            name="fk_order_items_order_tenant",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["menu_item_id"],
            ["menu_items.id"],
            name="fk_order_items_menu_item_id_menu_items",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_order_items"),
        sa.UniqueConstraint("id", "tenant_id", name="uq_order_items_id_tenant"),
    )
    op.create_index("ix_order_items_tenant_id", "order_items", ["tenant_id"])
    op.create_index("ix_order_items_order_id", "order_items", ["order_id"])
    op.create_index("ix_order_items_menu_item_id", "order_items", ["menu_item_id"])

    op.create_table(
        "order_item_options",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("menu_option_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("group_name_snapshot", sa.String(length=160), nullable=False),
        sa.Column("group_type_snapshot", option_group_type_enum, nullable=False),
        sa.Column("option_name_snapshot", sa.String(length=160), nullable=False),
        sa.Column("price_adjustment_snapshot", sa.Numeric(precision=10, scale=2), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_order_item_options_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_item_id", "tenant_id"],
            ["order_items.id", "order_items.tenant_id"],
            name="fk_order_item_options_item_tenant",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["menu_option_id"],
            ["menu_options.id"],
            name="fk_order_item_options_menu_option_id_menu_options",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_order_item_options"),
    )
    op.create_index("ix_order_item_options_tenant_id", "order_item_options", ["tenant_id"])
    op.create_index("ix_order_item_options_order_item_id", "order_item_options", ["order_item_id"])
    op.create_index(
        "ix_order_item_options_menu_option_id", "order_item_options", ["menu_option_id"]
    )


def downgrade() -> None:
    op.drop_table("order_item_options")
    op.drop_table("order_items")
    op.drop_table("orders")

    bind = op.get_bind()
    payment_status_enum.drop(bind, checkfirst=True)
    payment_method_enum.drop(bind, checkfirst=True)
    order_status_enum.drop(bind, checkfirst=True)
    order_type_enum.drop(bind, checkfirst=True)
