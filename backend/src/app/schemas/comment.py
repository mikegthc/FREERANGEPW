from datetime import datetime
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field

from ..core.schemas import AuditableSchema


class CommentTargetType(str, Enum):
    """Enum for comment target types."""
    BRIEF = "brief"
    SECTION = "section"
    TRACKED_PAGE = "tracked_page"


# Base Schema
class CommentBase(BaseModel):
    """Base schema for comment data."""
    text: str = Field(..., min_length=1)
    brief_id: Optional[int] = None
    section_id: Optional[int] = None
    tracked_page_id: Optional[int] = None
    user_id: int


# Create Schema
class CommentCreate(CommentBase):
    """Schema for creating a new comment."""
    pass


# Update Schema
class CommentUpdate(BaseModel):
    """Schema for updating an existing comment."""
    text: Optional[str] = Field(None, min_length=1)


# Response Schema
class CommentResponse(CommentBase):
    """Schema for comment responses."""
    id: int
    user_id: int
    created_at: datetime
    updated_at: datetime
    created_by_id: Optional[int]
    updated_by_id: Optional[int]

    # Include user info
    user_name: Optional[str] = None
    user_email: Optional[str] = None

    class Config:
        """Pydantic config."""
        from_attributes = True


# List Response Schema
class CommentListResponse(BaseModel):
    """Schema for list of comments response."""
    items: List[CommentResponse]
    total: int
    page: int
    size: int
    pages: int

    class Config:
        """Pydantic config."""
        from_attributes = True


# Target-specific Response Schemas
class BriefWithCommentsResponse(BaseModel):
    """Schema for brief with its comments."""
    id: int
    title: str
    comments: List[CommentResponse]

    class Config:
        """Pydantic config."""
        from_attributes = True


class BriefSectionWithCommentsResponse(BaseModel):
    """Schema for brief section with its comments."""
    id: int
    name: str
    comments: List[CommentResponse]

    class Config:
        """Pydantic config."""
        from_attributes = True


class TrackedPageWithCommentsResponse(BaseModel):
    """Schema for tracked page with its comments."""
    id: int
    main_url: str
    comments: List[CommentResponse]

    class Config:
        """Pydantic config."""
        from_attributes = True


class CommentInDB(CommentBase, AuditableSchema):
    """Schema for comment data from database."""
    pass 