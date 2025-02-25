from datetime import datetime
from typing import List, Optional, Dict, Any, Union

from pydantic import BaseModel, Field, field_validator

from src.app.schemas.base import BaseSchema
from src.app.models.enums import CountryEnum, LanguageEnum
from src.app.schemas.seo import BriefBase, BriefCreateAPI as BriefCreateBase


# Base Schemas
class BriefSectionBase(BaseModel):
    """Base schema for brief sections."""
    name: str = Field(..., min_length=1, max_length=100)
    content: str = Field(..., min_length=1)
    display: bool = Field(default=True)


# Create Schemas
class BriefSectionCreate(BriefSectionBase):
    """Schema for creating a brief section."""
    brief_id: int


class BriefCreate(BriefBase):
    """Schema for creating a new brief."""
    created_by_id: int


# Update Schemas
class BriefSectionUpdate(BaseModel):
    """Schema for updating a brief section."""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    content: Optional[str] = Field(None, min_length=1)
    display: Optional[bool] = None


class BriefUpdate(BaseModel):
    """Schema for updating an existing brief."""
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[int] = None
    due_date: Optional[datetime] = None
    focus_keyword: Optional[str] = None
    brief_metadata: Optional[Dict[str, Any]] = None
    assigned_to_id: Optional[int] = None
    country: Optional[Union[str, CountryEnum]] = None
    language: Optional[Union[str, LanguageEnum]] = None
    url: Optional[str] = None

    @field_validator('focus_keyword')
    @classmethod
    def keyword_not_empty(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not v:
            raise ValueError('focus_keyword cannot be empty')
        return v.strip() if v else None

    @field_validator('priority')
    @classmethod
    def validate_priority(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and not (1 <= v <= 5):
            raise ValueError('priority must be between 1 and 5')
        return v

    model_config = {


        "from_attributes": True


    }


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

    model_config = {


        "from_attributes": True


    }


class BriefResponse(BaseModel):
    """Schema for brief response."""
    id: int
    project_id: int
    title: str
    description: str | None = None
    status: str = "draft"  # draft, in_progress, processing, completed, completed_with_warnings, failed, archived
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
    created_by_name: str | None = None
    tracked_page_url: str | None = None

    model_config = {


        "from_attributes": True


    }


# List Response Schemas
class BriefListResponse(BaseModel):
    """Schema for list of briefs response."""
    items: List[BriefResponse]
    total: int
    page: int
    size: int
    pages: int

    model_config = {


        "from_attributes": True


    }


class BriefSectionListResponse(BaseModel):
    """Schema for list of brief sections response."""
    items: List[BriefSectionResponse]
    total: int
    page: int
    size: int
    pages: int

    model_config = {


        "from_attributes": True


    }


class BriefInDB(BriefBase):
    """Schema for brief data from database."""
    id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    created_by_id: int
    updated_by_id: Optional[int] = None
    is_deleted: bool = False

    model_config = {


        "from_attributes": True


    }