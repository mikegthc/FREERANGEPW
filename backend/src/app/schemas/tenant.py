from datetime import datetime

from pydantic import BaseModel, Field


class TenantBase(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    domain: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None


class TenantCreate(TenantBase):
    name: str = Field(..., min_length=1, max_length=255)
    domain: str = Field(..., min_length=1, max_length=255)


class TenantUpdate(TenantBase): ...


class TenantOut(TenantBase):
    id: int
    name: str
    domain: str
    created_at: datetime
    updated_at: datetime | None = None
    is_deleted: bool = False
    selected: bool = False

    model_config = {"from_attributes": True}
