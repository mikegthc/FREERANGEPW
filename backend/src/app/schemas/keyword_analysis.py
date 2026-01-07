from typing import Annotated, Any

from pydantic import BaseModel, Field, field_validator

from src.app.core.utils.text import normalize_text
from src.app.models.enums import CountryEnum, LanguageEnum
from src.app.schemas.document_base import DocumentResponseBase


# Base Schemas
class KeywordAnalysisBase(BaseModel):
    """Base schema for keyword analysis."""

    tenant_id: int | None = None
    title: str | None = None
    description: str | None = None
    status: str | None = None
    focus_keyword: str | None = None
    country: CountryEnum | None = None
    language: LanguageEnum | None = None
    analysis_metadata: dict[str, Any] | None = None
    created_by_id: int | None = None
    updated_by_id: int | None = None

    model_config = {"from_attributes": True}


class KeywordAnalysisCreate(KeywordAnalysisBase):
    """Schema for creating a keyword analysis."""

    title: str = Field(..., min_length=1, max_length=255)
    status: str = "draft"
    focus_keyword: Annotated[str, Field(min_length=1, max_length=100)]
    analysis_metadata: dict[str, Any] = Field(default_factory=dict)
    country: CountryEnum
    language: LanguageEnum

    model_config = {"extra": "allow"}

    @field_validator("focus_keyword", mode="before")
    @classmethod
    def normalize_focus_keyword_field(cls, v: Any) -> str:
        if v is None:
            raise ValueError("focus_keyword is required")

        if not isinstance(v, str):
            v = str(v)

        v = v.strip()
        if not v:
            raise ValueError("focus_keyword cannot be empty")

        return normalize_text(v)


class KeywordAnalysisUpdate(KeywordAnalysisBase):
    """Schema for updating a keyword analysis."""

    ...


class KeywordAnalysisResponse(DocumentResponseBase):
    """Schema for keyword analysis response."""

    # KeywordAnalysis-specific fields
    analysis_metadata: dict[str, Any] | None = None
