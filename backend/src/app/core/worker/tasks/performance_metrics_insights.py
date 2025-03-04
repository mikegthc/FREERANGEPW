"""
Worker task for generating AI insights for performance metrics.
"""
from typing import Dict, Any, Optional
import json

from arq import Worker
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from loguru import logger

from src.app.core.worker.db import get_db_session
from src.app.models.seo import PerformanceMetrics
from src.app.models.tracked_page import TrackedPage
from src.app.services.ai_service import AIService, PerformanceMetricsInsightRequest

async def generate_performance_metrics_insights(
    ctx: Worker, 
    metrics_id: int,
    mock: bool = False
) -> str:
    """
    Generate AI insights for performance metrics.
    
    Args:
        ctx: ARQ worker context
        metrics_id: ID of the performance metrics
        mock: Whether to use mock data instead of calling the AI service
        
    Returns:
        String message indicating success or failure
    """
    logger.info(f"Starting AI insights generation for performance metrics [metrics_id={metrics_id}]")
    
    try:
        async with get_db_session() as db:
            # Wrap the entire database operation in a transaction
            async with db.begin():
                # Get performance metrics
                performance_metrics = await db.get(PerformanceMetrics, metrics_id)
                if not performance_metrics:
                    logger.error(f"Performance metrics {metrics_id} not found")
                    return f"Error: Performance metrics {metrics_id} not found"
                
                # Get tracked page
                tracked_page = await db.get(TrackedPage, performance_metrics.tracked_page_id)
                if not tracked_page:
                    logger.error(f"Tracked page {performance_metrics.tracked_page_id} not found")
                    return f"Error: Tracked page {performance_metrics.tracked_page_id} not found"
                
                # Generate AI insights
                ai_service = AIService(mock=mock)
                
                # Debug logging
                logger.debug(f"Performance metrics: id={performance_metrics.id}, date={performance_metrics.date}, impressions={performance_metrics.impressions}")
                
                # Parse metrics JSON if it's a string
                additional_metrics = performance_metrics.metrics
                if isinstance(additional_metrics, str):
                    try:
                        additional_metrics = json.loads(additional_metrics)
                        logger.debug(f"Successfully parsed metrics JSON string")
                    except json.JSONDecodeError:
                        logger.warning(f"Failed to parse metrics JSON string: {additional_metrics[:100]}...")
                        additional_metrics = {}
                
                # Convert list to dictionary if needed
                if isinstance(additional_metrics, list):
                    # Convert the list to a dictionary with index keys
                    additional_metrics_dict = {f"metric_{i}": metric for i, metric in enumerate(additional_metrics)}
                    logger.debug(f"Converted metrics list to dictionary with {len(additional_metrics_dict)} items")
                else:
                    additional_metrics_dict = additional_metrics if isinstance(additional_metrics, dict) else {}
                    logger.debug(f"Using metrics dictionary with {len(additional_metrics_dict)} items")
                
                # Prepare request parameters
                language = str(tracked_page.language.value) if hasattr(tracked_page, 'language') and tracked_page.language else "en"
                
                logger.debug(f"Creating request with: url={tracked_page.main_url}, time_period={performance_metrics.date.strftime('%Y-%m-%d')}, language={language}")
                
                # Create request
                request = PerformanceMetricsInsightRequest(
                    url=tracked_page.main_url,
                    time_period=performance_metrics.date.strftime("%Y-%m-%d"),
                    impressions=performance_metrics.impressions,
                    clicks=performance_metrics.clicks,
                    ctr=performance_metrics.ctr,
                    position=performance_metrics.position,
                    additional_metrics=additional_metrics_dict,
                    language=language
                )
                
                try:
                    # Call AI service
                    response = await ai_service.generate_performance_metrics_insights(request)
                    
                    if response.error:
                        logger.error(f"AI service error: {response.error}")
                        return f"Error: AI service failed: {response.error}"
                    
                    # Update performance metrics with AI insights
                    performance_metrics.ai_insights = response.insights
                    # No need for explicit commit here as it will be done by the transaction context manager
                    
                    logger.info(f"Successfully generated AI insights for performance metrics {metrics_id}")
                    return f"Successfully generated AI insights for performance metrics {metrics_id}"
                    
                except Exception as ai_error:
                    logger.error(f"Error generating AI insights: {str(ai_error)}")
                    return f"Error generating AI insights: {str(ai_error)}"
                
    except Exception as e:
        logger.error(f"Error in generate_performance_metrics_insights: {str(e)}")
        return f"Error in generate_performance_metrics_insights: {str(e)}" 