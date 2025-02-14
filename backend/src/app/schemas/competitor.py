from datetime import datetime
from typing import Dict, Any, Optional

from pydantic import BaseModel, Field, HttpUrl


class CompetitorPageBase(BaseModel):
    """Base schema for competitor pages."""
    url: HttpUrl
    domain: str
    is_active: bool = True
    metadata: Optional[Dict[str, Any]] = None


class CompetitorPageCreate(CompetitorPageBase):
    """Schema for creating a competitor page."""
    pass


class CompetitorPageUpdate(BaseModel):
    """Schema for updating a competitor page."""
    url: Optional[HttpUrl] = None
    domain: Optional[str] = None
    is_active: Optional[bool] = None
    metadata: Optional[Dict[str, Any]] = None


class CompetitorPageOut(CompetitorPageBase):
    """Schema for reading a competitor page."""
    id: int

    class Config:
        """Pydantic config."""
        from_attributes = True 