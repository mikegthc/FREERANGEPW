"""TrackedPage schemas."""
from typing import Optional, Dict
from pydantic import BaseModel, Field

from src.app.models.enums import PageType, PageStatus, LanguageEnum
from src.app.schemas.base import BaseSchema


class TrackedPageBase(BaseModel):
    """Base schema for tracked page."""
    main_url: str = Field(..., min_length=1, max_length=255)
    language: LanguageEnum
    page_type: PageType
    status: PageStatus = PageStatus.ACTIVE
    kpi_data: Optional[Dict] = None
    brief_id: Optional[int] = None


class TrackedPageCreate(TrackedPageBase):
    """Schema for creating a tracked page."""
    pass


class TrackedPageUpdate(TrackedPageBase):
    """Schema for updating a tracked page."""
    main_url: Optional[str] = None
    language: Optional[LanguageEnum] = None
    page_type: Optional[PageType] = None
    status: Optional[PageStatus] = None
    brief_id: Optional[int] = None


class TrackedPageRead(BaseSchema, TrackedPageBase):
    """Schema for reading a tracked page."""
    id: int


class TrackedPageResponse(TrackedPageRead):
    """Schema for tracked page response."""
    pass
