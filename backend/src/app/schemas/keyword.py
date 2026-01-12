from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator


# Base Schemas
class KeywordBase(BaseModel):
    """Base schema for keywords."""

    keyword_text: str = Field(..., min_length=1, max_length=500)
    language: str = Field(..., min_length=2, max_length=5)
    volume: int | None = Field(None, ge=0)
    kd: int | None = Field(None, ge=0, le=100)
    score: float | None = Field(None, ge=0.0, le=1.0)  # Normalized score (0-1)
    suggested: bool = Field(default=False)
    ai_suggested: bool = Field(default=False)
    competitor_usage: dict[str, Any] | None = None

    @field_validator("competitor_usage")
    def validate_competitor_usage(cls, v: dict[str, Any] | None) -> dict[str, Any] | None:
        """Validate competitor usage data structure."""
        if v is None:
            return v

        # Required fields
        required_fields = {"top_10_count", "avg_position"}
        if not all(field in v for field in required_fields):
            raise ValueError(f"competitor_usage must contain all required fields: {required_fields}")

        # Validate top_10_count
        if not isinstance(v["top_10_count"], int) or not 0 <= v["top_10_count"] <= 10:
            raise ValueError("top_10_count must be an integer between 0 and 10")

        # Validate avg_position
        if not isinstance(v["avg_position"], (int, float)) or not 0 <= v["avg_position"] <= 100:
            raise ValueError("avg_position must be a number between 0 and 100")

        return v


class BatchKeywordCreate(BaseModel):
    keywords: list[str] = Field(..., min_length=1, max_length=500)


class BriefKeywordBase(BaseModel):
    """Base schema for brief keywords."""

    document_id: int
    keyword_id: int
    volume: int | None = Field(None, ge=0)
    kd: int | None = Field(None, ge=0, le=100)  # Keyword Difficulty (0-100)
    score: float | None = Field(None, ge=0.0, le=1.0)  # Normalized score (0-1)
    suggested: bool = Field(default=False)
    ai_suggested: bool = Field(default=False)
    competitor_usage: dict[str, Any] | None = None
    is_primary: bool = Field(default=False)
    status: str | None = None  # e.g., "processing", "completed", "failed"
    source: str | None = None  # e.g., "user", "ai", "import"

    @field_validator("competitor_usage")
    def validate_competitor_usage(cls, v: dict[str, Any] | None) -> dict[str, Any] | None:
        """Validate competitor usage data structure."""
        if v is None:
            return v

        # Required fields
        required_fields = {"competitor_usage", "domestic_usage"}
        if not all(field in v for field in required_fields):
            raise ValueError(f"competitor_usage must contain all required fields: {required_fields}")

        # Validate top_10_count
        if not isinstance(v["competitor_usage"], list):
            raise ValueError("top_10_count must be an integer between 0 and 10")

        # Validate avg_position
        if not isinstance(v["domestic_usage"], int):
            raise ValueError("avg_position must be an int")

        return v


# Create Schemas
class KeywordCreate(KeywordBase):
    """Schema for creating a keyword."""

    ...


class BriefKeywordCreate(BriefKeywordBase):
    """Schema for creating a brief keyword."""

    ...

# Update Schemas
class KeywordUpdate(KeywordBase):
    """Schema for updating a keyword."""

    keyword_text: str | None = Field(None, min_length=1, max_length=500)
    language: str | None = Field(None, min_length=2, max_length=5)
    volume: int | None = Field(None, ge=0)
    kd: int | None = Field(None, ge=0, le=100)
    score: float | None = Field(None, ge=0.0, le=1.0)
    suggested: bool | None = None
    ai_suggested: bool | None = None
    competitor_usage: dict[str, Any] | None = None
    cosine_similarity: float | None = Field(None, ge=0.0, le=1.0)

    @field_validator("competitor_usage")
    def validate_competitor_usage(cls, v: dict[str, Any] | None) -> dict[str, Any] | None:
        """Validate competitor usage data structure."""
        if v is None:
            return v

        # Required fields
        required_fields = {"top_10_count", "avg_position"}
        if not all(field in v for field in required_fields):
            raise ValueError(f"competitor_usage must contain all required fields: {required_fields}")

        # Validate top_10_count
        if not isinstance(v["top_10_count"], int) or not 0 <= v["top_10_count"] <= 10:
            raise ValueError("top_10_count must be an integer between 0 and 10")

        # Validate avg_position
        if not isinstance(v["avg_position"], (int, float)) or not 0 <= v["avg_position"] <= 100:
            raise ValueError("avg_position must be a number between 0 and 100")

        return v


class BriefKeywordUpdate(BaseModel):
    """Schema for updating a brief keyword."""

    volume: int | None = Field(None, ge=0)
    kd: int | None = Field(None, ge=0, le=100)
    score: float | None = Field(None, ge=0.0, le=1.0)
    suggested: bool | None = None
    ai_suggested: bool | None = None
    competitor_usage: dict[str, Any] | None = None
    is_primary: bool | None = None

    @field_validator("competitor_usage")
    def validate_competitor_usage(cls, v: dict[str, Any] | None) -> dict[str, Any] | None:
        """Validate competitor usage data structure."""
        if v is None:
            return v

        # Required fields
        required_fields = {"top_10_count", "avg_position"}
        if not all(field in v for field in required_fields):
            raise ValueError(f"competitor_usage must contain all required fields: {required_fields}")

        # Validate top_10_count
        if not isinstance(v["top_10_count"], int) or not 0 <= v["top_10_count"] <= 10:
            raise ValueError("top_10_count must be an integer between 0 and 10")

        # Validate avg_position
        if not isinstance(v["avg_position"], (int, float)) or not 0 <= v["avg_position"] <= 100:
            raise ValueError("avg_position must be a number between 0 and 100")

        return v


class BatchBriefKeywordUpdate(BaseModel):
    keyword_ids: list[int]
    brief_keyword_data: BriefKeywordUpdate


# Response Schemas
class KeywordResponse(KeywordBase):
    """Schema for keyword responses."""

    id: int
    created_at: datetime
    updated_at: datetime
    created_by_id: int | None = None
    updated_by_id: int | None = None

    model_config = {"from_attributes": True}


class BriefKeywordResponse(BriefKeywordBase):
    """Schema for brief keyword responses."""

    id: int
    keyword: KeywordResponse

    model_config = {"from_attributes": True}


# List Response Schemas
class KeywordListResponse(BaseModel):
    """Schema for list of keywords response."""

    items: list[KeywordResponse]
    total: int
    page: int
    size: int
    pages: int

    model_config = {"from_attributes": True}


class BriefKeywordListResponse(BaseModel):
    """Schema for list of brief keywords response."""

    items: list[BriefKeywordResponse]
    total: int
    page: int
    size: int
    pages: int

    model_config = {"from_attributes": True}


# Additional Response Schemas
class KeywordWithMetricsResponse(KeywordResponse):
    """Schema for keyword with metrics."""

    total_briefs: int = 0
    avg_volume: float | None = None
    avg_difficulty: float | None = None
    avg_score: float | None = None

    model_config = {"from_attributes": True}


class KeywordSuggestionResponse(BaseModel):
    """Schema for keyword suggestions."""

    keyword: str
    relevance_score: float = Field(..., ge=0.0, le=1.0)
    volume: int | None = Field(None, ge=0)
    difficulty: int | None = Field(None, ge=0, le=100)
    competitor_count: int | None = Field(None, ge=0)

    model_config = {"from_attributes": True}
