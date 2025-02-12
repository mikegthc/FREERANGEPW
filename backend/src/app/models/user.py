from datetime import datetime
from enum import Enum

from sqlalchemy import DateTime, Enum as SQLEnum, String, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db.database import AuditableMixin
from .tenant_user import tenant_user


class UserRole(str, Enum):
    ADMIN = "admin"
    MANAGER = "manager"
    MEMBER = "member"
    VIEWER = "viewer"


class User(AuditableMixin):
    """User model."""

    __tablename__ = "user"

    id: Mapped[int] = mapped_column("id", autoincrement=True, nullable=False, unique=True, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    username: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    hashed_password: Mapped[str] = mapped_column(String(255))
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_superuser: Mapped[bool] = mapped_column(Boolean, default=False)
    role: Mapped[UserRole] = mapped_column(SQLEnum(UserRole), default=UserRole.VIEWER)
    
    # Soft deletion
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Relationships
    tenants = relationship("Tenant", secondary=tenant_user, back_populates="users")
    authored_comments = relationship("Comment", foreign_keys="[Comment.user_id]", back_populates="author")
    created_comments = relationship("Comment", foreign_keys="[Comment.created_by_id]", back_populates="created_by")
    updated_comments = relationship("Comment", foreign_keys="[Comment.updated_by_id]", back_populates="updated_by")
    assigned_briefs = relationship("Brief", foreign_keys="Brief.assigned_to_id", back_populates="assigned_to")
    audit_entries = relationship("EntityAudit", back_populates="user")

    def __repr__(self) -> str:
        """String representation."""
        return f"<User {self.email}>"
