from enum import Enum
from typing import List
from sqlalchemy.orm import Mapped, relationship
from datetime import datetime, UTC
from sqlalchemy import String, Text, ForeignKey
from sqlalchemy.orm import mapped_column

from app.models.base import Base
from .tenant_user import tenant_user

class TenantRole(str, Enum):
    ADMIN = "admin"
    MANAGER = "manager"
    MEMBER = "member"
    VIEWER = "viewer"

class Tenant(Base):
    """Tenant model representing an organization."""

    __tablename__ = "tenant"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[str] = mapped_column(String(1000), nullable=True)

    # Audit fields
    created_at: Mapped[datetime] = mapped_column(default=datetime.now(UTC))
    updated_at: Mapped[datetime | None] = mapped_column(default=None)
    deleted_at: Mapped[datetime | None] = mapped_column(default=None)
    is_deleted: Mapped[bool] = mapped_column(default=False, index=True)

    # User references
    created_by_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("user.id"), nullable=True)

    # Relationships
    users: Mapped[List["User"]] = relationship(
        "User",
        secondary=tenant_user,
        back_populates="tenants",
        lazy="selectin"
    )
    projects = relationship("Project", back_populates="tenant")
    keywords = relationship("Keyword", back_populates="tenant") 