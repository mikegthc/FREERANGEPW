from datetime import datetime
from typing import Dict, List, Optional
from pydantic import BaseModel, Field, HttpUrl

from ..core.schemas import AuditableSchema
from ..models.seo import LanguageEnum, PageStatusEnum, PageTypeEnum


# Base schemas (for creating/updating)
class TenantBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None


class ProjectBase(BaseModel):
    """Base schema for project data."""
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    tenant_id: int


class TrackedPageBase(BaseModel):
    """Base schema for tracked page data."""
    main_url: HttpUrl
    language: LanguageEnum
    status: PageStatusEnum = PageStatusEnum.DRAFT
    page_type: PageTypeEnum = PageTypeEnum.LANDING
    kpi_data: Optional[Dict] = None
    project_id: int


class BriefBase(BaseModel):
    """Base schema for brief data."""
    title: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    status: str = "draft"  # draft, in_progress, completed, archived
    priority: Optional[int] = None  # 1 (highest) to 5 (lowest)
    due_date: Optional[datetime] = None
    brief_metadata: Optional[Dict] = None
    tracked_page_id: int
    assigned_to_id: Optional[int] = None


# Create schemas
class TenantCreate(TenantBase):
    """Schema for creating a tenant through the API"""
    pass


class TenantCreateDB(TenantBase):
    """Schema for creating a tenant in the database"""
    created_by_id: int


class ProjectCreate(ProjectBase):
    """Schema for creating a new project."""
    pass


class ProjectCreateDB(ProjectBase):
    """Schema for creating a project in the database"""
    tenant_id: int
    created_by_id: int


class TrackedPageCreate(TrackedPageBase):
    """Schema for creating a new tracked page."""
    pass


class BriefCreate(BriefBase):
    """Schema for creating a new brief."""
    pass


# Update schemas
class TenantUpdate(TenantBase):
    pass


class ProjectUpdate(BaseModel):
    """Schema for updating an existing project."""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None


class TrackedPageUpdate(BaseModel):
    """Schema for updating an existing tracked page."""
    main_url: Optional[HttpUrl] = None
    language: Optional[LanguageEnum] = None
    status: Optional[PageStatusEnum] = None
    page_type: Optional[PageTypeEnum] = None
    kpi_data: Optional[Dict] = None


class BriefUpdate(BaseModel):
    """Schema for updating an existing brief."""
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[int] = None
    due_date: Optional[datetime] = None
    brief_metadata: Optional[Dict] = None
    assigned_to_id: Optional[int] = None


# Response schemas
class TenantInDB(TenantBase):
    id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    created_by_id: int
    updated_by_id: Optional[int] = None
    is_deleted: bool = False

    class Config:
        from_attributes = True


class ProjectInDB(ProjectBase, AuditableSchema):
    """Schema for project data from database."""
    id: int
    tenant_id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    created_by_id: int
    updated_by_id: Optional[int] = None
    is_deleted: bool = False

    class Config:
        from_attributes = True


class TrackedPageInDB(TrackedPageBase, AuditableSchema):
    """Schema for tracked page data from database."""
    id: int
    project_id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    created_by_id: int
    updated_by_id: Optional[int] = None
    is_deleted: bool = False

    class Config:
        from_attributes = True


class BriefInDB(BriefBase, AuditableSchema):
    """Schema for brief data from database."""
    id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    created_by_id: int
    updated_by_id: Optional[int] = None
    is_deleted: bool = False

    class Config:
        from_attributes = True


# Extended response schemas with relationships
class BriefWithPage(BriefInDB):
    """Schema for brief data with related tracked page."""
    tracked_page: TrackedPageInDB


class TrackedPageWithBriefs(TrackedPageInDB):
    """Schema for tracked page data with related briefs."""
    briefs: List[BriefInDB] = []


class ProjectWithPages(ProjectInDB):
    """Schema for project data with related tracked pages."""
    tracked_pages: List[TrackedPageInDB] = []


class TenantWithProjects(TenantInDB):
    projects: List[ProjectInDB] = [] 