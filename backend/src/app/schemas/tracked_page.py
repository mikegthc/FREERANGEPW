"""TrackedPage schemas."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from src.app.models.enums import LanguageEnum, PageStatus, PageType
from src.app.schemas.base import BaseSchema


class TrackedPageBase(BaseModel):
    """Base schema for tracked page."""

    tenant_id: int
    main_url: str = Field(..., min_length=1, max_length=255)
    language: str | LanguageEnum
    page_type: str | PageType
    status: str | PageStatus = PageStatus.ACTIVE
    kpi_data: dict | None = None
    brief_id: int | None = None
    title: str | None = None
    description: str | None = None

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

    tenant_id: int | None = None
    main_url: str | None = None
    language: LanguageEnum | None = None
    page_type: PageType | None = None
    status: PageStatus | None = None
    brief_id: int | None = None


class TrackedPageOut(BaseSchema, TrackedPageBase):
    """Schema for reading a tracked page."""

    id: int
    ai_insights: dict[str, Any] | None = None


class TrackedPageResponse(TrackedPageOut):
    """Schema for tracked page response."""

    pass


class PageSnapshotBase(BaseModel):
    """Base schema for page snapshot."""

    scraped_at: datetime
    raw_html: str
    page_metadata: dict | None = None
    content_hash: str


class PageSnapshotCreate(PageSnapshotBase):
    """Schema for creating a page snapshot."""

    pass


class PageSnapshotOut(BaseSchema, PageSnapshotBase):
    """Schema for reading a page snapshot."""

    id: int
    tracked_page_id: int
