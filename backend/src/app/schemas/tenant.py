from datetime import datetime

from pydantic import BaseModel, Field


class TenantBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    domain: str = Field(..., min_length=1, max_length=255)
    description: str | None = None


class TenantCreate(TenantBase):
    pass


class TenantUpdate(TenantBase):
    name: str | None = Field(None, min_length=1, max_length=255)
    domain: str | None = Field(None, min_length=1, max_length=255)
    description: str | None = None


class TenantOut(TenantBase):
    id: int
    created_at: datetime
    updated_at: datetime | None = None
    is_deleted: bool = False
    selected: bool = False

    model_config = {"from_attributes": True}
