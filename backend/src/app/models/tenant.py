from typing import TYPE_CHECKING, Optional

from sqlalchemy import Text
from sqlalchemy.ext.associationproxy import association_proxy
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db.base_model import Base

if TYPE_CHECKING:
    from .seo import Brief
    from .tenant_user import TenantUser
    from .tracked_page import TrackedPage

# Remove existing 'tenants' table if already registered to avoid redefinition errors
if "tenants" in Base.metadata.tables:
    del Base.metadata.tables["tenants"]


class Tenant(Base):
    """Tenant model."""

    __tablename__ = "tenants"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    domain: Mapped[Optional[str]] = mapped_column(nullable=True)
    is_deleted: Mapped[bool] = mapped_column(default=False)

    # Relationships
    tenant_users: Mapped[list["TenantUser"]] = relationship(
        "TenantUser", back_populates="tenant", cascade="all, delete-orphan"
    )
    users = association_proxy("tenant_users", "user")

    briefs: Mapped[list["Brief"]] = relationship("Brief", back_populates="tenant", cascade="all, delete-orphan")
    tracked_pages: Mapped[list["TrackedPage"]] = relationship(
        "TrackedPage", back_populates="tenant", cascade="all, delete-orphan"
    )

    def __str__(self) -> str:
        return f"{self.name} ({self.id})"

    def __repr__(self) -> str:
        return self.__str__()
