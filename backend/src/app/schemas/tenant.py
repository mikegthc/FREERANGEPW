from pydantic import BaseModel
from typing import Optional

class TenantBase(BaseModel):
    name: str
    domain: str
    description: Optional[str] = None

class TenantCreate(TenantBase):
    pass

class TenantUpdate(BaseModel):
    name: Optional[str] = None
    domain: Optional[str] = None

class TenantOut(TenantBase):
    id: int
    is_deleted: bool

    class Config:
        """Pydantic config."""
        from_attributes = True
