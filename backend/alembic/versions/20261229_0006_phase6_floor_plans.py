"""Phase 6: visual floor plans, dining sections, tables, version history, and order FK link.

Revision ID: 20261229_0006
Revises: 20261229_0005
Create Date: 2026-12-29 14:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261229_0006"
down_revision: str | None = "20261229_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

dining_section_type_enum = postgresql.ENUM(
    "indoor",
    "outdoor",
    "terrace",
    "private_dining",
    "bar",
    "lounge",
    "patio",
    "other",
    name="dining_section_type",
    create_type=False,
)

table_shape_enum = postgresql.ENUM(
    "round",
    "square",
    "rectangle",
    "oval",
    "custom",
    name="table_shape",
    create_type=False,
)

floor_plan_version_status_enum = postgresql.ENUM(
    "draft",
    "published",
    "archived",
    name="floor_plan_version_status",
    create_type=False,
)

table_operational_override_enum = postgresql.ENUM(
    "occupied",
    "cleaning",
    "unavailable",
    name="table_operational_override",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    dining_section_type_enum.create(bind, checkfirst=True)
    table_shape_enum.create(bind, checkfirst=True)
    floor_plan_version_status_enum.create(bind, checkfirst=True)
    table_operational_override_enum.create(bind, checkfirst=True)

    # Floors
    op.create_table(
        "floors",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("width", sa.Integer(), server_default="1200", nullable=False),
        sa.Column("height", sa.Integer(), server_default="800", nullable=False),
        sa.Column(
            "canvas_settings",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("display_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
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
        sa.PrimaryKeyConstraint("id", name="pk_floors"),
        sa.UniqueConstraint("id", "tenant_id", "branch_id", name="uq_floors_id_tenant_branch"),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_floors_tenant_id_tenants", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["branch_id", "tenant_id"],
            ["branches.id", "branches.tenant_id"],
            name="fk_floors_branch_tenant",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("width >= 400 AND width <= 5000", name="ck_floors_width_range"),
        sa.CheckConstraint("height >= 300 AND height <= 5000", name="ck_floors_height_range"),
        sa.CheckConstraint("display_order >= 0", name="ck_floors_display_order_non_negative"),
    )
    op.create_index("ix_floors_tenant_id", "floors", ["tenant_id"])
    op.create_index("ix_floors_branch_id", "floors", ["branch_id"])
    op.create_index(
        "ix_floors_tenant_branch_order", "floors", ["tenant_id", "branch_id", "display_order"]
    )

    # Dining Sections
    op.create_table(
        "dining_sections",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("floor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "section_type",
            dining_section_type_enum,
            server_default="indoor",
            nullable=False,
        ),
        sa.Column("pos_x", sa.Float(), server_default="0", nullable=False),
        sa.Column("pos_y", sa.Float(), server_default="0", nullable=False),
        sa.Column("width", sa.Float(), server_default="300", nullable=False),
        sa.Column("height", sa.Float(), server_default="220", nullable=False),
        sa.Column(
            "visual_props",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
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
        sa.PrimaryKeyConstraint("id", name="pk_dining_sections"),
        sa.UniqueConstraint(
            "id", "tenant_id", "branch_id", name="uq_dining_sections_id_tenant_branch"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_dining_sections_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id", "tenant_id"],
            ["branches.id", "branches.tenant_id"],
            name="fk_dining_sections_branch_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["floor_id", "tenant_id", "branch_id"],
            ["floors.id", "floors.tenant_id", "floors.branch_id"],
            name="fk_dining_sections_floor_tenant_branch",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("width > 0 AND width <= 5000", name="ck_dining_sections_width_range"),
        sa.CheckConstraint("height > 0 AND height <= 5000", name="ck_dining_sections_height_range"),
    )
    op.create_index("ix_dining_sections_tenant_id", "dining_sections", ["tenant_id"])
    op.create_index("ix_dining_sections_branch_id", "dining_sections", ["branch_id"])
    op.create_index("ix_dining_sections_floor_id", "dining_sections", ["floor_id"])
    op.create_index(
        "ix_dining_sections_tenant_branch_floor",
        "dining_sections",
        ["tenant_id", "branch_id", "floor_id"],
    )

    # Dining Tables
    op.create_table(
        "dining_tables",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("floor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("section_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("table_number", sa.String(length=64), nullable=False),
        sa.Column("capacity", sa.Integer(), server_default="4", nullable=False),
        sa.Column("shape", table_shape_enum, server_default="square", nullable=False),
        sa.Column("pos_x", sa.Float(), server_default="100", nullable=False),
        sa.Column("pos_y", sa.Float(), server_default="100", nullable=False),
        sa.Column("width", sa.Float(), server_default="80", nullable=False),
        sa.Column("height", sa.Float(), server_default="80", nullable=False),
        sa.Column("rotation", sa.Float(), server_default="0", nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "visual_props",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("operational_status_override", table_operational_override_enum, nullable=True),
        sa.Column("operational_status_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "operational_status_updated_by_user_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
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
        sa.PrimaryKeyConstraint("id", name="pk_dining_tables"),
        sa.UniqueConstraint(
            "id", "tenant_id", "branch_id", name="uq_dining_tables_id_tenant_branch"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_dining_tables_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id", "tenant_id"],
            ["branches.id", "branches.tenant_id"],
            name="fk_dining_tables_branch_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["floor_id", "tenant_id", "branch_id"],
            ["floors.id", "floors.tenant_id", "floors.branch_id"],
            name="fk_dining_tables_floor_tenant_branch",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["section_id", "tenant_id", "branch_id"],
            ["dining_sections.id", "dining_sections.tenant_id", "dining_sections.branch_id"],
            name="fk_dining_tables_section_tenant_branch",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["operational_status_updated_by_user_id"],
            ["users.id"],
            name="fk_dining_tables_operational_status_updated_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.CheckConstraint(
            "capacity >= 1 AND capacity <= 50", name="ck_dining_tables_capacity_range"
        ),
        sa.CheckConstraint("width >= 20 AND width <= 1000", name="ck_dining_tables_width_range"),
        sa.CheckConstraint("height >= 20 AND height <= 1000", name="ck_dining_tables_height_range"),
        sa.CheckConstraint(
            "rotation >= -360 AND rotation <= 360", name="ck_dining_tables_rotation_range"
        ),
    )
    op.create_index("ix_dining_tables_tenant_id", "dining_tables", ["tenant_id"])
    op.create_index("ix_dining_tables_branch_id", "dining_tables", ["branch_id"])
    op.create_index("ix_dining_tables_floor_id", "dining_tables", ["floor_id"])
    op.create_index("ix_dining_tables_section_id", "dining_tables", ["section_id"])
    op.create_index(
        "ix_dining_tables_tenant_branch_floor",
        "dining_tables",
        ["tenant_id", "branch_id", "floor_id"],
    )
    op.create_index(
        "uq_dining_tables_branch_number_active",
        "dining_tables",
        ["tenant_id", "branch_id", sa.text("lower(table_number)")],
        unique=True,
        postgresql_where=sa.text("archived_at IS NULL"),
    )

    # Floor Plan Versions
    op.create_table(
        "floor_plan_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            floor_plan_version_status_enum,
            server_default="draft",
            nullable=False,
        ),
        sa.Column("is_active_published", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("edit_revision", sa.Integer(), server_default="1", nullable=False),
        sa.Column("title", sa.String(length=160), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "layout_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("restored_from_version_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("published_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name="pk_floor_plan_versions"),
        sa.UniqueConstraint(
            "tenant_id", "branch_id", "version_number", name="uq_floor_plan_versions_branch_num"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_floor_plan_versions_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id", "tenant_id"],
            ["branches.id", "branches.tenant_id"],
            name="fk_floor_plan_versions_branch_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["restored_from_version_id"],
            ["floor_plan_versions.id"],
            name="fk_floor_plan_versions_restored_from_version_id_versions",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name="fk_floor_plan_versions_created_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["published_by_user_id"],
            ["users.id"],
            name="fk_floor_plan_versions_published_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.CheckConstraint("version_number >= 1", name="ck_floor_plan_versions_num_positive"),
        sa.CheckConstraint("edit_revision >= 1", name="ck_floor_plan_versions_revision_positive"),
    )
    op.create_index("ix_floor_plan_versions_tenant_id", "floor_plan_versions", ["tenant_id"])
    op.create_index("ix_floor_plan_versions_branch_id", "floor_plan_versions", ["branch_id"])
    op.create_index(
        "ix_floor_plan_versions_tenant_branch_status",
        "floor_plan_versions",
        ["tenant_id", "branch_id", "status"],
    )
    op.create_index(
        "uq_floor_plan_versions_one_active",
        "floor_plan_versions",
        ["tenant_id", "branch_id"],
        unique=True,
        postgresql_where=sa.text("is_active_published IS TRUE"),
    )

    # Link existing orders.table_id column to dining_tables with ON DELETE RESTRICT
    op.create_foreign_key(
        "fk_orders_table_id_dining_tables",
        "orders",
        "dining_tables",
        ["table_id"],
        ["id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint("fk_orders_table_id_dining_tables", "orders", type_="foreignkey")
    op.drop_table("floor_plan_versions")
    op.drop_table("dining_tables")
    op.drop_table("dining_sections")
    op.drop_table("floors")

    bind = op.get_bind()
    table_operational_override_enum.drop(bind, checkfirst=True)
    floor_plan_version_status_enum.drop(bind, checkfirst=True)
    table_shape_enum.drop(bind, checkfirst=True)
    dining_section_type_enum.drop(bind, checkfirst=True)
