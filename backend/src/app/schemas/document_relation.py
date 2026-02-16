from datetime import datetime
from typing import Any

from pydantic import BaseModel

from src.app.models.enums import DocumentType


class DocumentRelationCreate(BaseModel):
    """Schema for creating a document relation."""

    source_document_id: int
    target_document_id: int
    relation_type: DocumentType
    metadata_: dict[str, Any] | None = None

    model_config = {"from_attributes": True}


class DocumentRelationResponse(BaseModel):
    """Schema for document relation response."""

    id: int
    source_document_id: int
    target_document_id: int
    relation_type: DocumentType
    metadata_: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
