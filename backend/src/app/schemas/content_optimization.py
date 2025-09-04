from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel

from src.app.core.schemas import PositionSchema
from src.app.models.enums import CountryEnum, LanguageEnum, RewriteOperation
from src.app.schemas.validators import clean_html


# Base Schemas
class ContentOptimizationBase(BaseModel):
    """Base schema for brief sections."""

    brief_id: int | None = None
    tenant_id: int | None = None
    page_snapshot_id: int | None = None
    status: str | None = None
    created_by_id: int | None = None
    updated_by_id: int | None = None

    model_config = {"from_attributes": True}


class ContentOptimizationCreate(ContentOptimizationBase):
    """Schema for creating a content optimization."""

    brief_id: int

    model_config = {"extra": "allow"}


class ContentOptimizationUpdate(ContentOptimizationBase):
    """Schema for updating a content optimization."""

    ...


class ContentOptimizationResponse(BaseModel):
    """Schema for content optimization response."""

    id: int
    brief_id: int | None = None
    tenant_id: int
    page_snapshot_id: int | None = None
    title: str
    description: str | None = None
    status: str = "draft"  # draft, in_progress, processing, completed, completed_with_warnings, failed, archived
    focus_keyword: str | None = None
    country: CountryEnum
    language: LanguageEnum

    created_at: datetime
    updated_at: datetime
    created_by_id: int
    updated_by_id: int | None = None
    created_by_name: str | None = None
    tracked_page_url: str | None = None

    model_config = {"from_attributes": True}


class ContentOptimizationInDB(ContentOptimizationBase):
    """Schema for brief data from database."""

    id: int
    created_at: datetime
    updated_at: datetime | None = None
    created_by_id: int
    updated_by_id: int | None = None
    is_deleted: bool = False

    model_config = {"from_attributes": True}


# List Response Schemas
class ContentOptimizationListResponse(BaseModel):
    """Schema for list of briefs response."""

    items: list[ContentOptimizationResponse]
    skip: int
    limit: int
    total: int

    model_config = {"from_attributes": True}


class PageContentBase(BaseModel):
    """Base schema for page content."""

    position: str | None = None
    type: str | None = None
    level: int | None = None
    content: Annotated[str | None, AfterValidator(clean_html)] = None


class PageContentUpdate(PositionSchema, PageContentBase):
    """Schema for updating page content."""

    position: str | None = None
    type: str | None = None
    level: int | None = None
    content: Annotated[str | None, AfterValidator(clean_html)] = None


class PageContentCreate(PositionSchema, PageContentBase):
    """Schema for updating page content."""

    content_optimization_id: int | None = None
    position: str | None = None
    type: str
    level: int | None = None
    content: Annotated[str, AfterValidator(clean_html)]

    model_config = {"extra": "allow"}


class PageContentResponse(PageContentBase):
    """Schema for page content."""

    id: int
    position: str
    type: str
    level: int | None = None
    content: Annotated[str, AfterValidator(clean_html)]
    target_type: str | None = None
    target_id: int | None = None
    created_at: datetime
    updated_at: datetime | None = None


class PageMetadataBase(BaseModel):
    title: str | None = None
    description: str | None = None

    model_config = {"from_attributes": True}


class PageMetadataUpdate(PageMetadataBase):
    """Schema for updating page metadata."""

    ...


class PageMetadataResponse(PageMetadataBase):
    """Schema for page metadata response."""

    title: str
    description: str

    model_config = {"from_attributes": True}


class RewriteRequest(BaseModel):
    selection: str
    operation: RewriteOperation
    keywords: list[str] | None = None
    prompt: str | None = None
    response_id: str | None = None
