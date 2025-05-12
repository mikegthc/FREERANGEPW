from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, Boolean, UniqueConstraint
from sqlalchemy.orm import relationship
from ..core.db.base_model import Base
from typing import TYPE_CHECKING
from datetime import datetime, UTC

if TYPE_CHECKING:
    from .user import User

class TenantUser(Base):
    __tablename__ = "tenant_users"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    role = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))
    is_deleted = Column(Boolean, default=False)

    # Relationships
    user = relationship("User", back_populates="tenant_users")
    tenant = relationship("Tenant", back_populates="tenant_users")

    # Make user_id and tenant_id unique together
    __table_args__ = (
        UniqueConstraint('user_id', 'tenant_id', name='uix_user_tenant'),
    )

    def __str__(self):
        return f"Tenant {self.tenant_id} del:{self.is_deleted}({self.id})"
        
    def __repr__(self):
        return self.__str__()
