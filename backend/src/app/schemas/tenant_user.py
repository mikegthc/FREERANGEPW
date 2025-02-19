from datetime import datetime
from pydantic import BaseModel
from src.app.models.enums import TenantRole

class TenantUserBase(BaseModel):
    """Base schema for tenant-user association."""
    user_id: int
    tenant_id: int
    role: str = TenantRole.MEMBER.value

class TenantUserCreate(TenantUserBase):
    """Schema for creating a tenant-user association."""
    pass

class TenantUserOut(TenantUserBase):
    """Schema for tenant-user association response."""
    created_at: datetime
    updated_at: datetime

    class Config:
        """Pydantic config."""
        from_attributes = True 