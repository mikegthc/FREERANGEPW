from datetime import datetime
from typing import Dict, List, Optional, Any

from pydantic import BaseModel, Field, field_validator


# Base Schemas
class SerpEntryBase(BaseModel):
    """Base schema for SERP entries."""
    rank: int = Field(..., ge=1)
    url: str = Field(..., min_length=1, max_length=2048)
    domain: str = Field(..., min_length=1, max_length=255)
    snippet: str = Field(..., min_length=1)


class SerpQueryBase(BaseModel):
    """Base schema for SERP queries."""
    project_id: int
    search_engine: str = Field(..., min_length=1, max_length=50)
    query: str = Field(..., min_length=1, max_length=500)
    location: str = Field(..., min_length=1, max_length=100)
    competitor_count: int = Field(..., ge=0)
    scraped_at: datetime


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


class SerpQueryUpdate(BaseModel):
    """Schema for updating a SERP query."""
    search_engine: Optional[str] = Field(None, min_length=1, max_length=50)
    query: Optional[str] = Field(None, min_length=1, max_length=500)
    location: Optional[str] = Field(None, min_length=1, max_length=100)
    competitor_count: Optional[int] = Field(None, ge=0)


# Response Schemas
class SerpEntryResponse(SerpEntryBase):
    """Schema for SERP entry responses."""
    id: int
    serp_query_id: int
    created_at: datetime
    updated_at: datetime
    created_by_id: Optional[int]
    updated_by_id: Optional[int]

    class Config:
        """Pydantic config."""
        from_attributes = True


class SerpQueryResponse(SerpQueryBase):
    """Schema for SERP query responses."""
    id: int
    created_at: datetime
    updated_at: datetime
    created_by_id: Optional[int]
    updated_by_id: Optional[int]
    entries: List[SerpEntryResponse] = []

    class Config:
        """Pydantic config."""
        from_attributes = True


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