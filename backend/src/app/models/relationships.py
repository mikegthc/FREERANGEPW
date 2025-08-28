"""This module defines relationships between models after they are defined to avoid circular imports."""

from sqlalchemy.orm import relationship

from .tenant import Tenant
from .tenant_user import TenantUser
from .user import User


def configure_relationships() -> None:
    """Configure relationships after all models are loaded."""
    User.tenant_users = relationship("TenantUser", back_populates="user", cascade="all, delete-orphan")
    Tenant.tenant_users = relationship("TenantUser", back_populates="tenant", cascade="all, delete-orphan")
    TenantUser.user = relationship("User", back_populates="tenant_users")
    TenantUser.tenant = relationship("Tenant", back_populates="tenant_users")
