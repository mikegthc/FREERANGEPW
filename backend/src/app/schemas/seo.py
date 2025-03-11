from datetime import datetime
from typing import Dict, List, Optional, Any, Union
from enum import Enum
from pydantic import BaseModel, Field, field_validator, HttpUrl

from ..core.schemas import AuditableSchema
from ..models.enums import LanguageEnum, PageStatus, PageType, CountryEnum


# Base schemas (for creating/updating)
class TenantBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None


class TrackedPageBase(BaseModel):
    """Base schema for tracked page data."""
    main_url: HttpUrl
    language: LanguageEnum
    status: PageStatus = PageStatus.DRAFT
    page_type: PageType = PageType.LANDING
    kpi_data: Optional[Dict] = None
    brief_id: Optional[int] = None


class BriefBase(BaseModel):
    """Base schema for brief data."""
    tenant_id: Optional[int] = None
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    status: str = "draft"
    priority: Optional[int] = None
    due_date: Optional[datetime] = None
    focus_keyword: Optional[str] = None
    brief_metadata: Dict[str, Any] = Field(default_factory=dict)
    assigned_to_id: Optional[int] = None
    country: Union[str, CountryEnum]
    language: Union[str, LanguageEnum]
    url: Optional[str] = None

    @field_validator('focus_keyword')
    @classmethod
    def keyword_not_empty(cls, v: str) -> str:
        if not v:
            raise ValueError('focus_keyword cannot be empty')
        return v.strip()

    @field_validator('country')
    @classmethod
    def validate_country(cls, v: Union[str, CountryEnum]) -> CountryEnum:
        if isinstance(v, str):
            v = v.strip()  # Remove only whitespace, keep case
            if len(v) != 2:
                raise ValueError('country must be a valid ISO 3166-1 alpha-2 code')
            try:
                return CountryEnum(v)
            except ValueError:
                raise ValueError(f'Invalid country code: {v}')
        return v

    @field_validator('language')
    @classmethod
    def validate_language(cls, v: Union[str, LanguageEnum]) -> LanguageEnum:
        if isinstance(v, str):
            v = v.strip().lower()
            if len(v) != 2:
                raise ValueError('language must be a valid ISO 639-1 code')
            try:
                return LanguageEnum(v)
            except ValueError:
                raise ValueError(f'Invalid language code: {v}')
        return v

    @field_validator('priority')
    @classmethod
    def validate_priority(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and not (1 <= v <= 5):
            raise ValueError('priority must be between 1 and 5')
        return v

    model_config = {


        "from_attributes": True


    }


# Create schemas
class TenantCreate(TenantBase):
    """Schema for creating a tenant through the API"""
    pass


class TenantCreateDB(TenantBase):
    """Schema for creating a tenant in the database"""
    created_by_id: int


class TrackedPageCreate(TrackedPageBase):
    """Schema for creating a new tracked page."""
    pass


class BriefCreateAPI(BriefBase):
    """Schema for creating a new brief through the API."""
    pass


class BriefCreateDB(BriefBase):
    """Schema for creating a brief in the database"""
    created_by_id: int


# Update schemas
class TenantUpdate(TenantBase):
    pass


class TrackedPageUpdate(BaseModel):
    """Schema for updating an existing tracked page."""
    main_url: Optional[HttpUrl] = None
    language: Optional[LanguageEnum] = None
    status: Optional[PageStatus] = None
    page_type: Optional[PageType] = None
    kpi_data: Optional[Dict] = None
    brief_id: Optional[int] = None


class BriefUpdate(BaseModel):
    """Schema for updating an existing brief."""
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[int] = None
    due_date: Optional[datetime] = None
    focus_keyword: Optional[str] = None
    brief_metadata: Optional[Dict[str, Any]] = None
    assigned_to_id: Optional[int] = None
    country: Optional[Union[str, CountryEnum]] = None
    language: Optional[Union[str, LanguageEnum]] = None
    url: Optional[str] = None

    @field_validator('focus_keyword')
    @classmethod
    def keyword_not_empty(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not v:
            raise ValueError('focus_keyword cannot be empty')
        return v.strip() if v else None

    @field_validator('priority')
    @classmethod
    def validate_priority(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and not (1 <= v <= 5):
            raise ValueError('priority must be between 1 and 5')
        return v

    model_config = {


        "from_attributes": True


    }


# Response schemas
class TenantInDB(TenantBase):
    id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    created_by_id: int
    updated_by_id: Optional[int] = None
    is_deleted: bool = False

    model_config = {


        "from_attributes": True


    }


class TrackedPageInDB(TrackedPageBase, AuditableSchema):
    """Schema for tracked page data from database."""
    id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    created_by_id: int
    updated_by_id: Optional[int] = None
    is_deleted: bool = False

    model_config = {


        "from_attributes": True


    }


class BriefInDB(BriefBase, AuditableSchema):
    """Schema for brief data from database."""
    id: int
    tenant_id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    created_by_id: int
    updated_by_id: Optional[int] = None
    is_deleted: bool = False
    created_by_name: Optional[str] = None
    tracked_page_url: Optional[str] = None

    model_config = {


        "from_attributes": True


    }


# Extended response schemas with relationships
class BriefWithPage(BriefInDB):
    """Schema for brief data with related tracked page."""
    tracked_pages: List[TrackedPageInDB] = []


class TrackedPageWithBriefs(TrackedPageInDB):
    """Schema for tracked page data with related briefs."""
    briefs: List[BriefInDB] = []


class TenantWithBriefs(TenantInDB):
    """Schema for tenant data with related briefs."""
    briefs: List[BriefInDB] = []


class CountryCode(str, Enum):
    """ISO 3166-1 alpha-2 country codes."""
    # ... existing code ...


class BriefSectionBase(BaseModel):
    """Base schema for brief sections."""
    section_text: str = ""
    display: bool = True


class BriefOverview(BriefSectionBase):
    """Overview section of a brief."""
    title: str
    description: Optional[str] = None
    status: str
    priority: Optional[int] = None
    focus_keyword: str
    country: str
    language: str
    ranking: int = 0  # Default to 0 if no ranking data is available
    url: Optional[str] = None
    brief_metadata: Dict[str, Any] = Field(default_factory=dict)


class BriefPerformance(BriefSectionBase):
    """Performance metrics for a brief."""
    metrics: List[Dict[str, Any]] = Field(default_factory=list)
    insights: str = ""
    ai_insights: Optional[str] = None


class BriefKeywordAnalysis(BriefSectionBase):
    """Keyword analysis data for a brief."""
    keyword_number_1: bool = False
    keyword_suggestions: Dict[str, Any] = Field(default_factory=lambda: {
        "competitors": [],
        "data": []
    })
    keyword_placement_suggestions: List[Dict[str, Any]] = Field(default_factory=list)


class BriefCompetitorAnalysis(BriefSectionBase):
    """Competitor analysis data for a brief."""
    competitors: List[Dict[str, Any]] = Field(default_factory=list)
    average_word_count: Optional[int] = None
    common_topics: List[str] = Field(default_factory=list)
    domestic_is_first: bool = False


class BriefSEOStructure(BriefSectionBase):
    """SEO structure recommendations for a brief."""
    headlines: List[Dict[str, Any]] = Field(default_factory=list)
    social: Dict[str, str] = Field(default_factory=lambda: {
        "og_title": "",
        "og_description": "",
        "og_type": "",
        "og_image": "",
        "og_url": "",
        "og_site_name": ""
    })
    indexability: Dict[str, Any] = Field(default_factory=lambda: {
        "canonical_url": "",
        "robots_txt": "",
        "robots_meta_tag": "",
        "x_robots_tag": "",
        "sitemaps": []
    })
    meta: Dict[str, str] = Field(default_factory=lambda: {
        "title": "",
        "description": ""
    })
    cta: int = 0
    images: List[Dict[str, Any]] = Field(default_factory=list)
    infographics: List[Dict[str, Any]] = Field(default_factory=list)
    external_links: List[Dict[str, Any]] = Field(default_factory=list)
    internal_links: List[Dict[str, Any]] = Field(default_factory=list)
    links: List[Dict[str, Any]] = Field(default_factory=list)


class BriefContentAnalysis(BriefSectionBase):
    """Content analysis data for a brief."""
    readability_score: Optional[float] = None
    content_gaps: List[str] = Field(default_factory=list)
    improvement_suggestions: List[str] = Field(default_factory=list)
    word_count: Optional[int] = None


class SectionTextUpdate(BaseModel):
    """Schema for updating section text."""
    text: str
    section: str


class SectionDisplayUpdate(BaseModel):
    """Schema for updating section display status."""
    status: bool
    section: str


class SectionHeadingUpdate(BaseModel):
    """Schema for updating section heading."""
    heading: str
    section: str


class KeywordPlacementCreate(BaseModel):
    """Schema for creating a keyword placement."""
    heading_id: int
    keyword_data_id: int
    manual: bool = True


class KeywordPlacementResponse(BaseModel):
    """Schema for keyword placement response."""
    placement_id: int
    heading_id: int
    keyword_data_id: int
    manual: bool
    position: int
    date: datetime