"""Phase 7: restaurant reservations, multi-table assignments, QR codes, and table sessions.

Revision ID: 20261229_0007
Revises: 20261229_0006
Create Date: 2026-12-29 15:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261229_0007"
down_revision: str | None = "20261229_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

reservation_status_enum = postgresql.ENUM(
    "pending",
    "confirmed",
    "seated",
    "completed",
    "cancelled",
    "no_show",
    name="reservation_status",
    create_type=False,
)

reservation_source_enum = postgresql.ENUM(
    "customer",
    "staff",
    "walk_in",
    name="reservation_source",
    create_type=False,
)

table_session_status_enum = postgresql.ENUM(
    "open",
    "closed",
    name="table_session_status",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    reservation_status_enum.create(bind, checkfirst=True)
    reservation_source_enum.create(bind, checkfirst=True)
    table_session_status_enum.create(bind, checkfirst=True)

    # Reservations
    op.create_table(
        "reservations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("brand_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reference_code", sa.String(length=32), nullable=False),
        sa.Column(
            "source",
            reservation_source_enum,
            server_default="customer",
            nullable=False,
        ),
        sa.Column(
            "status",
            reservation_status_enum,
            server_default="pending",
            nullable=False,
        ),
        sa.Column("reservation_date", sa.Date(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("party_size", sa.Integer(), nullable=False),
        sa.Column("customer_name", sa.String(length=200), nullable=False),
        sa.Column("customer_email", sa.String(length=320), nullable=True),
        sa.Column("customer_phone", sa.String(length=32), nullable=False),
        sa.Column("special_requests", sa.Text(), nullable=True),
        sa.Column("staff_notes", sa.Text(), nullable=True),
        sa.Column("brand_name_snapshot", sa.String(length=200), nullable=False),
        sa.Column("branch_name_snapshot", sa.String(length=200), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("seated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("no_show_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancellation_reason", sa.Text(), nullable=True),
        sa.Column("last_modified_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("last_modified_by_name_snapshot", sa.String(length=200), nullable=True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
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
        sa.PrimaryKeyConstraint("id", name="pk_reservations"),
        sa.UniqueConstraint("reference_code", name="uq_reservations_reference_code"),
        sa.UniqueConstraint(
            "id", "tenant_id", "branch_id", name="uq_reservations_id_tenant_branch"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_reservations_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["brand_id", "tenant_id"],
            ["brands.id", "brands.tenant_id"],
            name="fk_reservations_brand_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id", "tenant_id", "brand_id"],
            ["branches.id", "branches.tenant_id", "branches.brand_id"],
            name="fk_reservations_branch_tenant_brand",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["customer_user_id"],
            ["users.id"],
            name="fk_reservations_customer_user_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["last_modified_by_user_id"],
            ["users.id"],
            name="fk_reservations_last_modified_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.CheckConstraint(
            "party_size >= 1 AND party_size <= 100", name="ck_reservations_party_size"
        ),
        sa.CheckConstraint("ends_at > starts_at", name="ck_reservations_ends_after_starts"),
        sa.CheckConstraint("end_time > start_time", name="ck_reservations_end_time_after_start"),
    )
    op.create_index("ix_reservations_tenant_id", "reservations", ["tenant_id"])
    op.create_index("ix_reservations_brand_id", "reservations", ["brand_id"])
    op.create_index("ix_reservations_branch_id", "reservations", ["branch_id"])
    op.create_index("ix_reservations_customer_user_id", "reservations", ["customer_user_id"])
    op.create_index(
        "ix_reservations_reference_code", "reservations", ["reference_code"], unique=True
    )
    op.create_index("ix_reservations_status", "reservations", ["status"])
    op.create_index("ix_reservations_reservation_date", "reservations", ["reservation_date"])
    op.create_index("ix_reservations_starts_at", "reservations", ["starts_at"])
    op.create_index("ix_reservations_ends_at", "reservations", ["ends_at"])
    op.create_index(
        "ix_reservations_tenant_branch_date",
        "reservations",
        ["tenant_id", "branch_id", "reservation_date"],
    )
    op.create_index(
        "ix_reservations_tenant_branch_status",
        "reservations",
        ["tenant_id", "branch_id", "status"],
    )
    op.create_index(
        "ix_reservations_tenant_branch_window",
        "reservations",
        ["tenant_id", "branch_id", "starts_at", "ends_at"],
    )

    # Reservation Tables (many-to-many with historical snapshots)
    op.create_table(
        "reservation_tables",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reservation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("table_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("table_number_snapshot", sa.String(length=64), nullable=False),
        sa.Column("table_capacity_snapshot", sa.Integer(), nullable=False),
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
        sa.PrimaryKeyConstraint("id", name="pk_reservation_tables"),
        sa.UniqueConstraint("reservation_id", "table_id", name="uq_reservation_tables_res_table"),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_reservation_tables_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reservation_id", "tenant_id", "branch_id"],
            ["reservations.id", "reservations.tenant_id", "reservations.branch_id"],
            name="fk_reservation_tables_reservation_tenant_branch",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["table_id", "tenant_id", "branch_id"],
            ["dining_tables.id", "dining_tables.tenant_id", "dining_tables.branch_id"],
            name="fk_reservation_tables_table_tenant_branch",
            ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_reservation_tables_tenant_id", "reservation_tables", ["tenant_id"])
    op.create_index("ix_reservation_tables_branch_id", "reservation_tables", ["branch_id"])
    op.create_index(
        "ix_reservation_tables_reservation_id", "reservation_tables", ["reservation_id"]
    )
    op.create_index("ix_reservation_tables_table_id", "reservation_tables", ["table_id"])
    op.create_index(
        "ix_reservation_tables_tenant_branch_table",
        "reservation_tables",
        ["tenant_id", "branch_id", "table_id"],
    )

    # Table QR Codes
    op.create_table(
        "table_qr_codes",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("table_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token", sa.String(length=128), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("last_scanned_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name="pk_table_qr_codes"),
        sa.UniqueConstraint("token_hash", name="uq_table_qr_codes_token_hash"),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_table_qr_codes_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id", "tenant_id"],
            ["branches.id", "branches.tenant_id"],
            name="fk_table_qr_codes_branch_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["table_id", "tenant_id", "branch_id"],
            ["dining_tables.id", "dining_tables.tenant_id", "dining_tables.branch_id"],
            name="fk_table_qr_codes_table_tenant_branch",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name="fk_table_qr_codes_created_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["revoked_by_user_id"],
            ["users.id"],
            name="fk_table_qr_codes_revoked_by_user_id_users",
            ondelete="SET NULL",
        ),
    )
    op.create_index("ix_table_qr_codes_tenant_id", "table_qr_codes", ["tenant_id"])
    op.create_index("ix_table_qr_codes_branch_id", "table_qr_codes", ["branch_id"])
    op.create_index("ix_table_qr_codes_table_id", "table_qr_codes", ["table_id"])
    op.create_index("ix_table_qr_codes_token_hash", "table_qr_codes", ["token_hash"], unique=True)
    op.create_index(
        "ix_table_qr_codes_tenant_branch_table",
        "table_qr_codes",
        ["tenant_id", "branch_id", "table_id"],
    )
    op.create_index(
        "uq_table_qr_codes_one_active",
        "table_qr_codes",
        ["tenant_id", "branch_id", "table_id"],
        unique=True,
        postgresql_where=sa.text("is_active IS TRUE AND revoked_at IS NULL"),
    )

    # Table Sessions
    op.create_table(
        "table_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("table_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("table_number_snapshot", sa.String(length=64), nullable=False),
        sa.Column("qr_code_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reservation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("session_token", sa.String(length=128), nullable=False),
        sa.Column("session_token_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "status",
            table_session_status_enum,
            server_default="open",
            nullable=False,
        ),
        sa.Column("guest_count", sa.Integer(), nullable=True),
        sa.Column("opened_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "opened_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name="pk_table_sessions"),
        sa.UniqueConstraint("session_token_hash", name="uq_table_sessions_token_hash"),
        sa.UniqueConstraint(
            "id", "tenant_id", "branch_id", name="uq_table_sessions_id_tenant_branch"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_table_sessions_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id", "tenant_id"],
            ["branches.id", "branches.tenant_id"],
            name="fk_table_sessions_branch_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["table_id", "tenant_id", "branch_id"],
            ["dining_tables.id", "dining_tables.tenant_id", "dining_tables.branch_id"],
            name="fk_table_sessions_table_tenant_branch",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["qr_code_id"],
            ["table_qr_codes.id"],
            name="fk_table_sessions_qr_code_id_table_qr_codes",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["reservation_id", "tenant_id", "branch_id"],
            ["reservations.id", "reservations.tenant_id", "reservations.branch_id"],
            name="fk_table_sessions_reservation_tenant_branch",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["opened_by_user_id"],
            ["users.id"],
            name="fk_table_sessions_opened_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["closed_by_user_id"],
            ["users.id"],
            name="fk_table_sessions_closed_by_user_id_users",
            ondelete="SET NULL",
        ),
    )
    op.create_index("ix_table_sessions_tenant_id", "table_sessions", ["tenant_id"])
    op.create_index("ix_table_sessions_branch_id", "table_sessions", ["branch_id"])
    op.create_index("ix_table_sessions_table_id", "table_sessions", ["table_id"])
    op.create_index("ix_table_sessions_qr_code_id", "table_sessions", ["qr_code_id"])
    op.create_index("ix_table_sessions_reservation_id", "table_sessions", ["reservation_id"])
    op.create_index(
        "ix_table_sessions_session_token_hash",
        "table_sessions",
        ["session_token_hash"],
        unique=True,
    )
    op.create_index("ix_table_sessions_status", "table_sessions", ["status"])
    op.create_index(
        "ix_table_sessions_tenant_branch_status",
        "table_sessions",
        ["tenant_id", "branch_id", "status"],
    )
    op.create_index(
        "uq_table_sessions_one_open_per_table",
        "table_sessions",
        ["tenant_id", "branch_id", "table_id"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
    )

    # Link orders.table_session_id -> table_sessions with composite FK
    op.add_column(
        "orders",
        sa.Column("table_session_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_index("ix_orders_table_session_id", "orders", ["table_session_id"])
    op.create_foreign_key(
        "fk_orders_table_session_id_table_sessions",
        "orders",
        "table_sessions",
        ["table_session_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_orders_table_session_tenant_branch",
        "orders",
        "table_sessions",
        ["table_session_id", "tenant_id", "branch_id"],
        ["id", "tenant_id", "branch_id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint("fk_orders_table_session_tenant_branch", "orders", type_="foreignkey")
    op.drop_constraint("fk_orders_table_session_id_table_sessions", "orders", type_="foreignkey")
    op.drop_index("ix_orders_table_session_id", table_name="orders")
    op.drop_column("orders", "table_session_id")

    op.drop_table("table_sessions")
    op.drop_table("table_qr_codes")
    op.drop_table("reservation_tables")
    op.drop_table("reservations")

    bind = op.get_bind()
    table_session_status_enum.drop(bind, checkfirst=True)
    reservation_source_enum.drop(bind, checkfirst=True)
    reservation_status_enum.drop(bind, checkfirst=True)
