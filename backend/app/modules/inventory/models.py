from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TenantScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin


class InventoryAdjustmentReason(StrEnum):
    INITIAL_SETUP = "initial_setup"
    MANUAL_RESTOCK = "manual_restock"
    MANUAL_DEDUCTION = "manual_deduction"
    MANUAL_SET = "manual_set"
    ORDER_DEDUCTION = "order_deduction"
    ORDER_RESTORE = "order_restore"
    SPOILAGE = "spoilage"


class BranchMenuItemInventory(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """Branch-level food-item stock tracking integrated with order placement/cancellation."""

    __tablename__ = "branch_menu_item_inventory"
    __table_args__ = (
        UniqueConstraint(
            "branch_id",
            "menu_item_id",
            name="uq_branch_item_inventory_branch_item",
        ),
        UniqueConstraint(
            "id",
            "tenant_id",
            "branch_id",
            name="uq_branch_item_inventory_id_tenant_branch",
        ),
        ForeignKeyConstraint(
            ["branch_id", "tenant_id", "brand_id"],
            ["branches.id", "branches.tenant_id", "branches.brand_id"],
            name="fk_branch_item_inv_branch_tenant_brand",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["menu_item_id", "tenant_id", "brand_id"],
            ["menu_items.id", "menu_items.tenant_id", "menu_items.brand_id"],
            name="fk_branch_item_inv_item_tenant_brand",
            ondelete="RESTRICT",
        ),
        CheckConstraint("quantity_on_hand >= 0", name="ck_branch_item_inv_qty_non_negative"),
        CheckConstraint("low_stock_threshold >= 0", name="ck_branch_item_inv_threshold_non_neg"),
        Index("ix_branch_item_inv_tenant_branch", "tenant_id", "branch_id"),
    )

    brand_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    branch_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    menu_item_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)

    is_tracked: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    quantity_on_hand: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    low_stock_threshold: Mapped[int] = mapped_column(
        Integer, nullable=False, default=5, server_default="5"
    )
    unit: Mapped[str] = mapped_column(
        String(32), nullable=False, default="portions", server_default="portions"
    )
    auto_disable_on_zero: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    auto_disabled_by_stock: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    updated_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class InventoryAdjustment(UUIDPrimaryKeyMixin, TenantScopedMixin, Base):
    """Immutable audit ledger of every branch stock change."""

    __tablename__ = "inventory_adjustments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["inventory_id", "tenant_id", "branch_id"],
            [
                "branch_menu_item_inventory.id",
                "branch_menu_item_inventory.tenant_id",
                "branch_menu_item_inventory.branch_id",
            ],
            name="fk_inv_adj_inventory_tenant_branch",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_inv_adj_tenant_branch_created",
            "tenant_id",
            "branch_id",
            "created_at",
        ),
        Index("ix_inv_adj_order_reason", "order_id", "reason"),
    )

    branch_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    inventory_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    menu_item_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("menu_items.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    order_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    reason: Mapped[InventoryAdjustmentReason] = mapped_column(
        SAEnum(
            InventoryAdjustmentReason,
            name="inventory_adjustment_reason",
            values_callable=lambda enum_cls: [m.value for m in enum_cls],
        ),
        nullable=False,
        index=True,
    )
    quantity_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_before: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_after: Mapped[int] = mapped_column(Integer, nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    performed_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    performed_by_name_snapshot: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        index=True,
    )
