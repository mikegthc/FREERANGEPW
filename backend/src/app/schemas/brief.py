from datetime import datetime
from typing import List, Optional, Dict, Any

from pydantic import BaseModel, Field

from src.app.schemas.base import BaseSchema
from src.app.models.enums import CountryEnum, LanguageEnum


# Base Schemas
class BriefSectionBase(BaseModel):
    """Base schema for brief sections."""
    name: str = Field(..., min_length=1, max_length=100)
    content: str = Field(..., min_length=1)
    display: bool = Field(default=True)


class BriefBase(BaseModel):
    """Base schema for brief."""
    title: str = Field(..., min_length=1, max_length=255)
    project_id: int
    description: str | None = None
    status: str = "draft"
    priority: int | None = None
    assigned_to_id: int | None = None
    focus_keyword: str | None = None
    country: CountryEnum
    language: LanguageEnum
    brief_metadata: Dict[str, Any] | None = None
    due_date: datetime | None = None
    is_deleted: bool = False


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


class BriefUpdate(BriefBase):
    """Schema for updating a brief."""
    title: Optional[str] = None
    project_id: Optional[int] = None


# Read Schemas
class BriefSectionRead(BriefSectionBase, BaseSchema):
    """Schema for reading a brief section."""
    id: int
    brief_id: int


class BriefOut(BriefBase, BaseSchema):
    """Schema for reading a brief."""
    id: int
    sections: List[BriefSectionRead]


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


class BriefResponse(BaseModel):
    """Schema for brief response."""
    id: int
    project_id: int
    title: str
    description: str | None = None
    status: str = "draft"
    priority: int | None = None
    assigned_to_id: int | None = None
    focus_keyword: str | None = None
    country: CountryEnum
    language: LanguageEnum
    brief_metadata: Dict[str, Any] | None = None
    due_date: datetime | None = None
    is_deleted: bool = False
    created_at: datetime
    updated_at: datetime
    created_by_id: int
    updated_by_id: int | None = None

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