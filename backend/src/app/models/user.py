from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.ext.associationproxy import AssociationProxy, association_proxy
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db.base_model import Base

if TYPE_CHECKING:
    from .seo import Brief
    from .tenant import Tenant, TenantSpendingEvent
    from .tenant_user import TenantUser
from .enums import UserRole


class User(Base):
    """User model."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column("id", autoincrement=True, nullable=False, unique=True, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    username: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    hashed_password: Mapped[str] = mapped_column(String(255))
    first_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_superuser: Mapped[bool] = mapped_column(Boolean, default=False)
    role: Mapped[UserRole] = mapped_column(SQLEnum(UserRole), default=UserRole.VIEWER)
    oauth_sub: Mapped[str | None] = mapped_column(String(255), nullable=True)  # OAuth subject identified "sub"

    # Soft deletion
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Relationships
    tenant_users: Mapped[list["TenantUser"]] = relationship("TenantUser", back_populates="user")
    tenants: AssociationProxy[list["Tenant"]] = association_proxy("tenant_users", "tenant")
    spending_events: Mapped[list["TenantSpendingEvent"]] = relationship(
        "TenantSpendingEvent",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    assigned_briefs: Mapped[list["Brief"]] = relationship(
        "app.models.seo.Brief", foreign_keys="app.models.seo.Brief.assigned_to_id", back_populates="assigned_to"
    )

    def __str__(self) -> str:
        return f"{self.email} ({self.id})"

    def __repr__(self) -> str:
        return self.__str__()
