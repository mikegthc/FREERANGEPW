from typing import Dict, Any, List, Optional
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import json

from src.app.core.deps import get_current_user, get_db, get_arq_pool
from src.app.models.user import User
from src.app.models.seo import Brief, PerformanceMetrics, BriefSection
from src.app.models.tracked_page import TrackedPage
from src.app.core.worker.tasks.performance_tasks import fetch_page_performance

router = APIRouter()

@router.get("/{brief_id}", response_model=Dict[str, Any])
async def get_performance(
    brief_id: int,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get performance data for a brief.
    
    This endpoint retrieves the performance data for a specific brief,
    including metrics from Google Search Console and AI-generated insights.
    """
    # Get the brief
    brief = await session.get(Brief, brief_id)
    if not brief:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Brief with ID {brief_id} not found"
        )
    
    # Get the tracked page for this brief
    tracked_page_result = await session.execute(
        select(TrackedPage)
        .where(TrackedPage.brief_id == brief_id)
        .where(TrackedPage.is_deleted == False)  # noqa: E712
        .limit(1)
    )
    tracked_page = tracked_page_result.scalar_one_or_none()
    
    if not tracked_page:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No tracked page found for brief {brief_id}"
        )
    
    # Get performance metrics for this tracked page
    performance_result = await session.execute(
        select(PerformanceMetrics)
        .where(PerformanceMetrics.tracked_page_id == tracked_page.id)
        .order_by(PerformanceMetrics.id.desc())
        .limit(1)
    )
    performance = performance_result.scalar_one_or_none()
    
    # Get the performance section text
    section_result = await session.execute(
        select(BriefSection)
        .where(BriefSection.brief_id == brief_id)
        .where(BriefSection.name == "performance")
        .where(BriefSection.is_deleted == False)  # noqa: E712
    )
    section = section_result.scalar_one_or_none()
    section_text = section.content if section else ""
    
    # If no performance data found, return empty data
    if not performance:
        return {
            "display": True,
            "section_text": section_text,
            "metrics": [],
            "insights": "No performance data available yet.",
            "ai_insights": None
        }
    
    # Parse metrics from JSON
    try:
        metrics_data = json.loads(performance.metrics)
    except (json.JSONDecodeError, TypeError):
        metrics_data = []
    
    # Treat ai_insights as a simple string field
    ai_insights_str = None
    if performance.ai_insights:
        # Check if it's using the legacy format
        if performance.ai_insights.get('legacy_format'):
            ai_insights_str = performance.ai_insights.get('summary', '')
        # Check if it has a summary field that's a string
        elif isinstance(performance.ai_insights.get('summary'), str):
            ai_insights_str = performance.ai_insights['summary']
        # Check if it has a summary field that's a list
        elif isinstance(performance.ai_insights.get('summary'), list):
            ai_insights_str = "\n\n".join(performance.ai_insights['summary'])
        # Fallback to string representation of the whole object
        else:
            try:
                ai_insights_str = str(performance.ai_insights)
            except:
                ai_insights_str = None
    
    return {
        "display": True,
        "section_text": section_text,
        "metrics": metrics_data,
        "insights": performance.insights or "No insights available.",
        "ai_insights": ai_insights_str
    }
