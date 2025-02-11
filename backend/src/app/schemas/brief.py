from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


# Base Schemas
class BriefSectionBase(BaseModel):
    """Base schema for brief sections."""
    name: str = Field(..., min_length=1, max_length=100)
    content: str = Field(..., min_length=1)
    display: bool = Field(default=True)


class BriefBase(BaseModel):
    """Base schema for briefs."""
    title: str = Field(..., min_length=1, max_length=255)
    tracked_page_id: int


# Create Schemas
class BriefSectionCreate(BriefSectionBase):
    """Schema for creating a brief section."""
    brief_id: int


class BriefCreate(BriefBase):
    """Schema for creating a brief."""
    pass


# Update Schemas
class BriefSectionUpdate(BaseModel):
    """Schema for updating a brief section."""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    content: Optional[str] = Field(None, min_length=1)
    display: Optional[bool] = None


class BriefUpdate(BaseModel):
    """Schema for updating a brief."""
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    tracked_page_id: Optional[int] = None


# Response Schemas
class BriefSectionResponse(BriefSectionBase):
    """Schema for brief section responses."""
    id: int
    brief_id: int
    created_at: datetime
    updated_at: datetime
    created_by_id: Optional[int]
    updated_by_id: Optional[int]

    class Config:
        """Pydantic config."""
        from_attributes = True


class BriefResponse(BriefBase):
    """Schema for brief responses."""
    id: int
    created_at: datetime
    updated_at: datetime
    created_by_id: Optional[int]
    updated_by_id: Optional[int]
    sections: List[BriefSectionResponse] = []

    class Config:
        """Pydantic config."""
        from_attributes = True


# List Response Schemas
class BriefListResponse(BaseModel):
    """Schema for list of briefs response."""
    items: List[BriefResponse]
    total: int
    page: int
    size: int
    pages: int

    class Config:
        """Pydantic config."""
        from_attributes = True


class BriefSectionListResponse(BaseModel):
    """Schema for list of brief sections response."""
    items: List[BriefSectionResponse]
    total: int
    page: int
    size: int
    pages: int

    class Config:
        """Pydantic config."""
        from_attributes = True 