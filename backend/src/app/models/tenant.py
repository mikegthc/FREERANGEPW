from sqlalchemy import Column, Integer, String, Boolean
from sqlalchemy.orm import relationship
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
    is_deleted = Column(Boolean, default=False)

    # Relationships
    users = relationship("TenantUser", back_populates="tenant", cascade="all, delete-orphan")
    projects = relationship("Project", back_populates="tenant", cascade="all, delete-orphan")
