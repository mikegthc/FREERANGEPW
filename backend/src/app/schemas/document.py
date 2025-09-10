from typing import Annotated, Literal

from pydantic import BaseModel, Field

from src.app.schemas.brief import BriefResponse
from src.app.schemas.competitor_analysis import CompetitorAnalysisResponse
from src.app.schemas.content_optimization import ContentOptimizationResponse
from src.app.schemas.keyword_analysis import KeywordAnalysisResponse


class DocumentBase(BaseModel):
    """Base schema for document responses."""

    id: int
    type: Literal["brief", "content_optimization", "keyword_analysis", "competitor_analysis"]


class BriefDocumentResponse(BriefResponse, DocumentBase):
    """Schema for brief document response."""

    type: Literal["brief"] = "brief"

    model_config = {"from_attributes": True}


class ContentOptimizationDocumentResponse(ContentOptimizationResponse, DocumentBase):
    """Schema for content optimization document response."""

    type: Literal["content_optimization"] = "content_optimization"

    model_config = {"from_attributes": True}


class KeywordAnalysisDocumentResponse(KeywordAnalysisResponse, DocumentBase):
    """Schema for keyword analysis document response."""

    type: Literal["keyword_analysis"] = "keyword_analysis"

    model_config = {"from_attributes": True}


class CompetitorAnalysisDocumentResponse(CompetitorAnalysisResponse, DocumentBase):
    """Schema for competitor analysis document response."""

    type: Literal["competitor_analysis"] = "competitor_analysis"

    model_config = {"from_attributes": True}


DocumentResponse = Annotated[
    BriefDocumentResponse | ContentOptimizationDocumentResponse | KeywordAnalysisDocumentResponse | CompetitorAnalysisDocumentResponse, 
    Field(discriminator="type")
]

# List Response Schemas


class DocumentListResponse(BaseModel):
    """Schema for list of documents response."""

    items: list[DocumentResponse]
    skip: int
    limit: int
    total: int

    model_config = {"from_attributes": True}
