from sqlalchemy import Column, Integer, String, Text, Boolean
from sqlalchemy.orm import relationship

from ..core.db.base_model import Base
from sqlalchemy.ext.associationproxy import association_proxy


# Remove existing 'tenants' table if already registered to avoid redefinition errors
if "tenants" in Base.metadata.tables:
    del Base.metadata.tables["tenants"]

class Tenant(Base):
    """Tenant model."""

    __tablename__ = "tenants"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    domain = Column(String, nullable=True)
    is_deleted = Column(Boolean, default=False)

    # Relationships
    tenant_users = relationship("TenantUser", back_populates="tenant", cascade="all, delete-orphan")
    users = association_proxy("tenant_users", "user")

    briefs = relationship("Brief", back_populates="tenant", cascade="all, delete-orphan")
    tracked_pages = relationship("TrackedPage", back_populates="tenant", cascade="all, delete-orphan")

    def __str__(self):
        return f"{self.name} ({self.id})"
        
    def __repr__(self):
        return self.__str__()