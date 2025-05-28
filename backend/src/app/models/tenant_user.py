from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db.base_model import Base

if TYPE_CHECKING:
    from .tenant import Tenant
    from .user import User


class TenantUser(Base):
    __tablename__ = "tenant_users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    role: Mapped[str] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    is_deleted: Mapped[bool] = mapped_column(default=False)

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="tenant_users")
    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="tenant_users")

    # Make user_id and tenant_id unique together
    __table_args__ = (UniqueConstraint("user_id", "tenant_id", name="uix_user_tenant"),)

    def __str__(self) -> str:
        return f"Tenant {self.tenant_id} del:{self.is_deleted}({self.id})"

    def __repr__(self) -> str:
        return self.__str__()
