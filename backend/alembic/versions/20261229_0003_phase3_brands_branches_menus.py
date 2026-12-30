"""Phase 3: brand/branch profiles, shared menus, variants/add-ons, and branch overrides.

Revision ID: 20261229_0003
Revises: 20261229_0002
Create Date: 2026-12-29 12:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261229_0003"
down_revision: str | None = "20261229_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

option_group_type_enum = postgresql.ENUM(
    "variant",
    "addon",
    name="option_group_type",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    option_group_type_enum.create(bind, checkfirst=True)

    # Extend brands profile
    op.add_column("brands", sa.Column("description", sa.Text(), nullable=True))
    op.add_column("brands", sa.Column("logo_url", sa.String(length=500), nullable=True))
    op.add_column("brands", sa.Column("contact_email", sa.String(length=320), nullable=True))
    op.add_column("brands", sa.Column("contact_phone", sa.String(length=32), nullable=True))
    op.add_column("brands", sa.Column("website_url", sa.String(length=500), nullable=True))
    op.add_column(
        "brands",
        sa.Column(
            "cuisine_types",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column(
        "brands",
        sa.Column("is_public", sa.Boolean(), server_default="true", nullable=False),
    )

    # Extend branches profile and add composite unique key including brand_id
    op.add_column("branches", sa.Column("state_region", sa.String(length=100), nullable=True))
    op.add_column("branches", sa.Column("postal_code", sa.String(length=32), nullable=True))
    op.add_column("branches", sa.Column("contact_email", sa.String(length=320), nullable=True))
    op.add_column("branches", sa.Column("contact_phone", sa.String(length=32), nullable=True))
    op.add_column(
        "branches",
        sa.Column(
            "operating_hours",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column(
        "branches",
        sa.Column("is_ordering_enabled", sa.Boolean(), server_default="true", nullable=False),
    )
    op.add_column(
        "branches",
        sa.Column("supports_dine_in", sa.Boolean(), server_default="true", nullable=False),
    )
    op.add_column(
        "branches",
        sa.Column("supports_takeaway", sa.Boolean(), server_default="true", nullable=False),
    )
    op.add_column(
        "branches",
        sa.Column("supports_delivery", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column(
        "branches",
        sa.Column(
            "branch_config",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    op.create_unique_constraint(
        "uq_branches_id_tenant_brand",
        "branches",
        ["id", "tenant_id", "brand_id"],
    )

    # Menu categories
    op.create_table(
        "menu_categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("brand_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_visible", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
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
            name="fk_menu_categories_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["brand_id", "tenant_id"],
            ["brands.id", "brands.tenant_id"],
            name="fk_menu_categories_brand_tenant",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_menu_categories"),
        sa.UniqueConstraint(
            "id",
            "tenant_id",
            "brand_id",
            name="uq_menu_categories_id_tenant_brand",
        ),
    )
    op.create_index("ix_menu_categories_tenant_id", "menu_categories", ["tenant_id"])
    op.create_index("ix_menu_categories_brand_id", "menu_categories", ["brand_id"])
    op.create_index("ix_menu_categories_archived_at", "menu_categories", ["archived_at"])

    # Menu items
    op.create_table(
        "menu_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("brand_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "image_urls",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("base_price", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("prep_time_minutes", sa.Integer(), server_default="15", nullable=False),
        sa.Column(
            "dietary_labels",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("is_available", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint("base_price >= 0", name="ck_menu_items_base_price_non_negative"),
        sa.CheckConstraint(
            "prep_time_minutes >= 0 AND prep_time_minutes <= 480",
            name="ck_menu_items_prep_time_range",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_menu_items_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["brand_id", "tenant_id"],
            ["brands.id", "brands.tenant_id"],
            name="fk_menu_items_brand_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["category_id", "tenant_id", "brand_id"],
            ["menu_categories.id", "menu_categories.tenant_id", "menu_categories.brand_id"],
            name="fk_menu_items_category_tenant_brand",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_menu_items"),
        sa.UniqueConstraint("id", "tenant_id", "brand_id", name="uq_menu_items_id_tenant_brand"),
    )
    op.create_index("ix_menu_items_tenant_id", "menu_items", ["tenant_id"])
    op.create_index("ix_menu_items_brand_id", "menu_items", ["brand_id"])
    op.create_index("ix_menu_items_category_id", "menu_items", ["category_id"])
    op.create_index("ix_menu_items_archived_at", "menu_items", ["archived_at"])

    # Option groups (variants & add-ons)
    op.create_table(
        "menu_option_groups",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("brand_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("menu_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("group_type", option_group_type_enum, nullable=False),
        sa.Column("is_required", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("min_selections", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_selections", sa.Integer(), server_default="1", nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint("min_selections >= 0", name="ck_menu_option_groups_min_non_negative"),
        sa.CheckConstraint(
            "max_selections >= 1 AND max_selections >= min_selections",
            name="ck_menu_option_groups_max_ge_min",
        ),
        sa.CheckConstraint(
            "NOT is_required OR min_selections >= 1",
            name="ck_menu_option_groups_required_min",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_menu_option_groups_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["menu_item_id", "tenant_id", "brand_id"],
            ["menu_items.id", "menu_items.tenant_id", "menu_items.brand_id"],
            name="fk_menu_option_groups_item_tenant_brand",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_menu_option_groups"),
        sa.UniqueConstraint(
            "id", "tenant_id", "brand_id", name="uq_menu_option_groups_id_tenant_brand"
        ),
    )
    op.create_index("ix_menu_option_groups_tenant_id", "menu_option_groups", ["tenant_id"])
    op.create_index("ix_menu_option_groups_brand_id", "menu_option_groups", ["brand_id"])
    op.create_index("ix_menu_option_groups_menu_item_id", "menu_option_groups", ["menu_item_id"])
    op.create_index("ix_menu_option_groups_archived_at", "menu_option_groups", ["archived_at"])

    # Options
    op.create_table(
        "menu_options",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("brand_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("option_group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column(
            "price_adjustment",
            sa.Numeric(precision=10, scale=2),
            server_default="0.00",
            nullable=False,
        ),
        sa.Column("is_default", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("is_available", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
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
            name="fk_menu_options_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["option_group_id", "tenant_id", "brand_id"],
            [
                "menu_option_groups.id",
                "menu_option_groups.tenant_id",
                "menu_option_groups.brand_id",
            ],
            name="fk_menu_options_group_tenant_brand",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_menu_options"),
        sa.UniqueConstraint("id", "tenant_id", "brand_id", name="uq_menu_options_id_tenant_brand"),
    )
    op.create_index("ix_menu_options_tenant_id", "menu_options", ["tenant_id"])
    op.create_index("ix_menu_options_brand_id", "menu_options", ["brand_id"])
    op.create_index("ix_menu_options_option_group_id", "menu_options", ["option_group_id"])
    op.create_index("ix_menu_options_archived_at", "menu_options", ["archived_at"])

    # Branch item overrides
    op.create_table(
        "branch_menu_item_overrides",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("brand_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("menu_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("price_override", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("is_available_override", sa.Boolean(), nullable=True),
        sa.Column("prep_time_override_minutes", sa.Integer(), nullable=True),
        sa.Column(
            "branch_config",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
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
        sa.CheckConstraint(
            "price_override IS NULL OR price_override >= 0",
            name="ck_branch_item_overrides_price_non_negative",
        ),
        sa.CheckConstraint(
            "prep_time_override_minutes IS NULL OR "
            "(prep_time_override_minutes >= 0 AND prep_time_override_minutes <= 480)",
            name="ck_branch_item_overrides_prep_time_range",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_branch_menu_item_overrides_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id", "tenant_id", "brand_id"],
            ["branches.id", "branches.tenant_id", "branches.brand_id"],
            name="fk_branch_item_overrides_branch_tenant_brand",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["menu_item_id", "tenant_id", "brand_id"],
            ["menu_items.id", "menu_items.tenant_id", "menu_items.brand_id"],
            name="fk_branch_item_overrides_item_tenant_brand",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"],
            ["users.id"],
            name="fk_branch_menu_item_overrides_updated_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_branch_menu_item_overrides"),
        sa.UniqueConstraint(
            "branch_id",
            "menu_item_id",
            name="uq_branch_menu_item_overrides_branch_item",
        ),
    )
    op.create_index(
        "ix_branch_menu_item_overrides_tenant_id", "branch_menu_item_overrides", ["tenant_id"]
    )
    op.create_index(
        "ix_branch_menu_item_overrides_brand_id", "branch_menu_item_overrides", ["brand_id"]
    )
    op.create_index(
        "ix_branch_menu_item_overrides_branch_id", "branch_menu_item_overrides", ["branch_id"]
    )
    op.create_index(
        "ix_branch_menu_item_overrides_menu_item_id", "branch_menu_item_overrides", ["menu_item_id"]
    )

    # Branch option overrides
    op.create_table(
        "branch_menu_option_overrides",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("brand_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("menu_option_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("is_available_override", sa.Boolean(), nullable=True),
        sa.Column("price_adjustment_override", sa.Numeric(precision=10, scale=2), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_branch_menu_option_overrides_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id", "tenant_id", "brand_id"],
            ["branches.id", "branches.tenant_id", "branches.brand_id"],
            name="fk_branch_option_overrides_branch_tenant_brand",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["menu_option_id", "tenant_id", "brand_id"],
            ["menu_options.id", "menu_options.tenant_id", "menu_options.brand_id"],
            name="fk_branch_option_overrides_option_tenant_brand",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"],
            ["users.id"],
            name="fk_branch_menu_option_overrides_updated_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_branch_menu_option_overrides"),
        sa.UniqueConstraint(
            "branch_id",
            "menu_option_id",
            name="uq_branch_menu_option_overrides_branch_option",
        ),
    )
    op.create_index(
        "ix_branch_menu_option_overrides_tenant_id", "branch_menu_option_overrides", ["tenant_id"]
    )
    op.create_index(
        "ix_branch_menu_option_overrides_brand_id", "branch_menu_option_overrides", ["brand_id"]
    )
    op.create_index(
        "ix_branch_menu_option_overrides_branch_id", "branch_menu_option_overrides", ["branch_id"]
    )
    op.create_index(
        "ix_branch_menu_option_overrides_menu_option_id",
        "branch_menu_option_overrides",
        ["menu_option_id"],
    )


def downgrade() -> None:
    op.drop_table("branch_menu_option_overrides")
    op.drop_table("branch_menu_item_overrides")
    op.drop_table("menu_options")
    op.drop_table("menu_option_groups")
    op.drop_table("menu_items")
    op.drop_table("menu_categories")

    op.drop_constraint("uq_branches_id_tenant_brand", "branches", type_="unique")
    op.drop_column("branches", "branch_config")
    op.drop_column("branches", "supports_delivery")
    op.drop_column("branches", "supports_takeaway")
    op.drop_column("branches", "supports_dine_in")
    op.drop_column("branches", "is_ordering_enabled")
    op.drop_column("branches", "operating_hours")
    op.drop_column("branches", "contact_phone")
    op.drop_column("branches", "contact_email")
    op.drop_column("branches", "postal_code")
    op.drop_column("branches", "state_region")

    op.drop_column("brands", "is_public")
    op.drop_column("brands", "cuisine_types")
    op.drop_column("brands", "website_url")
    op.drop_column("brands", "contact_phone")
    op.drop_column("brands", "contact_email")
    op.drop_column("brands", "logo_url")
    op.drop_column("brands", "description")

    option_group_type_enum.drop(op.get_bind(), checkfirst=True)
