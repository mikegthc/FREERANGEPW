from typing import Annotated, Literal

from pydantic import BaseModel, Field

from src.app.schemas.brief import BriefResponse
from src.app.schemas.content_optimization import ContentOptimizationResponse


class DocumentBase(BaseModel):
    """Base schema for document responses."""

    id: int
    type: Literal["brief", "content_optimization"]


class BriefDocumentResponse(BriefResponse, DocumentBase):
    """Schema for brief document response."""

    type: Literal["brief"] = "brief"

    model_config = {"from_attributes": True}


class ContentOptimizationDocumentResponse(ContentOptimizationResponse, DocumentBase):
    """Schema for content optimization document response."""

    type: Literal["content_optimization"] = "content_optimization"

    model_config = {"from_attributes": True}


DocumentResponse = Annotated[BriefDocumentResponse | ContentOptimizationDocumentResponse, Field(discriminator="type")]

# List Response Schemas


class DocumentListResponse(BaseModel):
    """Schema for list of documents response."""

    items: list[DocumentResponse]
    skip: int
    limit: int
    total: int

    model_config = {"from_attributes": True}
