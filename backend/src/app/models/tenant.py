from datetime import UTC, datetime
from typing import List, TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db.database import Base
from .tenant_user import tenant_user

if TYPE_CHECKING:
    from .user import User
    from .seo import Project


class Tenant(Base):
    """Represents an Operating Entity (OE) within Allianz"""
    __tablename__ = "tenant"

    id: Mapped[int] = mapped_column("id", autoincrement=True, nullable=False, unique=True, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Audit fields
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now(UTC))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    is_deleted: Mapped[bool] = mapped_column(default=False, index=True)

    # User references
    created_by_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("user.id"), nullable=True)

    # Relationships
    projects: Mapped[List["Project"]] = relationship(back_populates="tenant", cascade="all, delete-orphan")
    users: Mapped[List["User"]] = relationship(
        "User",
        secondary=tenant_user,
        back_populates="tenants",
        lazy="selectin"  # Eager loading for better performance
    )
    keywords = relationship("Keyword", back_populates="tenant") 