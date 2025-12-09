from datetime import datetime

from pydantic import BaseModel


class DocumentResponseBase(BaseModel):
    """Base schema for all document responses with shared fields."""

    # Common Document fields (from documents table)
    id: int
    tenant_id: int
    project_id: int | None = None
    title: str | None = None
    description: str | None = None
    status: str = "draft"
    focus_keyword: str | None = None

    # Common metadata from Base and UserTrackedBase
    is_deleted: bool = False
    created_at: datetime
    updated_at: datetime
    created_by_id: int
    updated_by_id: int | None = None
    created_by_name: str | None = None

    model_config = {"from_attributes": True}


class DocumentUpdate(BaseModel):
    """Schema for updating a document."""

    project_id: int | None = None
    title: str | None = None
    description: str | None = None
    status: str | None = None


class DocumentCreate(DocumentResponseBase):
    """Schema for creating a document."""

    ...
