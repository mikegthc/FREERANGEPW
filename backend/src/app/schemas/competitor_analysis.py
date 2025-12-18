from typing import Annotated, Any

from pydantic import BaseModel, Field, field_validator

from src.app.core.schemas import ErrorMixin, HeadingItem
from src.app.core.utils.text import normalize_text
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


class CompetitorAnalysisCreate(CompetitorAnalysisBase):
    """Schema for creating a competitor analysis."""

    title: str = Field(..., min_length=1, max_length=255)
    status: str = "draft"
    focus_keyword: Annotated[str, Field(min_length=1, max_length=100)]
    analysis_metadata: dict[str, Any] = Field(default_factory=dict)
    country: CountryEnum
    language: LanguageEnum

    model_config = {"extra": "allow"}

    @field_validator("focus_keyword", mode="before")
    @classmethod
    def normalize_focus_keyword_field(cls, v: Any) -> str:
        if v is None:
            raise ValueError("focus_keyword is required")

        if not isinstance(v, str):
            v = str(v)

        v = v.strip()
        if not v:
            raise ValueError("focus_keyword cannot be empty")

        return normalize_text(v)


class CompetitorAnalysisUpdate(CompetitorAnalysisBase):
    """Schema for updating a competitor analysis."""

    ...


class CompetitorAnalysisResponse(DocumentResponseBase):
    """Schema for competitor analysis response - for Document API."""

    # CompetitorAnalysis-specific fields
    analysis_metadata: dict[str, Any] | None = None


class CompetitorAnalysisInBrief(BaseModel):
    """Schema for competitor analysis when used within brief context - for get_competitors_by_document."""

    display: bool
    section_text: str | None = None
    competitors: list[Competitor] = []

    model_config = {"from_attributes": True}
