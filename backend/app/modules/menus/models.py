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
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TenantScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin


class OptionGroupType(StrEnum):
    """Distinguishes item variants (e.g. size) from add-ons (e.g. toppings)."""

    VARIANT = "variant"
    ADDON = "addon"


class DietaryLabel(StrEnum):
    """Standard dietary and allergen tags for menu items."""

    VEGETARIAN = "vegetarian"
    VEGAN = "vegan"
    GLUTEN_FREE = "gluten_free"
    HALAL = "halal"
    KOSHER = "kosher"
    DAIRY_FREE = "dairy_free"
    NUT_FREE = "nut_free"
    SPICY = "spicy"
    CONTAINS_NUTS = "contains_nuts"


class MenuCategory(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """Brand-level menu category inherited by all branches of that brand."""

    __tablename__ = "menu_categories"
    __table_args__ = (
        UniqueConstraint("id", "tenant_id", "brand_id", name="uq_menu_categories_id_tenant_brand"),
        ForeignKeyConstraint(
            ["brand_id", "tenant_id"],
            ["brands.id", "brands.tenant_id"],
            name="fk_menu_categories_brand_tenant",
            ondelete="RESTRICT",
        ),
    )

    brand_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    is_visible: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )


class MenuItem(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """Brand-level food item template; soft-archived to preserve future order history."""

    __tablename__ = "menu_items"
    __table_args__ = (
        UniqueConstraint("id", "tenant_id", "brand_id", name="uq_menu_items_id_tenant_brand"),
        ForeignKeyConstraint(
            ["brand_id", "tenant_id"],
            ["brands.id", "brands.tenant_id"],
            name="fk_menu_items_brand_tenant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["category_id", "tenant_id", "brand_id"],
            ["menu_categories.id", "menu_categories.tenant_id", "menu_categories.brand_id"],
            name="fk_menu_items_category_tenant_brand",
            ondelete="RESTRICT",
        ),
        CheckConstraint("base_price >= 0", name="ck_menu_items_base_price_non_negative"),
        CheckConstraint(
            "prep_time_minutes >= 0 AND prep_time_minutes <= 480",
            name="ck_menu_items_prep_time_range",
        ),
    )

    brand_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    category_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_urls: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    base_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    prep_time_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False, default=15, server_default="15"
    )
    dietary_labels: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    is_available: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )


class MenuOptionGroup(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """Variant or add-on selection group attached to a brand menu item."""

    __tablename__ = "menu_option_groups"
    __table_args__ = (
        UniqueConstraint(
            "id", "tenant_id", "brand_id", name="uq_menu_option_groups_id_tenant_brand"
        ),
        ForeignKeyConstraint(
            ["menu_item_id", "tenant_id", "brand_id"],
            ["menu_items.id", "menu_items.tenant_id", "menu_items.brand_id"],
            name="fk_menu_option_groups_item_tenant_brand",
            ondelete="RESTRICT",
        ),
        CheckConstraint("min_selections >= 0", name="ck_menu_option_groups_min_non_negative"),
        CheckConstraint(
            "max_selections >= 1 AND max_selections >= min_selections",
            name="ck_menu_option_groups_max_ge_min",
        ),
        CheckConstraint(
            "NOT is_required OR min_selections >= 1",
            name="ck_menu_option_groups_required_min",
        ),
    )

    brand_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    menu_item_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    group_type: Mapped[OptionGroupType] = mapped_column(
        SAEnum(
            OptionGroupType,
            name="option_group_type",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
    )
    is_required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    min_selections: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    max_selections: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )


class MenuOption(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """Selectable option belonging to a variant or add-on group."""

    __tablename__ = "menu_options"
    __table_args__ = (
        UniqueConstraint("id", "tenant_id", "brand_id", name="uq_menu_options_id_tenant_brand"),
        ForeignKeyConstraint(
            ["option_group_id", "tenant_id", "brand_id"],
            [
                "menu_option_groups.id",
                "menu_option_groups.tenant_id",
                "menu_option_groups.brand_id",
            ],
            name="fk_menu_options_group_tenant_brand",
            ondelete="RESTRICT",
        ),
    )

    brand_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    option_group_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    price_adjustment: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    is_default: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    is_available: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )


class BranchMenuItemOverride(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """Per-branch overrides preserved across brand menu template updates."""

    __tablename__ = "branch_menu_item_overrides"
    __table_args__ = (
        UniqueConstraint(
            "branch_id",
            "menu_item_id",
            name="uq_branch_menu_item_overrides_branch_item",
        ),
        ForeignKeyConstraint(
            ["branch_id", "tenant_id", "brand_id"],
            ["branches.id", "branches.tenant_id", "branches.brand_id"],
            name="fk_branch_item_overrides_branch_tenant_brand",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["menu_item_id", "tenant_id", "brand_id"],
            ["menu_items.id", "menu_items.tenant_id", "menu_items.brand_id"],
            name="fk_branch_item_overrides_item_tenant_brand",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "price_override IS NULL OR price_override >= 0",
            name="ck_branch_item_overrides_price_non_negative",
        ),
        CheckConstraint(
            "prep_time_override_minutes IS NULL OR "
            "(prep_time_override_minutes >= 0 AND prep_time_override_minutes <= 480)",
            name="ck_branch_item_overrides_prep_time_range",
        ),
    )

    brand_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    branch_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    menu_item_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    price_override: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    is_available_override: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    prep_time_override_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    branch_config: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    updated_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class BranchMenuOptionOverride(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """Per-branch overrides for variant/add-on option availability and price adjustment."""

    __tablename__ = "branch_menu_option_overrides"
    __table_args__ = (
        UniqueConstraint(
            "branch_id",
            "menu_option_id",
            name="uq_branch_menu_option_overrides_branch_option",
        ),
        ForeignKeyConstraint(
            ["branch_id", "tenant_id", "brand_id"],
            ["branches.id", "branches.tenant_id", "branches.brand_id"],
            name="fk_branch_option_overrides_branch_tenant_brand",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["menu_option_id", "tenant_id", "brand_id"],
            ["menu_options.id", "menu_options.tenant_id", "menu_options.brand_id"],
            name="fk_branch_option_overrides_option_tenant_brand",
            ondelete="RESTRICT",
        ),
    )

    brand_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    branch_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    menu_option_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    is_available_override: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    price_adjustment_override: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    updated_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
