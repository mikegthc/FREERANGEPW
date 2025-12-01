from pydantic import BaseModel, Field

from src.app.models.enums import DocumentType


class ProjectBase(BaseModel):
    """Base schema for project responses."""

    title: str | None = None
    description: str | None = None

    model_config = {"from_attributes": True}


class ProjectCreate(ProjectBase):
    """Schema for creating a project."""

    title: str
    tenant_id: int | None = None

    model_config = {"extra": "allow"}



class ProjectUpdate(ProjectBase):
    """Schema for updating a project."""
    ...

class ProjectCreateDB(ProjectCreate):
    """Schema for creating a project."""

    title: str
    tenant_id: int
    created_by_id: int

    model_config = {"extra": "allow"}


class ProjectInDB(ProjectBase):
    """Schema for project in database."""

    id: int
    tenant_id: int

    model_config = {"from_attributes": True}

class DocumentHistogramData(BaseModel):
    """Schema for document histogram data."""

    document_type: DocumentType
    count: int

    model_config = {"from_attributes": True}


class ProjectResponse(ProjectBase):
    """Schema for project response."""

    id: int
    tenant_id: int
    title: str
    description: str | None = None
    document_histogram: list[DocumentHistogramData] = Field(default_factory=list)

    model_config = {"from_attributes": True}

# List Response Schemas


class ProjectListResponse(BaseModel):
    """Schema for list of projects response."""

    items: list[ProjectResponse]
    skip: int
    limit: int
    total: int

    model_config = {"from_attributes": True}
