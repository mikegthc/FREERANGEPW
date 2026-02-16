from collections.abc import Sequence
from datetime import datetime
from typing import Annotated, Self

from pydantic import AfterValidator, BaseModel, Field, field_validator, model_validator

from src.app.core.schemas import PositionSchema
from src.app.models.enums import (
    CountryEnum,
    GenerateOperation,
    LanguageEnum,
    MetadataType,
    RewriteOperation,
)
from src.app.schemas.document_base import DocumentResponseBase
from src.app.schemas.seo import BriefCreateAPI
from src.app.schemas.validators import clean_html


# Base Schemas
class ContentOptimizationBase(BaseModel):
    """Base schema for brief sections."""

    tenant_id: int | None = None
    project_id: int | None = None
    title: str | None = None
    description: str | None = None
    page_snapshot_id: int | None = None
    status: str | None = None
    created_by_id: int | None = None
    updated_by_id: int | None = None

    model_config = {"from_attributes": True}


class ContentOptimizationCreate(ContentOptimizationBase):
    """Schema for creating a content optimization."""
    # either this:
    brief_id: int | None = None
    # or this:
    brief: BriefCreateAPI | None = None
    status: str = "initialized"

    model_config = {"extra": "allow"}

    # + other content optimization fields...

    @model_validator(mode="after")
    def check_brief_or_brief_id(self) -> Self:
        if bool(self.brief_id) == bool(self.brief):
            # both set or both None
            raise ValueError("Exactly one of brief_id or brief must be provided")
        return self


class ContentOptimizationUpdate(ContentOptimizationBase):
    """Schema for updating a content optimization."""

    ...


class ContentOptimizationResponse(DocumentResponseBase):
    """Schema for content optimization response."""

    # ContentOptimization-specific fields
    brief_id: int | None = None
    brief_display: bool | None = None
    page_snapshot_id: int | None = None
    country: CountryEnum
    language: LanguageEnum
    tracked_page_url: str | None = None


class ContentOptimizationInDB(ContentOptimizationBase):
    """Schema for brief data from database."""

    id: int
    brief_id: int | None = None
    created_at: datetime
    updated_at: datetime | None = None
    created_by_id: int
    updated_by_id: int | None = None
    is_deleted: bool = False

    model_config = {"from_attributes": True}


# List Response Schemas
class ContentOptimizationListResponse(BaseModel):
    """Schema for list of briefs response."""

    items: list[ContentOptimizationResponse]
    skip: int
    limit: int
    total: int

    model_config = {"from_attributes": True}


class PageContentBase(BaseModel):
    """Base schema for page content."""

    position: str | None = None
    type: str | None = None
    level: int | None = None
    content: Annotated[str | None, AfterValidator(clean_html)] = None


class PageContentUpdate(PositionSchema, PageContentBase):
    """Schema for updating page content."""

    position: str | None = None
    type: str | None = None
    level: int | None = None
    content: Annotated[str | None, AfterValidator(clean_html)] = None


class PageContentReferencableUpdate(PositionSchema, PageContentBase):
    """Schema for updating page content."""

    id: int
    position: str | None = None
    type: str | None = None
    level: int | None = None
    content: Annotated[str | None, AfterValidator(clean_html)] = None


class PageContentCreate(PositionSchema, PageContentBase):
    """Schema for updating page content."""

    content_optimization_id: int | None = None
    position: str | None = None
    type: str
    level: int | None = None
    content: Annotated[str, AfterValidator(clean_html)]

    model_config = {"extra": "allow"}


class MultiPageContentCreate(PositionSchema, BaseModel):
    """Schema for creating multiple page contents."""

    page_contents: Annotated[
        list[PageContentCreate], Field(min_length=1, max_length=100)
    ]


class MultiPageContentUpdate(PositionSchema, BaseModel):
    """Schema for updating multiple page contents."""

    page_contents: Annotated[
        list[PageContentReferencableUpdate], Field(min_length=1, max_length=100)
    ]


class PageContentReplacement(BaseModel):
    # Use the same names your EditablePageContent columns use.
    # Add any optional fields your model supports (e.g., title, attributes, heading_level, etc.)
    type: str
    level: int | None = None
    content: Annotated[str | None, AfterValidator(clean_html)] = None
    # ... add more optional fields as needed


class ReplaceRangeRequest(PositionSchema, BaseModel):
    page_content_ids: list[int]  # ordered + contiguous
    replacements: list[PageContentReplacement]  # ordered


class PageContentBatchRequest(BaseModel):
    """Schema for batch processing of page content."""

    page_content_ids: list[int] = Field(..., min_length=1, max_length=2000)


class PageContentResponse(PageContentBase):
    """Schema for page content."""

    id: int
    position: str
    type: str
    level: int | None = None
    content: Annotated[str, AfterValidator(clean_html)]
    target_type: str | None = None
    target_id: int | None = None
    created_at: datetime
    updated_at: datetime | None = None


class PageMetadataBase(BaseModel):
    title: str | None = None
    description: str | None = None

    model_config = {"from_attributes": True}


class PageMetadataUpdate(PageMetadataBase):
    """Schema for updating page metadata."""

    ...


class PageMetadataResponse(PageMetadataBase):
    """Schema for page metadata response."""

    title: str | None = None
    description: str | None = None

    model_config = {"from_attributes": True}


class RewriteRequest(BaseModel):
    selection: str = Field(..., min_length=0, max_length=8000)
    operation: RewriteOperation
    keywords: list[str] | None = None
    prompt: str | None = None
    response_id: str | None = None

    selection_start: int | None = None
    selection_end: int | None = None
    current_content: str | None = None

    @field_validator("keywords", mode="before")
    def normalize_keywords(cls, v: Sequence[str] | None) -> list[str] | None:
        if v is None:
            return None
        # Flatten / trim / dedupe, keep order
        seen = set()
        norm: list[str] = []
        for k in v:
            k2 = (k or "").strip()
            if k2 and k2.lower() not in seen:
                norm.append(k2)
                seen.add(k2.lower())
        return norm or None

    @model_validator(mode="after")
    def enforce_operation_requirements(self) -> Self:
        op: RewriteOperation = self.operation
        keywords: list[str] | None = self.keywords
        prompt: str | None = self.prompt

        if op == RewriteOperation.REWRITE_WITH_KEYWORDS and not keywords:
            raise ValueError("keywords are required for REWRITE_WITH_KEYWORDS")

        if op == RewriteOperation.CUSTOM:
            if not prompt or not prompt.strip():
                raise ValueError("prompt is required for CUSTOM operation")

        ss, se = self.selection_start, self.selection_end
        if (ss is None) ^ (se is None):
            raise ValueError(
                "selection_start and selection_end must both be provided or both be omitted"
            )

        if ss is not None and se is not None and se < ss:
            raise ValueError("selection_end must be >= selection_start")

        return self


class SingleContentSection(BaseModel):
    id: int
    selection: str = Field(..., min_length=0, max_length=8000)
    selection_start: int | None = None
    selection_end: int | None = None
    current_content: str | None = None


class MultiRewriteRequest(BaseModel):
    operation: RewriteOperation
    keywords: list[str] | None = None
    prompt: str | None = None
    response_id: str | None = None

    page_contents: list[SingleContentSection] = Field(..., min_length=1, max_length=20)

    @field_validator("keywords", mode="before")
    def normalize_keywords(cls, v: Sequence[str] | None) -> list[str] | None:
        if v is None:
            return None
        # Flatten / trim / dedupe, keep order
        seen = set()
        norm: list[str] = []
        for k in v:
            k2 = (k or "").strip()
            if k2 and k2.lower() not in seen:
                norm.append(k2)
                seen.add(k2.lower())
        return norm or None

    @model_validator(mode="after")
    def enforce_operation_requirements(self) -> Self:
        op: RewriteOperation = self.operation
        keywords: list[str] | None = self.keywords
        prompt: str | None = self.prompt

        if op == RewriteOperation.REWRITE_WITH_KEYWORDS and not keywords:
            raise ValueError("keywords are required for REWRITE_WITH_KEYWORDS")

        if op == RewriteOperation.CUSTOM:
            if not prompt or not prompt.strip():
                raise ValueError("prompt is required for CUSTOM operation")
        for section in self.page_contents:
            ss, se = section.selection_start, section.selection_end
            if (ss is None) ^ (se is None):
                raise ValueError(
                    "selection_start and selection_end must both be provided or both be omitted"
                )

            if ss is not None and se is not None and se < ss:
                raise ValueError("selection_end must be >= selection_start")

        return self


class RewriteMetadataRequest(RewriteRequest):
    """Request schema for rewriting metadata."""

    selected_metadata: MetadataType


class GenerateRequest(BaseModel):
    selection: str = Field(..., min_length=0, max_length=8000)
    operation: GenerateOperation
    keywords: list[str] | None = None
    prompt: str | None = None
    response_id: str | None = None

    selection_start: int | None = None
    selection_end: int | None = None
    current_content: str | None = None

    @field_validator("keywords", mode="before")
    def normalize_keywords(cls, v: Sequence[str] | None) -> list[str] | None:
        if v is None:
            return None
        # Flatten / trim / dedupe, keep order
        seen = set()
        norm: list[str] = []
        for k in v:
            k2 = (k or "").strip()
            if k2 and k2.lower() not in seen:
                norm.append(k2)
                seen.add(k2.lower())
        return norm or None

    @model_validator(mode="after")
    def enforce_operation_requirements(self) -> Self:
        op: GenerateOperation = self.operation
        keywords: list[str] | None = self.keywords
        prompt: str | None = self.prompt

        if op == GenerateOperation.GENERATE_WITH_KEYWORDS and not keywords:
            raise ValueError("keywords are required for GENERATE_WITH_KEYWORDS")

        if op == GenerateOperation.CUSTOM:
            if not prompt or not prompt.strip():
                raise ValueError("prompt is required for CUSTOM operation")

        ss, se = self.selection_start, self.selection_end
        if (ss is None) ^ (se is None):
            raise ValueError(
                "selection_start and selection_end must both be provided or both be omitted"
            )

        if ss is not None and se is not None and se < ss:
            raise ValueError("selection_end must be >= selection_start")

        return self
