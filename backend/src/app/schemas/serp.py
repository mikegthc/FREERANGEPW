from datetime import datetime
from typing import Dict, List, Optional, Any

from pydantic import BaseModel, Field, field_validator


# Base Schemas
class SerpEntryBase(BaseModel):
    """Base schema for SERP entries."""
    rank: int = Field(..., ge=1)
    url: str = Field(..., min_length=1, max_length=2048)
    domain: str = Field(..., min_length=1, max_length=255)
    snippet: Optional[str] = Field(None, min_length=1)


class SerpQueryBase(BaseModel):
    """Base schema for SERP query."""
    query: str = Field(..., min_length=1, max_length=255)
    brief_id: int
    location: str = Field(..., min_length=1, max_length=255)  # e.g., "US", "UK", etc.
    language: str = Field(..., min_length=2, max_length=5)  # e.g., "en", "fr", etc.
    device: str = Field(..., min_length=1, max_length=50)  # e.g., "desktop", "mobile", etc.


# Create Schemas
class SerpEntryCreate(SerpEntryBase):
    """Schema for creating a SERP entry."""
    serp_query_id: int


class SerpQueryCreate(SerpQueryBase):
    """Schema for creating a SERP query."""
    pass


# Update Schemas
class SerpEntryUpdate(BaseModel):
    """Schema for updating a SERP entry."""
    rank: Optional[int] = Field(None, ge=1)
    url: Optional[str] = Field(None, min_length=1, max_length=2048)
    domain: Optional[str] = Field(None, min_length=1, max_length=255)
    snippet: Optional[str] = Field(None, min_length=1)


class SerpQueryUpdate(SerpQueryBase):
    """Schema for updating a SERP query."""
    pass


# Response Schemas
class SerpEntryResponse(BaseModel):
    """Schema for SERP entry responses."""
    id: int
    serp_query_id: int
    competitor_page_id: Optional[int] = None
    rank: int = Field(..., ge=1)
    url: str = Field(..., min_length=1, max_length=2048)
    domain: str = Field(..., min_length=1, max_length=255)
    snippet: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        """Pydantic config."""
        from_attributes = True
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class SerpQueryResponse(SerpQueryBase):
    """Schema for SERP query responses."""
    id: int
    created_at: datetime
    updated_at: datetime
    serp_entries: List[SerpEntryResponse] = []

    class Config:
        """Pydantic config."""
        from_attributes = True
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


# List Response Schemas
class SerpEntryListResponse(BaseModel):
    """Schema for list of SERP entries response."""
    items: List[SerpEntryResponse]
    total: int
    page: int
    size: int
    pages: int

    class Config:
        """Pydantic config."""
        from_attributes = True


class SerpQueryListResponse(BaseModel):
    """Schema for list of SERP queries response."""
    items: List[SerpQueryResponse]
    total: int
    page: int
    size: int
    pages: int

    class Config:
        """Pydantic config."""
        from_attributes = True


# Additional Response Schemas
class SerpHistoricalDataResponse(BaseModel):
    """Schema for historical SERP data."""
    query: str
    timeframe: str
    data_points: List[Dict[str, Any]]
    trends: Dict[str, Any]
    competitor_analysis: Dict[str, Any]

    class Config:
        """Pydantic config."""
        from_attributes = True


class SerpCompetitorAnalysisResponse(BaseModel):
    """Schema for competitor SERP analysis."""
    domain: str
    total_rankings: int
    average_position: float
    visibility_score: float
    ranking_distribution: Dict[str, int]
    trending_keywords: List[Dict[str, Any]]

    class Config:
        """Pydantic config."""
        from_attributes = True


class SerpQueryInDB(SerpQueryBase):
    id: int

    class Config:
        orm_mode = True