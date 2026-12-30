"""Phase 2: refresh tokens, restaurant applications, and staff invitations.

Revision ID: 20261229_0002
Revises: 20261229_0001
Create Date: 2026-12-29 12:15:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261229_0002"
down_revision: str | None = "20261229_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

restaurant_application_status_enum = postgresql.ENUM(
    "pending",
    "approved",
    "rejected",
    "suspended",
    name="restaurant_application_status",
    create_type=False,
)

invitation_status_enum = postgresql.ENUM(
    "pending",
    "accepted",
    "revoked",
    "expired",
    name="invitation_status",
    create_type=False,
)

restaurant_role_enum = postgresql.ENUM(
    "owner",
    "manager",
    "kitchen_staff",
    "waiter",
    "cashier",
    name="restaurant_role",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    restaurant_application_status_enum.create(bind, checkfirst=True)
    invitation_status_enum.create(bind, checkfirst=True)

    op.create_table(
        "refresh_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("jti", sa.String(length=64), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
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
            ["user_id"],
            ["users.id"],
            name="fk_refresh_tokens_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_refresh_tokens"),
        sa.UniqueConstraint("jti", name="uq_refresh_tokens_jti"),
        sa.UniqueConstraint("token_hash", name="uq_refresh_tokens_token_hash"),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"], unique=False)
    op.create_index("ix_refresh_tokens_jti", "refresh_tokens", ["jti"], unique=True)
    op.create_index("ix_refresh_tokens_token_hash", "refresh_tokens", ["token_hash"], unique=True)
    op.create_index("ix_refresh_tokens_expires_at", "refresh_tokens", ["expires_at"], unique=False)

    op.create_table(
        "restaurant_applications",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("applicant_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("business_name", sa.String(length=200), nullable=False),
        sa.Column("business_slug", sa.String(length=100), nullable=False),
        sa.Column("brand_name", sa.String(length=200), nullable=False),
        sa.Column("branch_name", sa.String(length=200), nullable=False),
        sa.Column("branch_code", sa.String(length=64), nullable=False),
        sa.Column("timezone", sa.String(length=64), server_default="UTC", nullable=False),
        sa.Column("address_line", sa.String(length=300), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("country_code", sa.String(length=2), nullable=True),
        sa.Column("contact_phone", sa.String(length=32), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "status",
            restaurant_application_status_enum,
            server_default="pending",
            nullable=False,
        ),
        sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=True),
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
            ["applicant_user_id"],
            ["users.id"],
            name="fk_restaurant_applications_applicant_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
            name="fk_restaurant_applications_reviewed_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_restaurant_applications_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_restaurant_applications"),
        sa.UniqueConstraint("tenant_id", name="uq_restaurant_applications_tenant_id"),
    )
    op.create_index(
        "ix_restaurant_applications_applicant_user_id",
        "restaurant_applications",
        ["applicant_user_id"],
        unique=False,
    )
    op.create_index(
        "ix_restaurant_applications_business_slug",
        "restaurant_applications",
        ["business_slug"],
        unique=False,
    )
    op.create_index(
        "ix_restaurant_applications_status",
        "restaurant_applications",
        ["status"],
        unique=False,
    )
    op.create_index(
        "ix_restaurant_applications_tenant_id",
        "restaurant_applications",
        ["tenant_id"],
        unique=True,
    )
    op.create_index(
        "uq_restaurant_applications_active_slug",
        "restaurant_applications",
        ["business_slug"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'approved', 'suspended')"),
    )

    op.create_table(
        "staff_invitations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("role", restaurant_role_enum, nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "status",
            invitation_status_enum,
            server_default="pending",
            nullable=False,
        ),
        sa.Column("invited_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("accepted_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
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
            name="fk_staff_invitations_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id", "tenant_id"],
            ["branches.id", "branches.tenant_id"],
            name="fk_staff_invitations_branch_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["invited_by_user_id"],
            ["users.id"],
            name="fk_staff_invitations_invited_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["accepted_by_user_id"],
            ["users.id"],
            name="fk_staff_invitations_accepted_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_staff_invitations"),
        sa.UniqueConstraint("token_hash", name="uq_staff_invitations_token_hash"),
    )
    op.create_index("ix_staff_invitations_tenant_id", "staff_invitations", ["tenant_id"])
    op.create_index("ix_staff_invitations_branch_id", "staff_invitations", ["branch_id"])
    op.create_index("ix_staff_invitations_email", "staff_invitations", ["email"])
    op.create_index(
        "ix_staff_invitations_token_hash",
        "staff_invitations",
        ["token_hash"],
        unique=True,
    )
    op.create_index("ix_staff_invitations_status", "staff_invitations", ["status"])
    op.create_index("ix_staff_invitations_expires_at", "staff_invitations", ["expires_at"])
    op.create_index(
        "uq_staff_invitations_pending_global",
        "staff_invitations",
        ["tenant_id", "email"],
        unique=True,
        postgresql_where=sa.text("status = 'pending' AND branch_id IS NULL"),
    )
    op.create_index(
        "uq_staff_invitations_pending_branch",
        "staff_invitations",
        ["tenant_id", "email", "branch_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending' AND branch_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_staff_invitations_pending_branch", table_name="staff_invitations")
    op.drop_index("uq_staff_invitations_pending_global", table_name="staff_invitations")
    op.drop_index("ix_staff_invitations_expires_at", table_name="staff_invitations")
    op.drop_index("ix_staff_invitations_status", table_name="staff_invitations")
    op.drop_index("ix_staff_invitations_token_hash", table_name="staff_invitations")
    op.drop_index("ix_staff_invitations_email", table_name="staff_invitations")
    op.drop_index("ix_staff_invitations_branch_id", table_name="staff_invitations")
    op.drop_index("ix_staff_invitations_tenant_id", table_name="staff_invitations")
    op.drop_table("staff_invitations")

    op.drop_index("uq_restaurant_applications_active_slug", table_name="restaurant_applications")
    op.drop_index("ix_restaurant_applications_tenant_id", table_name="restaurant_applications")
    op.drop_index("ix_restaurant_applications_status", table_name="restaurant_applications")
    op.drop_index("ix_restaurant_applications_business_slug", table_name="restaurant_applications")
    op.drop_index(
        "ix_restaurant_applications_applicant_user_id",
        table_name="restaurant_applications",
    )
    op.drop_table("restaurant_applications")

    op.drop_index("ix_refresh_tokens_expires_at", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_token_hash", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_jti", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_user_id", table_name="refresh_tokens")
    op.drop_table("refresh_tokens")

    bind = op.get_bind()
    invitation_status_enum.drop(bind, checkfirst=True)
    restaurant_application_status_enum.drop(bind, checkfirst=True)
