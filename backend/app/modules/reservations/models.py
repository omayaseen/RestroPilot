from datetime import date, datetime, time
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TenantScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin


class ReservationStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    SEATED = "seated"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"


class ReservationSource(StrEnum):
    CUSTOMER = "customer"
    STAFF = "staff"
    WALK_IN = "walk_in"


class Reservation(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """Tenant/branch-scoped table reservation preserving historical snapshots."""

    __tablename__ = "reservations"
    __table_args__ = (
        UniqueConstraint("id", "tenant_id", "branch_id", name="uq_reservations_id_tenant_branch"),
        ForeignKeyConstraint(
            ["brand_id", "tenant_id"],
            ["brands.id", "brands.tenant_id"],
            name="fk_reservations_brand_tenant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["branch_id", "tenant_id", "brand_id"],
            ["branches.id", "branches.tenant_id", "branches.brand_id"],
            name="fk_reservations_branch_tenant_brand",
            ondelete="RESTRICT",
        ),
        CheckConstraint("party_size >= 1 AND party_size <= 100", name="ck_reservations_party_size"),
        CheckConstraint("ends_at > starts_at", name="ck_reservations_ends_after_starts"),
        CheckConstraint("end_time > start_time", name="ck_reservations_end_time_after_start"),
        Index(
            "ix_reservations_tenant_branch_date",
            "tenant_id",
            "branch_id",
            "reservation_date",
        ),
        Index(
            "ix_reservations_tenant_branch_status",
            "tenant_id",
            "branch_id",
            "status",
        ),
        Index(
            "ix_reservations_tenant_branch_window",
            "tenant_id",
            "branch_id",
            "starts_at",
            "ends_at",
        ),
    )

    brand_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    branch_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    customer_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    reference_code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    source: Mapped[ReservationSource] = mapped_column(
        SAEnum(
            ReservationSource,
            name="reservation_source",
            values_callable=lambda enum_cls: [m.value for m in enum_cls],
        ),
        nullable=False,
        default=ReservationSource.CUSTOMER,
        server_default=ReservationSource.CUSTOMER.value,
    )
    status: Mapped[ReservationStatus] = mapped_column(
        SAEnum(
            ReservationStatus,
            name="reservation_status",
            values_callable=lambda enum_cls: [m.value for m in enum_cls],
        ),
        nullable=False,
        default=ReservationStatus.PENDING,
        server_default=ReservationStatus.PENDING.value,
        index=True,
    )

    reservation_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    party_size: Mapped[int] = mapped_column(Integer, nullable=False)

    customer_name: Mapped[str] = mapped_column(String(200), nullable=False)
    customer_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    customer_phone: Mapped[str] = mapped_column(String(32), nullable=False)
    special_requests: Mapped[str | None] = mapped_column(Text, nullable=True)
    staff_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    brand_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    branch_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)

    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    seated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    no_show_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    last_modified_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    last_modified_by_name_snapshot: Mapped[str | None] = mapped_column(String(200), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")


class ReservationTable(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """Join table assigning one or more dining tables to a reservation with snapshots."""

    __tablename__ = "reservation_tables"
    __table_args__ = (
        UniqueConstraint("reservation_id", "table_id", name="uq_reservation_tables_res_table"),
        ForeignKeyConstraint(
            ["reservation_id", "tenant_id", "branch_id"],
            ["reservations.id", "reservations.tenant_id", "reservations.branch_id"],
            name="fk_reservation_tables_reservation_tenant_branch",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["table_id", "tenant_id", "branch_id"],
            ["dining_tables.id", "dining_tables.tenant_id", "dining_tables.branch_id"],
            name="fk_reservation_tables_table_tenant_branch",
            ondelete="RESTRICT",
        ),
        Index("ix_reservation_tables_tenant_branch_table", "tenant_id", "branch_id", "table_id"),
    )

    branch_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    reservation_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    table_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    table_number_snapshot: Mapped[str] = mapped_column(String(64), nullable=False)
    table_capacity_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)
