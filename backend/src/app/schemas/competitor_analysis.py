from datetime import datetime
from typing import Any

from pydantic import BaseModel

from src.app.core.schemas import ErrorMixin, HeadingItem
from src.app.models.enums import CountryEnum, LanguageEnum
from src.app.schemas.document_base import DocumentResponseBase


class Competitor(ErrorMixin, BaseModel):
    """Schema for competitor data."""

    internal_links: int
    id: int | None = None
    page_type: str
    title: str
    external_links: int
    page_metadata: dict[str, Any]
    meta_description: str
    key_findings: str
    last_modified: str | None = None  # ISO formatted datetime string
    faqs: str
    faq_count: int | None = 0
    date_created: str | None = None  # ISO formatted datetime string
    cta_position: str
    word_count: int
    name: str
    ranking: int
    images: str
    image_count: int | None = 0
    url: str
    tables: str
    table_count: int | None = 0
    number: int
    position: int
    domestic: bool
    heading_structure: str | list[HeadingItem]
    # Include ai_insights field to match frontend
    ai_insights: str | None = None


# Base Schemas
class CompetitorAnalysisBase(BaseModel):
    """Base schema for competitor analysis."""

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


class CompetitorAnalysisCreate(CompetitorAnalysisBase):
    """Schema for creating a competitor analysis."""

    brief_id: int | None = None
    title: str
    tenant_id: int

    model_config = {"extra": "allow"}


class CompetitorAnalysisUpdate(CompetitorAnalysisBase):
    """Schema for updating a competitor analysis."""

    ...


class CompetitorAnalysisResponse(DocumentResponseBase):
    """Schema for competitor analysis response - for Document API."""

    # CompetitorAnalysis-specific fields
    brief_id: int | None = None
    analysis_metadata: dict[str, Any] | None = None
    country: CountryEnum | None = None
    language: LanguageEnum | None = None
    tracked_page_url: str | None = None


class CompetitorAnalysisCRUDResponse(BaseModel):
    """Schema for CRUD competitor analysis response - for get_competitors_by_document."""

    display: bool
    section_text: str | None = None
    competitors: list[Competitor] = []

    model_config = {"from_attributes": True}