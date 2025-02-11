from enum import Enum
from typing import List
from sqlalchemy.orm import Mapped, relationship
from datetime import datetime, UTC
from sqlalchemy import String
from sqlalchemy.orm import mapped_column

from app.core.db.database import Base
from app.models.tenant_user import tenant_user

class TenantRole(str, Enum):
    ADMIN = "admin"
    MANAGER = "manager"
    MEMBER = "member"
    VIEWER = "viewer"

class Tenant(Base):
    __tablename__ = "tenant"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(default=datetime.now(UTC), onupdate=datetime.now(UTC))
    is_deleted: Mapped[bool] = mapped_column(default=False)

    users: Mapped[List["User"]] = relationship(
        "User",
        secondary=tenant_user,
        back_populates="tenants",
        lazy="selectin"
    ) 