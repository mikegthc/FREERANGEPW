from typing import Any, Dict, List
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.database import get_db
from src.app.api.dependencies import get_current_user
from src.app.crud.metrics import performance_metrics
from src.app.schemas.metrics import (
    PerformanceMetricsCreate,
    PerformanceMetricsUpdate,
    PerformanceMetricsResponse,
    PerformanceMetricsListResponse,
    PerformanceAggregateResponse,
    PerformanceComparisonResponse,
)
from src.app.models.user import User

router = APIRouter()


@router.post("/metrics", response_model=PerformanceMetricsResponse)
async def create_metrics(
    *,
    db: AsyncSession = Depends(get_db),
    metrics_in: PerformanceMetricsCreate,
    current_user: User = Depends(get_current_user),
) -> Any:
    """Create new performance metrics."""
    metrics = await performance_metrics.create_with_owner(
        db=db, obj_in=metrics_in, owner_id=current_user.id
    )
    return metrics


@router.get("/metrics", response_model=PerformanceMetricsListResponse)
async def list_metrics(
    db: AsyncSession = Depends(get_db),
    tracked_page_id: int = Query(..., description="ID of the tracked page"),
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(get_current_user),
) -> Any:
    """List performance metrics for a tracked page."""
    metrics = await performance_metrics.get_by_tracked_page(
        db=db,
        tracked_page_id=tracked_page_id,
        skip=skip,
        limit=limit,
    )
    return {
        "total": len(metrics),
        "items": metrics,
        "skip": skip,
        "limit": limit,
    }


@router.get("/metrics/{metrics_id}", response_model=PerformanceMetricsResponse)
async def get_metrics(
    *,
    db: AsyncSession = Depends(get_db),
    metrics_id: int,
    current_user: User = Depends(get_current_user),
) -> Any:
    """Get performance metrics by ID."""
    metrics = await performance_metrics.get(db=db, id=metrics_id)
    if not metrics:
        raise HTTPException(status_code=404, detail="Performance metrics not found")
    return metrics


@router.put("/metrics/{metrics_id}", response_model=PerformanceMetricsResponse)
async def update_metrics(
    *,
    db: AsyncSession = Depends(get_db),
    metrics_id: int,
    metrics_in: PerformanceMetricsUpdate,
    current_user: User = Depends(get_current_user),
) -> Any:
    """Update performance metrics."""
    metrics = await performance_metrics.get(db=db, id=metrics_id)
    if not metrics:
        raise HTTPException(status_code=404, detail="Performance metrics not found")
    metrics = await performance_metrics.update(db=db, db_obj=metrics, obj_in=metrics_in)
    return metrics


@router.delete("/metrics/{metrics_id}", response_model=PerformanceMetricsResponse)
async def delete_metrics(
    *,
    db: AsyncSession = Depends(get_db),
    metrics_id: int,
    current_user: User = Depends(get_current_user),
) -> Any:
    """Delete performance metrics."""
    metrics = await performance_metrics.get(db=db, id=metrics_id)
    if not metrics:
        raise HTTPException(status_code=404, detail="Performance metrics not found")
    metrics = await performance_metrics.remove(db=db, id=metrics_id)
    return metrics


@router.get("/metrics/aggregate/{tracked_page_id}", response_model=PerformanceAggregateResponse)
async def get_aggregated_metrics(
    *,
    db: AsyncSession = Depends(get_db),
    tracked_page_id: int,
    timeframe: str = Query("1m", description="Timeframe for aggregation (1d, 1w, 1m, 3m, 6m, 1y)"),
    current_user: User = Depends(get_current_user),
) -> Any:
    """Get aggregated metrics for a tracked page."""
    aggregated = await performance_metrics.get_aggregated_metrics(
        db=db,
        tracked_page_id=tracked_page_id,
        timeframe=timeframe,
    )
    return aggregated


@router.get("/metrics/compare/{tracked_page_id}", response_model=PerformanceComparisonResponse)
async def compare_metrics(
    *,
    db: AsyncSession = Depends(get_db),
    tracked_page_id: int,
    base_start: datetime = Query(..., description="Start date for base timeframe"),
    base_end: datetime = Query(..., description="End date for base timeframe"),
    compare_start: datetime = Query(..., description="Start date for comparison timeframe"),
    compare_end: datetime = Query(..., description="End date for comparison timeframe"),
    current_user: User = Depends(get_current_user),
) -> Any:
    """Compare metrics between two timeframes."""
    comparison = await performance_metrics.compare_timeframes(
        db=db,
        tracked_page_id=tracked_page_id,
        base_start=base_start,
        base_end=base_end,
        compare_start=compare_start,
        compare_end=compare_end,
    )
    return comparison 