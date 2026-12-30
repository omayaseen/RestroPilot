from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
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


class DiningSectionType(StrEnum):
    INDOOR = "indoor"
    OUTDOOR = "outdoor"
    TERRACE = "terrace"
    PRIVATE_DINING = "private_dining"
    BAR = "bar"
    LOUNGE = "lounge"
    PATIO = "patio"
    OTHER = "other"


class TableShape(StrEnum):
    ROUND = "round"
    SQUARE = "square"
    RECTANGLE = "rectangle"
    OVAL = "oval"
    CUSTOM = "custom"


class FloorPlanVersionStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class TableOperationalOverride(StrEnum):
    OCCUPIED = "occupied"
    CLEANING = "cleaning"
    UNAVAILABLE = "unavailable"


class Floor(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """Physical floor level belonging to a restaurant branch."""

    __tablename__ = "floors"
    __table_args__ = (
        UniqueConstraint("id", "tenant_id", "branch_id", name="uq_floors_id_tenant_branch"),
        ForeignKeyConstraint(
            ["branch_id", "tenant_id"],
            ["branches.id", "branches.tenant_id"],
            name="fk_floors_branch_tenant",
            ondelete="RESTRICT",
        ),
        CheckConstraint("width >= 400 AND width <= 5000", name="ck_floors_width_range"),
        CheckConstraint("height >= 300 AND height <= 5000", name="ck_floors_height_range"),
        CheckConstraint("display_order >= 0", name="ck_floors_display_order_non_negative"),
        Index("ix_floors_tenant_branch_order", "tenant_id", "branch_id", "display_order"),
    )

    branch_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False, default=1200, server_default="1200")
    height: Mapped[int] = mapped_column(Integer, nullable=False, default=800, server_default="800")
    canvas_settings: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    display_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DiningSection(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """Named dining zone within a floor (indoor, outdoor, terrace, etc.)."""

    __tablename__ = "dining_sections"
    __table_args__ = (
        UniqueConstraint(
            "id", "tenant_id", "branch_id", name="uq_dining_sections_id_tenant_branch"
        ),
        ForeignKeyConstraint(
            ["branch_id", "tenant_id"],
            ["branches.id", "branches.tenant_id"],
            name="fk_dining_sections_branch_tenant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["floor_id", "tenant_id", "branch_id"],
            ["floors.id", "floors.tenant_id", "floors.branch_id"],
            name="fk_dining_sections_floor_tenant_branch",
            ondelete="RESTRICT",
        ),
        CheckConstraint("width > 0 AND width <= 5000", name="ck_dining_sections_width_range"),
        CheckConstraint("height > 0 AND height <= 5000", name="ck_dining_sections_height_range"),
        Index("ix_dining_sections_tenant_branch_floor", "tenant_id", "branch_id", "floor_id"),
    )

    branch_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    floor_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    section_type: Mapped[DiningSectionType] = mapped_column(
        SAEnum(
            DiningSectionType,
            name="dining_section_type",
            values_callable=lambda enum_cls: [m.value for m in enum_cls],
        ),
        nullable=False,
        default=DiningSectionType.INDOOR,
        server_default=DiningSectionType.INDOOR.value,
    )
    pos_x: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default="0")
    pos_y: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default="0")
    width: Mapped[float] = mapped_column(Float, nullable=False, default=300.0, server_default="300")
    height: Mapped[float] = mapped_column(
        Float, nullable=False, default=220.0, server_default="220"
    )
    visual_props: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DiningTable(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """Restaurant table entity preserved softly so historical orders keep their references."""

    __tablename__ = "dining_tables"
    __table_args__ = (
        UniqueConstraint("id", "tenant_id", "branch_id", name="uq_dining_tables_id_tenant_branch"),
        ForeignKeyConstraint(
            ["branch_id", "tenant_id"],
            ["branches.id", "branches.tenant_id"],
            name="fk_dining_tables_branch_tenant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["floor_id", "tenant_id", "branch_id"],
            ["floors.id", "floors.tenant_id", "floors.branch_id"],
            name="fk_dining_tables_floor_tenant_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["section_id", "tenant_id", "branch_id"],
            ["dining_sections.id", "dining_sections.tenant_id", "dining_sections.branch_id"],
            name="fk_dining_tables_section_tenant_branch",
            ondelete="SET NULL",
        ),
        Index(
            "uq_dining_tables_branch_number_active",
            "tenant_id",
            "branch_id",
            text("lower(table_number)"),
            unique=True,
            postgresql_where=text("archived_at IS NULL"),
        ),
        Index("ix_dining_tables_tenant_branch_floor", "tenant_id", "branch_id", "floor_id"),
        CheckConstraint("capacity >= 1 AND capacity <= 50", name="ck_dining_tables_capacity_range"),
        CheckConstraint("width >= 20 AND width <= 1000", name="ck_dining_tables_width_range"),
        CheckConstraint("height >= 20 AND height <= 1000", name="ck_dining_tables_height_range"),
        CheckConstraint(
            "rotation >= -360 AND rotation <= 360", name="ck_dining_tables_rotation_range"
        ),
    )

    branch_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    floor_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    section_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), nullable=True, index=True
    )
    table_number: Mapped[str] = mapped_column(String(64), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=4, server_default="4")
    shape: Mapped[TableShape] = mapped_column(
        SAEnum(
            TableShape,
            name="table_shape",
            values_callable=lambda enum_cls: [m.value for m in enum_cls],
        ),
        nullable=False,
        default=TableShape.SQUARE,
        server_default=TableShape.SQUARE.value,
    )
    pos_x: Mapped[float] = mapped_column(Float, nullable=False, default=100.0, server_default="100")
    pos_y: Mapped[float] = mapped_column(Float, nullable=False, default=100.0, server_default="100")
    width: Mapped[float] = mapped_column(Float, nullable=False, default=80.0, server_default="80")
    height: Mapped[float] = mapped_column(Float, nullable=False, default=80.0, server_default="80")
    rotation: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default="0")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    visual_props: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    operational_status_override: Mapped[TableOperationalOverride | None] = mapped_column(
        SAEnum(
            TableOperationalOverride,
            name="table_operational_override",
            values_callable=lambda enum_cls: [m.value for m in enum_cls],
        ),
        nullable=True,
    )
    operational_status_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    operational_status_updated_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FloorPlanVersion(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """Versioned snapshot of a branch's complete floor plan layout."""

    __tablename__ = "floor_plan_versions"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "branch_id", "version_number", name="uq_floor_plan_versions_branch_num"
        ),
        ForeignKeyConstraint(
            ["branch_id", "tenant_id"],
            ["branches.id", "branches.tenant_id"],
            name="fk_floor_plan_versions_branch_tenant",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_floor_plan_versions_one_active",
            "tenant_id",
            "branch_id",
            unique=True,
            postgresql_where=text("is_active_published IS TRUE"),
        ),
        Index(
            "ix_floor_plan_versions_tenant_branch_status",
            "tenant_id",
            "branch_id",
            "status",
        ),
        CheckConstraint("version_number >= 1", name="ck_floor_plan_versions_num_positive"),
        CheckConstraint("edit_revision >= 1", name="ck_floor_plan_versions_revision_positive"),
    )

    branch_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[FloorPlanVersionStatus] = mapped_column(
        SAEnum(
            FloorPlanVersionStatus,
            name="floor_plan_version_status",
            values_callable=lambda enum_cls: [m.value for m in enum_cls],
        ),
        nullable=False,
        default=FloorPlanVersionStatus.DRAFT,
        server_default=FloorPlanVersionStatus.DRAFT.value,
    )
    is_active_published: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    edit_revision: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    title: Mapped[str | None] = mapped_column(String(160), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    layout_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    restored_from_version_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("floor_plan_versions.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    published_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
