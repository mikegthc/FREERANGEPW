from typing import Any

from pydantic import BaseModel, Field

from src.app.core.schemas import ErrorMixin


class HeadingItem(BaseModel):
    """Schema for a heading item in the heading structure."""

    level: int
    text: str
    position: int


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


class CompetitorAnalysisResponse(BaseModel):
    """Response schema for competitor analysis endpoint."""

    display: bool
    section_text: str
    competitors: list[Competitor] = Field(default_factory=list)
