from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


# Base Schemas
class SerpEntryBase(BaseModel):
    """Base schema for SERP entries."""

    rank: int = Field(..., ge=1)
    url: str = Field(..., min_length=1, max_length=2048)
    domain: str = Field(..., min_length=1, max_length=255)
    snippet: str | None = Field(default=None, min_length=1)


class SerpQueryBase(BaseModel):
    """Base schema for SERP query."""

    query: str = Field(..., min_length=1, max_length=255)
    brief_id: int
    location: str = Field(..., min_length=1, max_length=255)  # e.g., "US", "UK", etc.
    language: str = Field(..., min_length=2, max_length=5)  # e.g., "en", "fr", etc.
    device: str = Field(..., min_length=1, max_length=50)  # e.g., "desktop", "mobile", etc.


# Create Schemas
class SerpEntryCreate(BaseModel):
    """Schema for creating a SERP entry."""

    serp_query_id: int
    competitor_page_id: int | None = None
    rank: int
    url: str
    domain: str
    snippet: str | None = None


class SerpQueryCreate(BaseModel):
    """Schema for creating a SERP query."""

    brief_id: int
    query: str
    location: str
    language: str
    device: str = "desktop"


# Update Schemas
class SerpEntryUpdate(BaseModel):
    """Schema for updating a SERP entry."""

    rank: int | None = Field(default=None, ge=1)
    url: str | None = Field(default=None, min_length=1, max_length=2048)
    domain: str | None = Field(default=None, min_length=1, max_length=255)
    snippet: str | None = Field(default=None, min_length=1)


class SerpQueryUpdate(SerpQueryBase):
    """Schema for updating a SERP query."""

    pass


# Response Schemas
class SerpEntryResponse(BaseModel):
    """Schema for SERP entry responses."""

    id: int
    serp_query_id: int
    competitor_page_id: int | None
    rank: int
    url: str
    domain: str
    snippet: str | None
    created_at: datetime | None = None

    model_config = {"from_attributes": True}


class SerpQueryResponse(BaseModel):
    """Schema for SERP query responses."""

    id: int
    brief_id: int
    query: str
    location: str
    language: str
    device: str
    created_at: str | None = None

    model_config = ConfigDict(from_attributes=True)


# List Response Schemas
class SerpEntryListResponse(BaseModel):
    """Schema for list of SERP entries response."""

    items: list[SerpEntryResponse]
    total: int
    page: int
    size: int
    pages: int

    model_config = ConfigDict(from_attributes=True)


class SerpQueryListResponse(BaseModel):
    """Schema for list of SERP queries response."""

    items: list[SerpQueryResponse]
    total: int
    page: int
    size: int
    pages: int

    model_config = ConfigDict(from_attributes=True)


# Additional Response Schemas
class SerpHistoricalDataResponse(BaseModel):
    """Schema for historical SERP data."""

    query: str
    timeframe: str
    data_points: list[dict[str, Any]]
    trends: dict[str, Any]
    competitor_analysis: dict[str, Any]

    model_config = ConfigDict(from_attributes=True)


class SerpCompetitorAnalysisResponse(BaseModel):
    """Schema for competitor SERP analysis."""

    domain: str
    total_rankings: int
    average_position: float
    visibility_score: float
    ranking_distribution: dict[str, int]
    trending_keywords: list[dict[str, Any]]

    model_config = ConfigDict(from_attributes=True)


class SerpQueryInDB(SerpQueryBase):
    id: int

    model_config = ConfigDict(from_attributes=True)


class SerpSearchStatus(str, Enum):
    """Status of a SERP search operation."""

    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"


class SerpSearchRequest(BaseModel):
    """Request model for SERP search."""

    brief_id: int = Field(..., description="ID of the Brief to search for")


class SerpSearchResponse(BaseModel):
    """Response model for SERP search."""

    job_id: str = Field(..., description="ARQ job ID for tracking")
    message: str = Field(..., description="Status message")
    status: SerpSearchStatus = Field(..., description="Current status of the search")


class CompetitorSnapshotCreate(BaseModel):
    """Create model for competitor snapshot."""

    competitor_page_id: int
    raw_html: str
    markdown_content: str
    content_hash: str
    status: str
    error_message: str | None = None


class CompetitorSnapshotResponse(BaseModel):
    """Response model for competitor snapshot."""

    id: int
    competitor_page_id: int
    scraped_at: str
    raw_html: str
    markdown_content: str
    content_hash: str
    status: str
    error_message: str | None
    created_at: str | None = None

    model_config = ConfigDict(from_attributes=True)
