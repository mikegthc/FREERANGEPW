from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, Field, HttpUrl, conlist, field_validator

from src.app.core.utils.text import normalize_text

from ..core.schemas import AuditableSchema
from ..models.enums import (
    CountryEnum,
    LanguageEnum,
    PageStatus,
    PageType,
    SpendingOperation,
)
from .validators import clean_html


# Base schemas (for creating/updating)
class TenantBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: str | None = None


class TenantBalanceBase(BaseModel):

    total_quota: Decimal = Field(..., gt=0)
    monthly_quota: Decimal = Field(..., gt=0)


class TenantSpendingEventBase(BaseModel):
    """Shared fields for tenant spending events."""

    tenant_id: int
    user_id: int | None = None
    document_id: int | None = None
    operation: SpendingOperation
    amount: Decimal = Field(..., gt=0)  # positive charge


class TrackedPageBase(BaseModel):
    """Base schema for tracked page data."""

    main_url: HttpUrl
    language: LanguageEnum
    status: PageStatus = PageStatus.DRAFT
    page_type: PageType = PageType.LANDING
    kpi_data: dict | None = None
    brief_id: int | None = None


class BriefBase(BaseModel):
    """Base schema for brief data."""

    tenant_id: int | None = None
    project_id: int | None = None
    title: str | None = None
    description: str | None = None
    status: str | None = None
    priority: Annotated[int, Field(strict=True, ge=0, le=5)] | None = None
    due_date: datetime | None = None
    focus_keyword: Annotated[str, Field(min_length=1, max_length=100)] | None = None
    analysis_metadata: dict[str, Any] | None = None
    assigned_to_id: int | None = None
    country: CountryEnum | None = None
    language: LanguageEnum | None = None
    url: HttpUrl | None = None
    display: bool | None = None

    model_config = {"from_attributes": True}


# Create schemas
class TenantCreate(TenantBase):
    """Schema for creating a tenant through the API."""

    pass


class TenantCreateDB(TenantBase):
    """Schema for creating a tenant in the database."""

    created_by_id: int


class TenantBalanceCreateDB(TenantBalanceBase):
    """Schema for creating/upserting a tenant balance in the database."""

    tenant_id: int


class TenantSpendingEventCreateDB(TenantSpendingEventBase):
    """Schema for creating a spending event in the database."""

    pass


class TrackedPageCreate(TrackedPageBase):
    """Schema for creating a new tracked page."""

    pass


class BriefCreateAPI(BriefBase):
    """Schema for creating a new brief through the API."""

    title: str = Field(..., min_length=1, max_length=255)
    status: str = "initialized"
    focus_keyword: Annotated[str, Field(min_length=1, max_length=100)]
    brief_metadata: dict[str, Any] = Field(default_factory=dict)
    country: CountryEnum
    language: LanguageEnum
    url: HttpUrl
    display: bool = True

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


class BriefCreateDB(BriefBase):
    """Schema for creating a brief in the database."""

    created_by_id: int


# Update schemas
class TenantUpdate(TenantBase):
    pass


class TenantBalanceUpdate(TenantBalanceBase):
    """Schema for updating a tenant balance in the database."""

    pass


class TenantSpendingEventUpdate(BaseModel):
    """Intentionally empty.

    Tenant spending events are append-only and cannot be updated. This exists only to satisfy the BaseCRUD generic.
    """

    model_config = {"extra": "forbid"}


class TrackedPageUpdate(BaseModel):
    """Schema for updating an existing tracked page."""

    main_url: HttpUrl | None = None
    language: LanguageEnum | None = None
    status: PageStatus | None = None
    page_type: PageType | None = None
    kpi_data: dict | None = None
    brief_id: int | None = None


class BriefUpdate(BriefBase):
    """Schema for updating an existing brief."""

    ...


# Response schemas
class TenantInDB(TenantBase):
    id: int
    created_at: datetime
    updated_at: datetime | None = None
    created_by_id: int
    updated_by_id: int | None = None
    is_deleted: bool = False

    model_config = {"from_attributes": True}


class TenantBalanceInDB(TenantBalanceBase):
    """Schema for reading tenant balance from the database."""

    id: int
    tenant_id: int
    created_at: datetime
    updated_at: datetime | None = None
    is_deleted: bool = False

    model_config = {"from_attributes": True}


class TenantSpendingEventInDB(TenantSpendingEventBase):
    """Schema for reading spending events from the database."""

    id: int
    created_at: datetime
    updated_at: datetime | None = None
    is_deleted: bool = False

    model_config = {"from_attributes": True}


class TrackedPageInDB(TrackedPageBase, AuditableSchema):
    """Schema for tracked page data from database."""

    id: int
    created_at: datetime
    updated_at: datetime | None = None
    created_by_id: int
    updated_by_id: int | None = None
    is_deleted: bool = False

    model_config = {"from_attributes": True}


class BriefInDB(BriefBase, AuditableSchema):
    """Schema for brief data from database."""

    id: int
    tenant_id: int
    created_at: datetime
    updated_at: datetime | None = None
    created_by_id: int
    updated_by_id: int | None = None
    is_deleted: bool = False
    created_by_name: str | None = None
    tracked_page_url: str | None = None

    model_config = {"from_attributes": True}

    @field_validator("analysis_metadata", mode="before")
    @classmethod
    def _none_to_empty_dict(cls, v: dict | None) -> dict:
        """Convert None to an empty dictionary."""
        return v if v is not None else {}


# Extended response schemas with relationships
class BriefWithPage(BriefInDB):
    """Schema for brief data with related tracked page."""

    tracked_pages: list[TrackedPageInDB] = []


class TrackedPageWithBriefs(TrackedPageInDB):
    """Schema for tracked page data with related briefs."""

    briefs: list[BriefInDB] = []


class TenantWithBriefs(TenantInDB):
    """Schema for tenant data with related briefs."""

    briefs: list[BriefInDB] = []


class CountryCode(str, Enum):
    """ISO 3166-1 alpha-2 country codes."""

    # ... existing code ...


class BriefSectionBase(BaseModel):
    """Base schema for brief sections."""

    section_text: Annotated[str, AfterValidator(clean_html)] = ""
    display: bool = True


class BriefOverview(BriefSectionBase):
    """Overview section of a brief."""

    title: str
    description: str | None = None
    status: str
    priority: int | None = None
    focus_keyword: str
    country: str
    language: str
    ranking: int = 0  # Default to 0 if no ranking data is available
    url: str | None = None
    brief_metadata: dict[str, Any] = Field(default_factory=dict)


class BriefPerformance(BriefSectionBase):
    """Performance metrics for a brief."""

    metrics: list[dict[str, Any]] = Field(default_factory=list)
    insights: str = ""
    ai_insights: str | None = None


class KeywordScoringPreviewRequest(BaseModel):
    weights: conlist(float, min_length=5, max_length=5)  # type: ignore


class BriefKeywordAnalysis(BriefSectionBase):
    """Keyword analysis data for a brief."""

    keyword_number_1: bool = False
    keyword_suggestions: dict[str, Any] = Field(default_factory=lambda: {"competitors": [], "data": []})
    keyword_placement_suggestions: list[dict[str, Any]] = Field(default_factory=list)


class BriefCompetitorAnalysis(BriefSectionBase):
    """Competitor analysis data for a brief."""

    competitors: list[dict[str, Any]] = Field(default_factory=list)
    average_word_count: int | None = None
    common_topics: list[str] = Field(default_factory=list)
    domestic_is_first: bool = False


class BriefSEOStructure(BriefSectionBase):
    """SEO structure recommendations for a brief."""

    headlines: list[dict[str, Any]] = Field(default_factory=list)
    social: dict[str, str] = Field(
        default_factory=lambda: {
            "og_title": "",
            "og_description": "",
            "og_type": "",
            "og_image": "",
            "og_url": "",
            "og_site_name": "",
        }
    )
    indexability: dict[str, Any] = Field(
        default_factory=lambda: {
            "canonical_url": "",
            "robots_txt": "",
            "robots_meta_tag": "",
            "x_robots_tag": "",
            "sitemaps": [],
        }
    )
    meta: dict[str, str] = Field(default_factory=lambda: {"title": "", "description": ""})
    cta: int = 0
    images: list[dict[str, Any]] = Field(default_factory=list)
    infographics: list[dict[str, Any]] = Field(default_factory=list)
    external_links: list[dict[str, Any]] = Field(default_factory=list)
    internal_links: list[dict[str, Any]] = Field(default_factory=list)
    links: list[dict[str, Any]] = Field(default_factory=list)


class BriefContentAnalysis(BriefSectionBase):
    """Content analysis data for a brief."""

    readability_score: float | None = None
    content_gaps: list[str] = Field(default_factory=list)
    improvement_suggestions: list[str] = Field(default_factory=list)
    word_count: int | None = None


class SectionTextUpdate(BaseModel):
    """Schema for updating section text."""

    text: Annotated[str, AfterValidator(clean_html)]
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
