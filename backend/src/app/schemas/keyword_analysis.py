from datetime import datetime
from typing import Any

from pydantic import BaseModel

from src.app.models.enums import CountryEnum, LanguageEnum
from src.app.schemas.document_base import DocumentResponseBase


# Base Schemas
class KeywordAnalysisBase(BaseModel):
    """Base schema for keyword analysis."""

    brief_id: int | None = None
    tenant_id: int | None = None
    title: str | None = None
    description: str | None = None
    status: str | None = None
    focus_keyword: str | None = None
    analysis_metadata: dict[str, Any] | None = None
    created_by_id: int | None = None
    updated_by_id: int | None = None

    model_config = {"from_attributes": True}


class KeywordAnalysisCreate(KeywordAnalysisBase):
    """Schema for creating a keyword analysis."""

    brief_id: int | None = None
    title: str
    tenant_id: int

    model_config = {"extra": "allow"}


class KeywordAnalysisUpdate(KeywordAnalysisBase):
    """Schema for updating a keyword analysis."""

    ...


class KeywordAnalysisResponse(DocumentResponseBase):
    """Schema for keyword analysis response."""

    # KeywordAnalysis-specific fields
    brief_id: int | None = None
    analysis_metadata: dict[str, Any] | None = None
    country: CountryEnum | None = None
    language: LanguageEnum | None = None
    tracked_page_url: str | None = None