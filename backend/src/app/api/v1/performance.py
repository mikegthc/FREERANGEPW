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
    
    # Get ALL performance metrics for this tracked page instead of just the latest
    performance_result = await session.execute(
        select(PerformanceMetrics)
        .where(PerformanceMetrics.tracked_page_id == tracked_page.id)
        .order_by(PerformanceMetrics.date.desc())
    )
    performance_metrics = performance_result.scalars().all()
    
    # Get the most recent performance record for AI insights
    latest_performance = performance_metrics[0] if performance_metrics else None
    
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
    if not performance_metrics:
        return {
            "display": True,
            "section_text": section_text,
            "metrics": [],
            "insights": "No performance data available yet.",
            "ai_insights": None
        }
    
    # Parse and aggregate metrics from all performance records
    all_metrics_data = []
    unique_months = set()
    
    for performance in performance_metrics:
        try:
            # First, try to handle the case where metrics might be a string
            raw_metrics = performance.metrics
            if isinstance(raw_metrics, str):
                try:
                    raw_metrics = json.loads(raw_metrics)
                except json.JSONDecodeError as e:
                    import logging
                    logging.error(f"Failed to parse metrics JSON string: {str(e)}")
                    raw_metrics = {}
            
            # Now handle different formats of metrics data
            if isinstance(raw_metrics, dict):
                # If it's a single metric entry as a dict
                normalized = normalize_metric(raw_metrics)
                # Only add if we haven't seen this month before
                if normalized["month"] not in unique_months:
                    all_metrics_data.append(normalized)
                    unique_months.add(normalized["month"])
            elif isinstance(raw_metrics, list):
                # If it's a list of metrics
                for metric in raw_metrics:
                    normalized = normalize_metric(metric)
                    # Only add if we haven't seen this month before
                    if normalized["month"] not in unique_months:
                        all_metrics_data.append(normalized)
                        unique_months.add(normalized["month"])
            else:
                # Fallback for unknown format
                import logging
                logging.warning(f"Unknown metrics format: {type(raw_metrics)}")
                
        except Exception as e:
            import logging
            logging.error(f"Error parsing performance metrics for brief {brief_id}: {str(e)}")
    
    # Treat ai_insights as a simple string field - use the latest performance record
    ai_insights_str = None
    if latest_performance and latest_performance.ai_insights:
        # Check if it's using the legacy format
        if isinstance(latest_performance.ai_insights, dict) and latest_performance.ai_insights.get('legacy_format'):
            ai_insights_str = latest_performance.ai_insights.get('summary', '')
        # Check if it has a summary field that's a string
        elif isinstance(latest_performance.ai_insights, dict) and isinstance(latest_performance.ai_insights.get('summary'), str):
            ai_insights_str = latest_performance.ai_insights['summary']
        # Check if it has a summary field that's a list
        elif isinstance(latest_performance.ai_insights, dict) and isinstance(latest_performance.ai_insights.get('summary'), list):
            ai_insights_str = "\n\n".join(latest_performance.ai_insights['summary'])
        # Check if it's already a string
        elif isinstance(latest_performance.ai_insights, str):
            ai_insights_str = latest_performance.ai_insights
        # Fallback to string representation of the whole object
        else:
            try:
                ai_insights_str = str(latest_performance.ai_insights)
            except Exception as e:
                import logging
                logging.error(f"Error converting ai_insights to string: {str(e)}")
                ai_insights_str = None
    
    return {
        "display": True,
        "section_text": section_text,
        "metrics": all_metrics_data,
        "insights": latest_performance.insights if latest_performance else "No insights available.",
        "ai_insights": ai_insights_str
    }

def normalize_metric(metric):
    """
    Normalize a metric object to ensure it has all required fields in the correct format.
    
    Args:
        metric: A metric object that might be in different formats
        
    Returns:
        Dict: A normalized metric object with all required fields
    """
    normalized = {
        "month": "Unknown",
        "clicks": 0,
        "impressions": 0,
        "ctr": "0%",
        "avg_positions": "0.0"
    }
    
    # Handle month field
    if 'month' in metric and metric['month']:
        normalized['month'] = str(metric['month'])
    elif 'date' in metric and metric['date']:
        try:
            # If it's a date string like YYYY-MM-DD, convert to Month YYYY
            if isinstance(metric['date'], str) and len(metric['date']) >= 10:
                from datetime import datetime
                date_obj = datetime.strptime(metric['date'][:10], '%Y-%m-%d')
                normalized['month'] = date_obj.strftime('%B %Y')
            else:
                normalized['month'] = str(metric['date'])
        except Exception:
            # Keep default if conversion fails
            pass
    
    # Handle numeric fields
    if 'clicks' in metric and metric['clicks'] is not None:
        try:
            normalized['clicks'] = int(metric['clicks'])
        except (ValueError, TypeError):
            # Keep default if conversion fails
            pass
    
    if 'impressions' in metric and metric['impressions'] is not None:
        try:
            normalized['impressions'] = int(metric['impressions'])
        except (ValueError, TypeError):
            # Keep default if conversion fails
            pass
    
    # Handle CTR (could be a string with % or a float)
    if 'ctr' in metric and metric['ctr'] is not None:
        if isinstance(metric['ctr'], str):
            # If it's already a string, ensure it has %
            if '%' not in metric['ctr']:
                try:
                    ctr_value = float(metric['ctr']) * 100
                    normalized['ctr'] = f"{ctr_value:.2f}%"
                except (ValueError, TypeError):
                    normalized['ctr'] = metric['ctr']
            else:
                normalized['ctr'] = metric['ctr']
        elif isinstance(metric['ctr'], (int, float)):
            # Convert numeric value to percentage string
            if metric['ctr'] <= 1:  # Assuming it's a ratio (0.0-1.0)
                normalized['ctr'] = f"{metric['ctr'] * 100:.2f}%"
            else:  # Assuming it's already a percentage (0-100)
                normalized['ctr'] = f"{metric['ctr']:.2f}%"
    
    # Handle average positions
    if 'avg_positions' in metric and metric['avg_positions'] is not None:
        if isinstance(metric['avg_positions'], str):
            normalized['avg_positions'] = metric['avg_positions']
        elif isinstance(metric['avg_positions'], (int, float)):
            normalized['avg_positions'] = f"{metric['avg_positions']:.1f}"
    elif 'position' in metric and metric['position'] is not None:
        if isinstance(metric['position'], str):
            normalized['avg_positions'] = metric['position']
        elif isinstance(metric['position'], (int, float)):
            normalized['avg_positions'] = f"{metric['position']:.1f}"
    
    return normalized
