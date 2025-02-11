from datetime import datetime
from typing import Dict, List, Optional
from pydantic import BaseModel, Field, HttpUrl

from ..models.seo import LanguageEnum, PageStatusEnum


# Base schemas (for creating/updating)
class TenantBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None


class ProjectBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None


class TrackedPageBase(BaseModel):
    main_url: HttpUrl
    language: LanguageEnum
    status: PageStatusEnum = PageStatusEnum.DRAFT
    kpi_data: Optional[Dict] = None


class BriefBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    recommendations: str
    seo_analysis: Optional[Dict] = None


# Create schemas
class TenantCreate(TenantBase):
    """Schema for creating a tenant through the API"""
    pass


class TenantCreateDB(TenantBase):
    """Schema for creating a tenant in the database"""
    created_by_id: int


class ProjectCreate(ProjectBase):
    tenant_id: int


class ProjectCreateDB(ProjectBase):
    """Schema for creating a project in the database"""
    tenant_id: int
    created_by_id: int


class TrackedPageCreate(TrackedPageBase):
    project_id: int


class BriefCreate(BriefBase):
    tracked_page_id: int


# Update schemas
class TenantUpdate(TenantBase):
    pass


class ProjectUpdate(ProjectBase):
    pass


class TrackedPageUpdate(BaseModel):
    main_url: Optional[HttpUrl] = None
    language: Optional[LanguageEnum] = None
    status: Optional[PageStatusEnum] = None
    kpi_data: Optional[Dict] = None


class BriefUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    recommendations: Optional[str] = None
    seo_analysis: Optional[Dict] = None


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


class ProjectInDB(ProjectBase):
    id: int
    tenant_id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    created_by_id: int
    updated_by_id: Optional[int] = None
    is_deleted: bool = False

    class Config:
        from_attributes = True


class TrackedPageInDB(TrackedPageBase):
    id: int
    project_id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    created_by_id: int
    updated_by_id: Optional[int] = None
    is_deleted: bool = False

    class Config:
        from_attributes = True


class BriefInDB(BriefBase):
    id: int
    tracked_page_id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    created_by_id: int
    updated_by_id: Optional[int] = None
    is_deleted: bool = False

    class Config:
        from_attributes = True


# Extended response schemas with relationships
class BriefWithPage(BriefInDB):
    tracked_page: TrackedPageInDB


class TrackedPageWithBriefs(TrackedPageInDB):
    briefs: List[BriefInDB] = []


class ProjectWithPages(ProjectInDB):
    tracked_pages: List[TrackedPageInDB] = []


class TenantWithProjects(TenantInDB):
    projects: List[ProjectInDB] = [] 