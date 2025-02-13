from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db.database import Base


class Tenant(Base):
    """Tenant model."""

    __tablename__ = "tenant"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    domain: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)

    # Relationships
    users = relationship("User", secondary="tenant_user", back_populates="tenants")
    projects = relationship("Project", back_populates="tenant")
    tracked_pages = relationship("TrackedPage", back_populates="tenant")