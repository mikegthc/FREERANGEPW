from datetime import datetime
from typing import Dict, List, Optional, Any

from pydantic import BaseModel, Field, field_validator


# Base Schemas
class SnapshotHeadingBase(BaseModel):
    """Base schema for snapshot headings."""
    level: int = Field(..., ge=1, le=6)  # h1 to h6
    text: str = Field(..., min_length=1)
    position: int = Field(..., ge=0)  # Order in document


class PageSnapshotBase(BaseModel):
    """Base schema for page snapshots."""
    tracked_page_id: Optional[int] = None
    url: str = Field(..., min_length=1, max_length=2048)
    content_hash: str = Field(..., min_length=64, max_length=64)  # SHA-256
    raw_html: Optional[str] = None
    page_metadata: Dict[str, Any] = Field(default_factory=dict)
    scraped_at: datetime


# Create Schemas
class SnapshotHeadingCreate(SnapshotHeadingBase):
    """Schema for creating a snapshot heading."""
    snapshot_id: int


class PageSnapshotCreate(PageSnapshotBase):
    """Schema for creating a page snapshot."""
    tracked_page_id: Optional[int] = None
    raw_html: Optional[str] = None
    page_metadata: Optional[Dict[str, Any]] = None


# Update Schemas
class SnapshotHeadingUpdate(BaseModel):
    """Schema for updating a snapshot heading."""
    level: Optional[int] = Field(None, ge=1, le=6)
    text: Optional[str] = Field(None, min_length=1)
    position: Optional[int] = Field(None, ge=0)


class PageSnapshotUpdate(BaseModel):
    """Schema for updating a page snapshot."""
    tracked_page_id: Optional[int] = None
    url: Optional[str] = Field(None, min_length=1, max_length=2048)
    metadata: Optional[Dict[str, Any]] = None


# Response Schemas
class SnapshotHeadingResponse(SnapshotHeadingBase):
    """Schema for snapshot heading responses."""
    id: int
    snapshot_id: int
    created_at: datetime
    updated_at: datetime
    created_by_id: Optional[int]
    updated_by_id: Optional[int]

    class Config:
        """Pydantic config."""
        from_attributes = True


class PageSnapshotResponse(PageSnapshotBase):
    """Schema for page snapshot responses."""
    id: int
    created_at: datetime
    updated_at: datetime
    created_by_id: Optional[int]
    updated_by_id: Optional[int]
    headings: List[SnapshotHeadingResponse] = []

    class Config:
        """Pydantic config."""
        from_attributes = True


# List Response Schemas
class SnapshotHeadingListResponse(BaseModel):
    """Schema for list of snapshot headings response."""
    items: List[SnapshotHeadingResponse]
    total: int
    page: int
    size: int
    pages: int

    class Config:
        """Pydantic config."""
        from_attributes = True


class PageSnapshotListResponse(BaseModel):
    """Schema for list of page snapshots response."""
    items: List[PageSnapshotResponse]
    total: int
    page: int
    size: int
    pages: int

    class Config:
        """Pydantic config."""
        from_attributes = True


# Additional Response Schemas
class PageSnapshotComparisonResponse(BaseModel):
    """Schema for comparing two snapshots."""
    base_snapshot: PageSnapshotResponse
    compare_snapshot: PageSnapshotResponse
    content_diff: Dict[str, Any]
    metadata_diff: Dict[str, Any]
    heading_changes: Dict[str, Any]

    class Config:
        """Pydantic config."""
        from_attributes = True


class SnapshotDiff(BaseModel):
    """Schema for snapshot comparison results."""
    content_diff: str
    page_metadata_diff: Dict[str, Any]
    heading_changes: List[HeadingChange] 