from datetime import datetime
from typing import Dict, List, Optional, Any

from pydantic import BaseModel, Field, field_validator


# Base Schemas
class KeywordBase(BaseModel):
    """Base schema for keywords."""
    keyword_text: str = Field(..., min_length=1, max_length=500)
    language: str = Field(..., min_length=2, max_length=5)
    volume: Optional[int] = Field(None, ge=0)
    kd: Optional[int] = Field(None, ge=0, le=100)
    score: Optional[float] = Field(None, ge=0.0, le=1.0)  # Normalized score (0-1)
    suggested: bool = Field(default=False)
    ai_suggested: bool = Field(default=False)
    competitor_usage: Optional[Dict[str, Any]] = None

    @field_validator("competitor_usage")
    def validate_competitor_usage(cls, v: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Validate competitor usage data structure."""
        if v is None:
            return v
        
        # Required fields
        required_fields = {"top_10_count", "avg_position"}
        if not all(field in v for field in required_fields):
            raise ValueError(
                f"competitor_usage must contain all required fields: {required_fields}"
            )
        
        # Validate top_10_count
        if not isinstance(v["top_10_count"], int) or not 0 <= v["top_10_count"] <= 10:
            raise ValueError("top_10_count must be an integer between 0 and 10")
        
        # Validate avg_position
        if not isinstance(v["avg_position"], (int, float)) or not 0 <= v["avg_position"] <= 100:
            raise ValueError("avg_position must be a number between 0 and 100")
        
        return v


class BriefKeywordBase(BaseModel):
    """Base schema for brief keywords."""
    brief_id: int
    keyword_id: int
    volume: Optional[int] = Field(None, ge=0)
    kd: Optional[int] = Field(None, ge=0, le=100)  # Keyword Difficulty (0-100)
    score: Optional[float] = Field(None, ge=0.0, le=1.0)  # Normalized score (0-1)
    suggested: bool = Field(default=False)
    ai_suggested: bool = Field(default=False)
    competitor_usage: Optional[Dict[str, Any]] = None
    is_primary: bool = Field(default=False)

    @field_validator("competitor_usage")
    def validate_competitor_usage(cls, v: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Validate competitor usage data structure."""
        if v is None:
            return v
        
        # Required fields
        required_fields = {"top_10_count", "avg_position"}
        if not all(field in v for field in required_fields):
            raise ValueError(
                f"competitor_usage must contain all required fields: {required_fields}"
            )
        
        # Validate top_10_count
        if not isinstance(v["top_10_count"], int) or not 0 <= v["top_10_count"] <= 10:
            raise ValueError("top_10_count must be an integer between 0 and 10")
        
        # Validate avg_position
        if not isinstance(v["avg_position"], (int, float)) or not 0 <= v["avg_position"] <= 100:
            raise ValueError("avg_position must be a number between 0 and 100")
        
        return v


# Create Schemas
class KeywordCreate(KeywordBase):
    """Schema for creating a keyword."""
    pass


class BriefKeywordCreate(BriefKeywordBase):
    """Schema for creating a brief keyword."""
    pass


# Update Schemas
class KeywordUpdate(KeywordBase):
    """Schema for updating a keyword."""
    keyword_text: Optional[str] = Field(None, min_length=1, max_length=500)
    language: Optional[str] = Field(None, min_length=2, max_length=5)
    volume: Optional[int] = Field(None, ge=0)
    kd: Optional[int] = Field(None, ge=0, le=100)
    score: Optional[float] = Field(None, ge=0.0, le=1.0)
    suggested: Optional[bool] = None
    ai_suggested: Optional[bool] = None
    competitor_usage: Optional[Dict[str, Any]] = None

    @field_validator("competitor_usage")
    def validate_competitor_usage(cls, v: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Validate competitor usage data structure."""
        if v is None:
            return v
        
        # Required fields
        required_fields = {"top_10_count", "avg_position"}
        if not all(field in v for field in required_fields):
            raise ValueError(
                f"competitor_usage must contain all required fields: {required_fields}"
            )
        
        # Validate top_10_count
        if not isinstance(v["top_10_count"], int) or not 0 <= v["top_10_count"] <= 10:
            raise ValueError("top_10_count must be an integer between 0 and 10")
        
        # Validate avg_position
        if not isinstance(v["avg_position"], (int, float)) or not 0 <= v["avg_position"] <= 100:
            raise ValueError("avg_position must be a number between 0 and 100")
        
        return v


class BriefKeywordUpdate(BaseModel):
    """Schema for updating a brief keyword."""
    volume: Optional[int] = Field(None, ge=0)
    kd: Optional[int] = Field(None, ge=0, le=100)
    score: Optional[float] = Field(None, ge=0.0, le=1.0)
    suggested: Optional[bool] = None
    ai_suggested: Optional[bool] = None
    competitor_usage: Optional[Dict[str, Any]] = None
    is_primary: Optional[bool] = None

    @field_validator("competitor_usage")
    def validate_competitor_usage(cls, v: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Validate competitor usage data structure."""
        if v is None:
            return v
        
        # Required fields
        required_fields = {"top_10_count", "avg_position"}
        if not all(field in v for field in required_fields):
            raise ValueError(
                f"competitor_usage must contain all required fields: {required_fields}"
            )
        
        # Validate top_10_count
        if not isinstance(v["top_10_count"], int) or not 0 <= v["top_10_count"] <= 10:
            raise ValueError("top_10_count must be an integer between 0 and 10")
        
        # Validate avg_position
        if not isinstance(v["avg_position"], (int, float)) or not 0 <= v["avg_position"] <= 100:
            raise ValueError("avg_position must be a number between 0 and 100")
        
        return v


# Response Schemas
class KeywordResponse(KeywordBase):
    """Schema for keyword responses."""
    id: int
    created_at: datetime
    updated_at: datetime
    created_by_id: Optional[int] = None
    updated_by_id: Optional[int] = None

    class Config:
        """Pydantic config."""
        from_attributes = True


class BriefKeywordResponse(BriefKeywordBase):
    """Schema for brief keyword responses."""
    id: int
    created_at: datetime
    updated_at: datetime
    created_by_id: Optional[int] = None
    updated_by_id: Optional[int] = None
    keyword: KeywordResponse

    class Config:
        """Pydantic config."""
        from_attributes = True


# List Response Schemas
class KeywordListResponse(BaseModel):
    """Schema for list of keywords response."""
    items: List[KeywordResponse]
    total: int
    page: int
    size: int
    pages: int

    class Config:
        """Pydantic config."""
        from_attributes = True


class BriefKeywordListResponse(BaseModel):
    """Schema for list of brief keywords response."""
    items: List[BriefKeywordResponse]
    total: int
    page: int
    size: int
    pages: int

    class Config:
        """Pydantic config."""
        from_attributes = True


# Additional Response Schemas
class KeywordWithMetricsResponse(KeywordResponse):
    """Schema for keyword with metrics."""
    total_briefs: int = 0
    avg_volume: Optional[float] = None
    avg_difficulty: Optional[float] = None
    avg_score: Optional[float] = None

    class Config:
        """Pydantic config."""
        from_attributes = True


class KeywordSuggestionResponse(BaseModel):
    """Schema for keyword suggestions."""
    keyword: str
    relevance_score: float = Field(..., ge=0.0, le=1.0)
    volume: Optional[int] = Field(None, ge=0)
    difficulty: Optional[int] = Field(None, ge=0, le=100)
    competitor_count: Optional[int] = Field(None, ge=0)

    class Config:
        """Pydantic config."""
        from_attributes = True