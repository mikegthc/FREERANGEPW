from enum import Enum
from typing import Optional, List

from sqlalchemy import String, Enum as SQLAlchemyEnum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from .tenant_user import tenant_user
from .tenant import Tenant


class UserRole(str, Enum):
    """User role enumeration."""
    ADMIN = "admin"
    SEO_MANAGER = "seo_manager"
    CONTENT_EDITOR = "content_editor"
    VIEWER = "viewer"


class User(Base):
    """User model."""

    __tablename__ = "user"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    username: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    hashed_password: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(default=True)
    is_superuser: Mapped[bool] = mapped_column(default=False)
    role: Mapped[UserRole] = mapped_column(SQLAlchemyEnum(UserRole), default=UserRole.VIEWER)
    tenant_id: Mapped[Optional[int]] = mapped_column(ForeignKey("tenant.id"), nullable=True)

    # Relationships
    tenants = relationship("Tenant", secondary=tenant_user, back_populates="users", lazy="selectin")
    tenant = relationship("Tenant", foreign_keys=[tenant_id])
    comments = relationship("Comment", back_populates="user", lazy="selectin")

    def __repr__(self) -> str:
        """String representation."""
        return f"<User {self.email}>"
