from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    text,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TenantScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin


class RestaurantRole(StrEnum):
    """Restaurant-scoped employee roles."""

    OWNER = "owner"
    MANAGER = "manager"
    KITCHEN_STAFF = "kitchen_staff"
    WAITER = "waiter"
    CASHIER = "cashier"


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Global platform account used by customers, staff, and platform admins."""

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    is_platform_admin: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )

    memberships: Mapped[list["RestaurantMembership"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )


class RefreshToken(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Persisted SHA-256 hash of issued JWT refresh tokens for rotation and revocation."""

    __tablename__ = "refresh_tokens"

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    jti: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="refresh_tokens")


class RestaurantMembership(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """Assigns a global user to a restaurant tenant (and optionally a specific branch)."""

    __tablename__ = "restaurant_memberships"
    __table_args__ = (
        ForeignKeyConstraint(
            ["branch_id", "tenant_id"],
            ["branches.id", "branches.tenant_id"],
            name="fk_restaurant_memberships_branch_tenant",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_restaurant_memberships_tenant_user_global",
            "tenant_id",
            "user_id",
            unique=True,
            postgresql_where=text("branch_id IS NULL"),
        ),
        Index(
            "uq_restaurant_memberships_tenant_user_branch",
            "tenant_id",
            "user_id",
            "branch_id",
            unique=True,
            postgresql_where=text("branch_id IS NOT NULL"),
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        index=True,
    )
    role: Mapped[RestaurantRole] = mapped_column(
        SAEnum(
            RestaurantRole,
            name="restaurant_role",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )

    user: Mapped["User"] = relationship(back_populates="memberships")
