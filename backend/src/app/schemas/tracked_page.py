"""TrackedPage schemas."""
from typing import Optional, Dict, Any
from enum import Enum
from pydantic import BaseModel, Field
from datetime import datetime

from src.app.models.enums import PageType, PageStatus, LanguageEnum
from src.app.schemas.base import BaseSchema


class TrackedPageBase(BaseModel):
    """Base schema for tracked page."""
    tenant_id: int
    main_url: str = Field(..., min_length=1, max_length=255)
    language: str | LanguageEnum
    page_type: str | PageType
    status: str | PageStatus = PageStatus.ACTIVE
    kpi_data: Optional[Dict] = None
    brief_id: Optional[int] = None
    title: Optional[str] = None
    description: Optional[str] = None

    @property
    def language_value(self) -> str:
        if isinstance(self.language, str):
            return self.language
        return self.language.value

    @property
    def page_type_value(self) -> str:
        if isinstance(self.page_type, str):
            return self.page_type
        return self.page_type.value

    @property
    def status_value(self) -> str:
        if isinstance(self.status, str):
            return self.status
        return self.status.value


class TrackedPageCreate(TrackedPageBase):
    """Schema for creating a tracked page."""
    pass


class TrackedPageUpdate(TrackedPageBase):
    """Schema for updating a tracked page."""
    tenant_id: Optional[int] = None
    main_url: Optional[str] = None
    language: Optional[LanguageEnum] = None
    page_type: Optional[PageType] = None
    status: Optional[PageStatus] = None
    brief_id: Optional[int] = None


class TrackedPageOut(BaseSchema, TrackedPageBase):
    """Schema for reading a tracked page."""
    id: int
    ai_insights: Optional[Dict[str, Any]] = None


class TrackedPageResponse(TrackedPageOut):
    """Schema for tracked page response."""
    pass


class PageSnapshotBase(BaseModel):
    """Base schema for page snapshot."""
    scraped_at: datetime
    raw_html: str
    page_metadata: Optional[Dict] = None
    content_hash: str


class PageSnapshotCreate(PageSnapshotBase):
    """Schema for creating a page snapshot."""
    pass


class PageSnapshotOut(BaseSchema, PageSnapshotBase):
    """Schema for reading a page snapshot."""
    id: int
    tracked_page_id: int
