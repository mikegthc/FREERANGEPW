from sqlalchemy import Column, Integer, String, ForeignKey
from sqlalchemy.orm import relationship
from ..core.db.base_model import Base
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .user import User

class TenantUser(Base):
    __tablename__ = "tenant_users"
    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), primary_key=True)
    role = Column(String, nullable=False)

    # Relationships
    user = relationship("User", back_populates="tenant_users")
    tenant = relationship("Tenant", back_populates="tenant_users")
