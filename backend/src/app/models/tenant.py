from sqlalchemy import Column, Integer, String, Boolean, Text
from sqlalchemy.orm import relationship
from sqlalchemy.ext.associationproxy import association_proxy
from ..core.db.base_model import Base

# Remove existing 'tenants' table if already registered to avoid redefinition errors
if "tenants" in Base.metadata.tables:
    del Base.metadata.tables["tenants"]

class Tenant(Base):
    __tablename__ = "tenants"
    __table_args__ = {"extend_existing": True}
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    domain = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    is_deleted = Column(Boolean, default=False)

    # Relationships
    tenant_users = relationship("TenantUser", back_populates="tenant", cascade="all, delete-orphan")
    users = association_proxy("tenant_users", "user")
    projects = relationship("Project", back_populates="tenant", cascade="all, delete-orphan")
    tracked_pages = relationship("TrackedPage", back_populates="tenant", cascade="all, delete-orphan")
    # briefs relationship removed as it's now accessed through projects
