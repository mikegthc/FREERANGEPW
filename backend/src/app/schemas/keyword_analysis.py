from typing import Any

from pydantic import BaseModel

from src.app.models.enums import CountryEnum, LanguageEnum
from src.app.schemas.document_base import DocumentResponseBase


# Base Schemas
class KeywordAnalysisBase(BaseModel):
    """Base schema for keyword analysis."""

    tenant_id: int | None = None
    title: str | None = None
    description: str | None = None
    status: str | None = None
    focus_keyword: str | None = None
    country: CountryEnum | None = None
    language: LanguageEnum | None = None
    analysis_metadata: dict[str, Any] | None = None
    created_by_id: int | None = None
    updated_by_id: int | None = None

    model_config = {"from_attributes": True}


class KeywordAnalysisCreate(KeywordAnalysisBase):
    """Schema for creating a keyword analysis."""

    title: str
    tenant_id: int
    focus_keyword: str

    model_config = {"extra": "allow"}


class KeywordAnalysisUpdate(KeywordAnalysisBase):
    """Schema for updating a keyword analysis."""

    ...


class KeywordAnalysisResponse(DocumentResponseBase):
    """Schema for keyword analysis response."""

    # KeywordAnalysis-specific fields
    analysis_metadata: dict[str, Any] | None = None


# Competitor Selection Schemas
class CompetitorInfo(BaseModel):
    """Schema for competitor information from SERP results."""

    id: int
    url: str
    domain: str
    title: str | None = None
    snippet: str | None = None
    rank: int

    model_config = {"from_attributes": True}


class CompetitorSelectionResponse(BaseModel):
    """Schema for competitor selection response."""

    focus_keyword: str
    competitors: list[CompetitorInfo]
    total_found: int

    model_config = {"from_attributes": True}


class CompetitorSelectionRequest(BaseModel):
    """Schema for competitor selection request."""

    selected_competitor_ids: list[int]

    model_config = {"from_attributes": True}


class ProcessWithCompetitorsRequest(BaseModel):
    """Schema for processing keyword analysis with selected competitors."""

    selected_competitor_ids: list[int] | None = (
        None  # If None, will fetch and return competitors for selection
    )

    model_config = {"from_attributes": True}
