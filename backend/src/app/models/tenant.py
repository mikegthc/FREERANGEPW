from datetime import datetime
from typing import List

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db.database import AuditableMixin
from .tenant_user import tenant_user


class Tenant(AuditableMixin):
    """Represents an Operating Entity (OE) within Allianz"""
    __tablename__ = "tenant"

    id: Mapped[int] = mapped_column("id", autoincrement=True, nullable=False, unique=True, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationships
    users = relationship("User", secondary=tenant_user, back_populates="tenants")
    keywords = relationship("Keyword", back_populates="tenant")
    projects = relationship("Project", back_populates="tenant")