from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TenantScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin


class TableSessionStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


class TableQrCode(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """Revocable QR code token securely identifying a restaurant branch dining table."""

    __tablename__ = "table_qr_codes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["branch_id", "tenant_id"],
            ["branches.id", "branches.tenant_id"],
            name="fk_table_qr_codes_branch_tenant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["table_id", "tenant_id", "branch_id"],
            ["dining_tables.id", "dining_tables.tenant_id", "dining_tables.branch_id"],
            name="fk_table_qr_codes_table_tenant_branch",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_table_qr_codes_one_active",
            "tenant_id",
            "branch_id",
            "table_id",
            unique=True,
            postgresql_where=text("is_active IS TRUE AND revoked_at IS NULL"),
        ),
        Index("ix_table_qr_codes_tenant_branch_table", "tenant_id", "branch_id", "table_id"),
    )

    branch_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    table_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    token: Mapped[str] = mapped_column(String(128), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    last_scanned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TableSession(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """Active dine-in table sitting linking multiple QR orders to one verified table session."""

    __tablename__ = "table_sessions"
    __table_args__ = (
        UniqueConstraint("id", "tenant_id", "branch_id", name="uq_table_sessions_id_tenant_branch"),
        ForeignKeyConstraint(
            ["branch_id", "tenant_id"],
            ["branches.id", "branches.tenant_id"],
            name="fk_table_sessions_branch_tenant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["table_id", "tenant_id", "branch_id"],
            ["dining_tables.id", "dining_tables.tenant_id", "dining_tables.branch_id"],
            name="fk_table_sessions_table_tenant_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["reservation_id", "tenant_id", "branch_id"],
            ["reservations.id", "reservations.tenant_id", "reservations.branch_id"],
            name="fk_table_sessions_reservation_tenant_branch",
            ondelete="SET NULL",
        ),
        Index(
            "uq_table_sessions_one_open_per_table",
            "tenant_id",
            "branch_id",
            "table_id",
            unique=True,
            postgresql_where=text("status = 'open'"),
        ),
        Index("ix_table_sessions_tenant_branch_status", "tenant_id", "branch_id", "status"),
    )

    branch_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    table_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    table_number_snapshot: Mapped[str] = mapped_column(String(64), nullable=False)
    qr_code_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("table_qr_codes.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    reservation_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        index=True,
    )
    session_token: Mapped[str] = mapped_column(String(128), nullable=False)
    session_token_hash: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, index=True
    )
    status: Mapped[TableSessionStatus] = mapped_column(
        SAEnum(
            TableSessionStatus,
            name="table_session_status",
            values_callable=lambda enum_cls: [m.value for m in enum_cls],
        ),
        nullable=False,
        default=TableSessionStatus.OPEN,
        server_default=TableSessionStatus.OPEN.value,
        index=True,
    )
    guest_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    opened_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
