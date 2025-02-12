from typing import List, Optional
from pydantic import BaseModel, Field

from ..core.schemas import AuditableSchema
from .user import UserRead


class TenantBase(BaseModel):
    """Base schema for tenant data."""
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None


class TenantCreate(TenantBase):
    """Schema for creating a new tenant."""
    pass


class TenantUpdate(TenantBase):
    """Schema for updating an existing tenant."""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None


class TenantInDB(TenantBase, AuditableSchema):
    """Schema for tenant data from database."""
    pass


class TenantWithUsers(TenantInDB):
    """Schema for tenant data with related users."""
    users: List[UserRead] = [] 