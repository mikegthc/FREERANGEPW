from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, ConfigDict

from src.app.models.audit import AuditAction


class EntityAuditBase(BaseModel):
    """Base schema for entity audit entries."""
    entity_type: str
    entity_id: int
    action: AuditAction
    user_id: Optional[int] = None


class EntityAuditCreate(EntityAuditBase):
    """Schema for creating entity audit entries."""
    pass


class EntityAuditUpdate(EntityAuditBase):
    """Schema for updating entity audit entries."""
    pass


class EntityAuditResponse(EntityAuditBase):
    """Schema for entity audit entry responses."""
    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class EntityAuditListResponse(BaseModel):
    """Schema for paginated entity audit entry responses."""
    total: int
    items: List[EntityAuditResponse]
    page: int
    size: int
    pages: int 