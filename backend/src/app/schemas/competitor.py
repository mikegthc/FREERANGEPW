from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, HttpUrl


class CompetitorPageBase(BaseModel):
    """Base schema for competitor pages."""

    url: HttpUrl
    domain: str
    is_active: bool = True
    page_metadata: dict[str, Any] | None = None


class CompetitorPageCreate(CompetitorPageBase):
    """Schema for creating a competitor page."""

    pass


class CompetitorPageUpdate(BaseModel):
    """Schema for updating a competitor page."""

    url: HttpUrl | None = None
    domain: str | None = None
    is_active: bool | None = None
    page_metadata: dict[str, Any] | None = None


class CompetitorPageOut(CompetitorPageBase):
    """Schema for returning a competitor page."""

    id: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class BriefCompetitorBase(BaseModel):
    """Base schema for brief competitors."""

    is_primary: bool = False
    source: str = Field(default="manual", pattern="^(serp|manual|suggested)$")
    latest_rank: int | None = None
    competitor_metadata: dict[str, Any] | None = None


class BriefCompetitorCreate(BriefCompetitorBase):
    """Schema for creating a brief competitor."""

    brief_id: int
    competitor_page_id: int


class BriefCompetitorUpdate(BaseModel):
    """Schema for updating a brief competitor."""

    is_primary: bool | None = None
    source: str | None = Field(default=None, pattern="^(serp|manual|suggested)$")
    latest_rank: int | None = None
    competitor_metadata: dict[str, Any] | None = None


class BriefCompetitorOut(BriefCompetitorBase):
    """Schema for returning a brief competitor."""

    id: int
    brief_id: int
    competitor_page_id: int
    first_seen: datetime
    last_seen: datetime
    latest_serp_check: datetime | None = None
    competitor_page: CompetitorPageOut

    model_config = {"from_attributes": True}


class BriefCompetitorListResponse(BaseModel):
    """Schema for returning a list of brief competitors."""

    total: int
    items: list[BriefCompetitorOut]

    model_config = {"from_attributes": True}
