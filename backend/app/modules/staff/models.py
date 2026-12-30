from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, ForeignKeyConstraint, Index, String, text
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TenantScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.modules.identity.models import RestaurantRole


class InvitationStatus(StrEnum):
    """Lifecycle states for staff invitations."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    REVOKED = "revoked"
    EXPIRED = "expired"


class StaffInvitation(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """Invitation allowing an employee to join a specific restaurant tenant/branch."""

    __tablename__ = "staff_invitations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["branch_id", "tenant_id"],
            ["branches.id", "branches.tenant_id"],
            name="fk_staff_invitations_branch_tenant",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_staff_invitations_pending_global",
            "tenant_id",
            "email",
            unique=True,
            postgresql_where=text("status = 'pending' AND branch_id IS NULL"),
        ),
        Index(
            "uq_staff_invitations_pending_branch",
            "tenant_id",
            "email",
            "branch_id",
            unique=True,
            postgresql_where=text("status = 'pending' AND branch_id IS NOT NULL"),
        ),
    )

    branch_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        index=True,
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    role: Mapped[RestaurantRole] = mapped_column(
        SAEnum(
            RestaurantRole,
            name="restaurant_role",
            create_type=False,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    status: Mapped[InvitationStatus] = mapped_column(
        SAEnum(
            InvitationStatus,
            name="invitation_status",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=InvitationStatus.PENDING,
        server_default=InvitationStatus.PENDING.value,
        index=True,
    )
    invited_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    accepted_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
