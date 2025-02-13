from datetime import datetime
from typing import Dict, Any, Optional

from pydantic import BaseModel, Field


class CompetitorPageBase(BaseModel):
    """Base schema for competitor pages."""
    url: str = Field(..., min_length=1, max_length=2048)
    domain: str = Field(..., min_length=1, max_length=255)
    is_active: bool = Field(default=True)
    page_metadata: Optional[Dict[str, Any]] = Field(default=None, alias="metadata")


class CompetitorPageCreate(CompetitorPageBase):
    """Schema for creating a competitor page."""
    pass


class CompetitorPageUpdate(BaseModel):
    """Schema for updating a competitor page."""
    url: Optional[str] = Field(None, min_length=1, max_length=2048)
    domain: Optional[str] = Field(None, min_length=1, max_length=255)
    is_active: Optional[bool] = None
    page_metadata: Optional[Dict[str, Any]] = Field(None, alias="metadata")


class CompetitorPageOut(CompetitorPageBase):
    """Schema for competitor page responses."""
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        """Pydantic config."""
        from_attributes = True
        populate_by_name = True 