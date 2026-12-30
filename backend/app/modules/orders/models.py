from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TenantScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.modules.menus.models import OptionGroupType


class OrderType(StrEnum):
    DINE_IN = "dine_in"
    TAKEAWAY = "takeaway"
    DELIVERY = "delivery"


class OrderStatus(StrEnum):
    PLACED = "placed"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    PREPARING = "preparing"
    READY = "ready"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class PaymentMethod(StrEnum):
    PAY_AT_COUNTER = "pay_at_counter"
    CASH_ON_DELIVERY = "cash_on_delivery"
    PENDING_ONLINE = "pending_online"


class PaymentStatus(StrEnum):
    PENDING_PAYMENT = "pending_payment"
    PAY_AT_COUNTER = "pay_at_counter"
    PAY_ON_DELIVERY = "pay_on_delivery"
    PAID = "paid"
    FAILED = "failed"
    REFUNDED = "refunded"
    PARTIALLY_REFUNDED = "partially_refunded"


class Order(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """Customer order with tenant/brand/branch isolation and immutable pricing snapshots."""

    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("id", "tenant_id", name="uq_orders_id_tenant"),
        ForeignKeyConstraint(
            ["brand_id", "tenant_id"],
            ["brands.id", "brands.tenant_id"],
            name="fk_orders_brand_tenant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["branch_id", "tenant_id", "brand_id"],
            ["branches.id", "branches.tenant_id", "branches.brand_id"],
            name="fk_orders_branch_tenant_brand",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["table_session_id", "tenant_id", "branch_id"],
            ["table_sessions.id", "table_sessions.tenant_id", "table_sessions.branch_id"],
            name="fk_orders_table_session_tenant_branch",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_orders_customer_idempotency",
            "customer_user_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL AND customer_user_id IS NOT NULL"),
        ),
        Index(
            "uq_orders_session_idempotency",
            "table_session_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text(
                "idempotency_key IS NOT NULL AND customer_user_id IS NULL "
                "AND table_session_id IS NOT NULL"
            ),
        ),
        Index("ix_orders_tenant_branch_created", "tenant_id", "branch_id", "created_at"),
        Index("ix_orders_tenant_branch_status", "tenant_id", "branch_id", "status"),
        CheckConstraint(
            "customer_user_id IS NOT NULL OR "
            "(is_guest_order IS TRUE AND table_session_id IS NOT NULL AND order_type = 'dine_in')",
            name="ck_orders_customer_or_guest_qr",
        ),
        CheckConstraint("subtotal >= 0", name="ck_orders_subtotal_non_negative"),
        CheckConstraint(
            "tax_rate_percent >= 0 AND tax_rate_percent <= 100",
            name="ck_orders_tax_rate_range",
        ),
        CheckConstraint("tax_amount >= 0", name="ck_orders_tax_non_negative"),
        CheckConstraint("delivery_fee >= 0", name="ck_orders_delivery_fee_non_negative"),
        CheckConstraint("discount_amount >= 0", name="ck_orders_discount_non_negative"),
        CheckConstraint("total_amount >= 0", name="ck_orders_total_non_negative"),
    )

    brand_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    branch_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    customer_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    is_guest_order: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    guest_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    order_number: Mapped[str] = mapped_column(String(40), nullable=False, unique=True, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    request_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)

    order_type: Mapped[OrderType] = mapped_column(
        SAEnum(
            OrderType,
            name="order_type",
            values_callable=lambda enum_cls: [m.value for m in enum_cls],
        ),
        nullable=False,
        index=True,
    )
    status: Mapped[OrderStatus] = mapped_column(
        SAEnum(
            OrderStatus,
            name="order_status",
            values_callable=lambda enum_cls: [m.value for m in enum_cls],
        ),
        nullable=False,
        default=OrderStatus.PLACED,
        server_default=OrderStatus.PLACED.value,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    status_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    payment_method: Mapped[PaymentMethod] = mapped_column(
        SAEnum(
            PaymentMethod,
            name="payment_method",
            values_callable=lambda enum_cls: [m.value for m in enum_cls],
        ),
        nullable=False,
        default=PaymentMethod.PAY_AT_COUNTER,
        server_default=PaymentMethod.PAY_AT_COUNTER.value,
    )
    payment_status: Mapped[PaymentStatus] = mapped_column(
        SAEnum(
            PaymentStatus,
            name="payment_status",
            values_callable=lambda enum_cls: [m.value for m in enum_cls],
        ),
        nullable=False,
        default=PaymentStatus.PENDING_PAYMENT,
        server_default=PaymentStatus.PENDING_PAYMENT.value,
    )
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paid_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    served_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    served_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    currency_code: Mapped[str] = mapped_column(
        String(3), nullable=False, default="USD", server_default="USD"
    )
    subtotal: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    tax_rate_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    delivery_fee: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)

    # Venue snapshots
    brand_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    branch_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    branch_code_snapshot: Mapped[str] = mapped_column(String(64), nullable=False)

    # Order-type metadata linked to dining_tables when placed against a floor-plan table
    table_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("dining_tables.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    table_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    table_session_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("table_sessions.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    dine_in_info: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    delivery_address: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    pickup_info: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    customer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class OrderItem(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """Immutable snapshot of a menu item ordered by a customer."""

    __tablename__ = "order_items"
    __table_args__ = (
        UniqueConstraint("id", "tenant_id", name="uq_order_items_id_tenant"),
        ForeignKeyConstraint(
            ["order_id", "tenant_id"],
            ["orders.id", "orders.tenant_id"],
            name="fk_order_items_order_tenant",
            ondelete="CASCADE",
        ),
        CheckConstraint("quantity >= 1", name="ck_order_items_quantity_positive"),
        CheckConstraint("base_unit_price_snapshot >= 0", name="ck_order_items_base_non_negative"),
        CheckConstraint("unit_price_snapshot >= 0", name="ck_order_items_unit_non_negative"),
        CheckConstraint("line_total >= 0", name="ck_order_items_line_total_non_negative"),
    )

    order_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    menu_item_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("menu_items.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    item_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    item_description_snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)
    item_version_snapshot: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    base_unit_price_snapshot: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    options_total_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    unit_price_snapshot: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    item_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class OrderItemOption(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """Immutable snapshot of a selected variant or add-on option for an order line."""

    __tablename__ = "order_item_options"
    __table_args__ = (
        ForeignKeyConstraint(
            ["order_item_id", "tenant_id"],
            ["order_items.id", "order_items.tenant_id"],
            name="fk_order_item_options_item_tenant",
            ondelete="CASCADE",
        ),
    )

    order_item_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    menu_option_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("menu_options.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    group_name_snapshot: Mapped[str] = mapped_column(String(160), nullable=False)
    group_type_snapshot: Mapped[OptionGroupType] = mapped_column(
        SAEnum(
            OptionGroupType,
            name="option_group_type",
            create_type=False,
            values_callable=lambda enum_cls: [m.value for m in enum_cls],
        ),
        nullable=False,
    )
    option_name_snapshot: Mapped[str] = mapped_column(String(160), nullable=False)
    price_adjustment_snapshot: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)


class OrderStatusHistory(UUIDPrimaryKeyMixin, TenantScopedMixin, Base):
    """Immutable audit log of every order lifecycle state transition."""

    __tablename__ = "order_status_history"
    __table_args__ = (
        ForeignKeyConstraint(
            ["order_id", "tenant_id"],
            ["orders.id", "orders.tenant_id"],
            name="fk_order_status_history_order_tenant",
            ondelete="CASCADE",
        ),
    )

    order_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    from_status: Mapped[OrderStatus | None] = mapped_column(
        SAEnum(
            OrderStatus,
            name="order_status",
            create_type=False,
            values_callable=lambda enum_cls: [m.value for m in enum_cls],
        ),
        nullable=True,
    )
    to_status: Mapped[OrderStatus] = mapped_column(
        SAEnum(
            OrderStatus,
            name="order_status",
            create_type=False,
            values_callable=lambda enum_cls: [m.value for m in enum_cls],
        ),
        nullable=False,
    )
    changed_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    changed_by_name_snapshot: Mapped[str | None] = mapped_column(String(200), nullable=True)
    changed_by_role: Mapped[str | None] = mapped_column(String(32), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        index=True,
    )
