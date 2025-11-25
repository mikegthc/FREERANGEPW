from typing import Any

from pydantic import BaseModel


class DocumentResourceBase(BaseModel):
    """Base schema for document resources."""
    document_id: int | None = None
    resource_type: str | None = None
    content: dict[str, Any] | None = None

    model_config = {"from_attributes": True}


class DocumentResourceCreate(DocumentResourceBase):
    """Schema for creating a document resource."""
    document_id: int
    resource_type: str
    content: dict[str, Any]


class DocumentResourceUpdate(DocumentResourceBase):
    """Schema for updating a document resource."""

    ...
