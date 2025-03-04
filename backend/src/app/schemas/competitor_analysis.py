from typing import List, Dict, Any, Optional, Union
from pydantic import BaseModel, Field


class HeadingItem(BaseModel):
    """Schema for a heading item in the heading structure"""
    level: int
    text: str
    position: int


class Competitor(BaseModel):
    """Schema for competitor data"""
    internal_links: int
    id: Optional[int] = None
    page_type: str
    title: str
    external_links: int
    page_metadata: Dict[str, Any]
    meta_description: str
    key_findings: str
    last_modified: Optional[str] = None  # ISO formatted datetime string
    faqs: str
    faq_count: Optional[int] = 0
    date_created: Optional[str] = None  # ISO formatted datetime string
    cta_position: str
    word_count: int
    name: str
    ranking: int
    images: str
    image_count: Optional[int] = 0
    url: str
    tables: str
    table_count: Optional[int] = 0
    number: int
    position: int
    domestic: bool
    heading_structure: Union[str, List[HeadingItem]]
    # Include ai_insights field to match frontend
    ai_insights: Optional[str] = None


class CompetitorAnalysisResponse(BaseModel):
    """Response schema for competitor analysis endpoint"""
    display: bool
    section_text: str
    competitors: List[Competitor] = Field(default_factory=list) 