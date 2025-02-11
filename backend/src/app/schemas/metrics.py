from datetime import datetime
from typing import Dict, List, Optional, Any

from pydantic import BaseModel, Field, field_validator


# Base Schema
class PerformanceMetricsBase(BaseModel):
    """Base schema for performance metrics."""
    tracked_page_id: int
    timeframe_start: datetime
    timeframe_end: datetime
    metrics: Dict[str, Any] = Field(...)
    insights: Optional[str] = None

    @field_validator("metrics")
    def validate_metrics(cls, v: Dict[str, Any]) -> Dict[str, Any]:
        """Validate metrics data structure."""
        required_metrics = {
            "organic_traffic",
            "bounce_rate",
            "avg_time_on_page",
            "conversion_rate",
            "page_speed_score",
        }
        
        if not all(metric in v for metric in required_metrics):
            raise ValueError(
                f"metrics must contain all required fields: {required_metrics}"
            )
        
        # Validate organic_traffic
        if not isinstance(v["organic_traffic"], (int, float)) or v["organic_traffic"] < 0:
            raise ValueError("organic_traffic must be a non-negative number")
        
        # Validate bounce_rate
        if not isinstance(v["bounce_rate"], float) or not 0 <= v["bounce_rate"] <= 100:
            raise ValueError("bounce_rate must be a float between 0 and 100")
        
        # Validate avg_time_on_page
        if not isinstance(v["avg_time_on_page"], (int, float)) or v["avg_time_on_page"] < 0:
            raise ValueError("avg_time_on_page must be a non-negative number")
        
        # Validate conversion_rate
        if not isinstance(v["conversion_rate"], float) or not 0 <= v["conversion_rate"] <= 100:
            raise ValueError("conversion_rate must be a float between 0 and 100")
        
        # Validate page_speed_score
        if not isinstance(v["page_speed_score"], (int, float)) or not 0 <= v["page_speed_score"] <= 100:
            raise ValueError("page_speed_score must be a number between 0 and 100")
        
        return v


# Create Schema
class PerformanceMetricsCreate(PerformanceMetricsBase):
    """Schema for creating performance metrics."""
    pass


# Update Schema
class PerformanceMetricsUpdate(BaseModel):
    """Schema for updating performance metrics."""
    timeframe_start: Optional[datetime] = None
    timeframe_end: Optional[datetime] = None
    metrics: Optional[Dict[str, Any]] = None
    insights: Optional[str] = None

    @field_validator("metrics")
    def validate_metrics(cls, v: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Validate metrics data structure."""
        if v is None:
            return v
            
        required_metrics = {
            "organic_traffic",
            "bounce_rate",
            "avg_time_on_page",
            "conversion_rate",
            "page_speed_score",
        }
        
        if not all(metric in v for metric in required_metrics):
            raise ValueError(
                f"metrics must contain all required fields: {required_metrics}"
            )
        
        # Validate organic_traffic
        if not isinstance(v["organic_traffic"], (int, float)) or v["organic_traffic"] < 0:
            raise ValueError("organic_traffic must be a non-negative number")
        
        # Validate bounce_rate
        if not isinstance(v["bounce_rate"], float) or not 0 <= v["bounce_rate"] <= 100:
            raise ValueError("bounce_rate must be a float between 0 and 100")
        
        # Validate avg_time_on_page
        if not isinstance(v["avg_time_on_page"], (int, float)) or v["avg_time_on_page"] < 0:
            raise ValueError("avg_time_on_page must be a non-negative number")
        
        # Validate conversion_rate
        if not isinstance(v["conversion_rate"], float) or not 0 <= v["conversion_rate"] <= 100:
            raise ValueError("conversion_rate must be a float between 0 and 100")
        
        # Validate page_speed_score
        if not isinstance(v["page_speed_score"], (int, float)) or not 0 <= v["page_speed_score"] <= 100:
            raise ValueError("page_speed_score must be a number between 0 and 100")
        
        return v


# Response Schema
class PerformanceMetricsResponse(PerformanceMetricsBase):
    """Schema for performance metrics responses."""
    id: int
    created_at: datetime
    updated_at: datetime
    created_by_id: Optional[int]
    updated_by_id: Optional[int]

    class Config:
        """Pydantic config."""
        from_attributes = True


# List Response Schema
class PerformanceMetricsListResponse(BaseModel):
    """Schema for list of performance metrics response."""
    items: List[PerformanceMetricsResponse]
    total: int
    page: int
    size: int
    pages: int

    class Config:
        """Pydantic config."""
        from_attributes = True


# Additional Response Schemas
class PerformanceAggregateResponse(BaseModel):
    """Schema for aggregated performance metrics."""
    timeframe: str
    aggregated_metrics: Dict[str, Any]
    trends: Dict[str, Any]
    insights: Optional[str] = None

    class Config:
        """Pydantic config."""
        from_attributes = True


class PerformanceComparisonResponse(BaseModel):
    """Schema for comparing performance metrics."""
    base_timeframe: Dict[str, datetime]
    compare_timeframe: Dict[str, datetime]
    metrics_diff: Dict[str, float]
    percentage_changes: Dict[str, float]
    significant_changes: List[Dict[str, Any]]

    class Config:
        """Pydantic config."""
        from_attributes = True 