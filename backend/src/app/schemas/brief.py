from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from src.app.models.enums import CountryEnum, LanguageEnum
from src.app.schemas.base import BaseSchema
from src.app.schemas.seo import BriefBase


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

    name: str | None = Field(None, min_length=1, max_length=100)
    content: str | None = Field(None, min_length=1)
    display: bool | None = None


class BriefUpdate(BaseModel):
    """Schema for updating an existing brief."""

    title: str | None = Field(None, min_length=1, max_length=255)
    description: str | None = None
    status: str | None = None
    priority: int | None = None
    due_date: datetime | None = None
    focus_keyword: str | None = None
    brief_metadata: dict[str, Any] | None = None
    assigned_to_id: int | None = None
    country: str | CountryEnum | None = None
    language: str | LanguageEnum | None = None
    url: str | None = None

    @field_validator("focus_keyword")
    @classmethod
    def keyword_not_empty(cls, v: str | None) -> str | None:
        if v is not None and not v:
            raise ValueError("focus_keyword cannot be empty")
        return v.strip() if v else None

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v: int | None) -> int | None:
        if v is not None and not (1 <= v <= 5):
            raise ValueError("priority must be between 1 and 5")
        return v

    model_config = {"from_attributes": True}


# Read Schemas
class BriefSectionRead(BriefSectionBase, BaseSchema):
    """Schema for reading a brief section."""

    id: int
    brief_id: int


class BriefOut(BriefBase, BaseSchema):
    """Schema for reading a brief."""

    id: int
    sections: list[BriefSectionRead]


# Response Schemas
class BriefSectionResponse(BriefSectionBase):
    """Schema for brief section responses."""

    id: int
    brief_id: int
    created_at: datetime
    updated_at: datetime
    created_by_id: int | None
    updated_by_id: int | None

    model_config = {"from_attributes": True}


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
    brief_metadata: dict[str, Any] | None = None
    due_date: datetime | None = None
    is_deleted: bool = False
    created_at: datetime
    updated_at: datetime
    created_by_id: int
    updated_by_id: int | None = None
    created_by_name: str | None = None
    tracked_page_url: str | None = None

    model_config = {"from_attributes": True}


# List Response Schemas
class BriefListResponse(BaseModel):
    """Schema for list of briefs response."""

    items: list[BriefResponse]
    total: int
    page: int
    size: int
    pages: int

    model_config = {"from_attributes": True}


class BriefSectionListResponse(BaseModel):
    """Schema for list of brief sections response."""

    items: list[BriefSectionResponse]
    total: int
    page: int
    size: int
    pages: int

    model_config = {"from_attributes": True}


class BriefInDB(BriefBase):
    """Schema for brief data from database."""

    id: int
    created_at: datetime
    updated_at: datetime | None = None
    created_by_id: int
    updated_by_id: int | None = None
    is_deleted: bool = False

    model_config = {"from_attributes": True}
