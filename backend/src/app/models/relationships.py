"""This module defines relationships between models after they are defined to avoid circular imports."""

from sqlalchemy.orm import relationship

from .tenant import Tenant
from .user import User
from .tenant_user import TenantUser

def configure_relationships():
    """Configure relationships after all models are loaded."""
    User.tenant_users = relationship("TenantUser", back_populates="user", cascade="all, delete-orphan")
    Tenant.tenant_users = relationship("TenantUser", back_populates="tenant", cascade="all, delete-orphan")
    TenantUser.user = relationship("User", back_populates="tenant_users")
    TenantUser.tenant = relationship("Tenant", back_populates="tenant_users") 