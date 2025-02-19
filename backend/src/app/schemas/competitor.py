from datetime import datetime
from typing import Dict, Any, Optional, List

from pydantic import BaseModel, Field, HttpUrl


class CompetitorPageBase(BaseModel):
    """Base schema for competitor pages."""
    url: HttpUrl
    domain: str
    is_active: bool = True
    page_metadata: Optional[Dict[str, Any]] = None


class CompetitorPageCreate(CompetitorPageBase):
    """Schema for creating a competitor page."""
    pass


class CompetitorPageUpdate(BaseModel):
    """Schema for updating a competitor page."""
    url: Optional[HttpUrl] = None
    domain: Optional[str] = None
    is_active: Optional[bool] = None
    page_metadata: Optional[Dict[str, Any]] = None


class CompetitorPageOut(CompetitorPageBase):
    """Schema for returning a competitor page."""
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        """Pydantic config."""
        from_attributes = True


class BriefCompetitorBase(BaseModel):
    """Base schema for brief competitors."""
    is_primary: bool = False
    source: str = Field(default="manual", pattern="^(serp|manual|suggested)$")
    latest_rank: Optional[int] = None
    competitor_metadata: Optional[Dict[str, Any]] = None


class BriefCompetitorCreate(BriefCompetitorBase):
    """Schema for creating a brief competitor."""
    brief_id: int
    competitor_page_id: int


class BriefCompetitorUpdate(BaseModel):
    """Schema for updating a brief competitor."""
    is_primary: Optional[bool] = None
    source: Optional[str] = Field(None, pattern="^(serp|manual|suggested)$")
    latest_rank: Optional[int] = None
    competitor_metadata: Optional[Dict[str, Any]] = None


class BriefCompetitorOut(BriefCompetitorBase):
    """Schema for returning a brief competitor."""
    id: int
    brief_id: int
    competitor_page_id: int
    first_seen: datetime
    last_seen: datetime
    latest_serp_check: Optional[datetime] = None
    competitor_page: CompetitorPageOut

    class Config:
        """Pydantic config."""
        from_attributes = True


class BriefCompetitorListResponse(BaseModel):
    """Schema for returning a list of brief competitors."""
    total: int
    items: List[BriefCompetitorOut]

    class Config:
        """Pydantic config."""
        from_attributes = True 