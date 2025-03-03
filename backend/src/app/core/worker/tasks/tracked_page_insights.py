"""
Worker task for generating AI insights for tracked pages.
"""
from datetime import datetime, UTC
from typing import Dict, Any, Optional

from arq import Worker
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from loguru import logger

from src.app.core.worker.db import get_db_session
from src.app.models.tracked_page import TrackedPage
from src.app.models.seo import PageSnapshot
from src.app.services.ai_service import AIService, TrackedPageInsightRequest, AIInsightResponse

async def generate_tracked_page_ai_insights(
    ctx: Worker, 
    tracked_page_id: int,
    mock: bool = False
) -> str:
    """
    Generate AI insights for a tracked page.
    
    Args:
        ctx: ARQ worker context
        tracked_page_id: ID of the tracked page
        mock: Whether to use mock data instead of calling the AI service
        
    Returns:
        String message indicating success or failure
    """
    logger.info(f"Starting AI insights generation for tracked page [tracked_page_id={tracked_page_id}]")
    
    try:
        async with get_db_session() as db:
            # Wrap the entire database operation in a transaction
            async with db.begin():
                # Get tracked page
                tracked_page = await db.get(TrackedPage, tracked_page_id)
                if not tracked_page:
                    logger.error(f"Tracked page {tracked_page_id} not found")
                    return f"Error: Tracked page {tracked_page_id} not found"
                
                # Get the latest snapshot
                stmt = select(PageSnapshot).where(
                    PageSnapshot.tracked_page_id == tracked_page_id
                ).order_by(PageSnapshot.scraped_at.desc()).limit(1)
                result = await db.execute(stmt)
                latest_snapshot = result.scalar_one_or_none()
                
                if not latest_snapshot:
                    logger.error(f"No snapshot found for tracked page {tracked_page_id}")
                    return f"Error: No snapshot found for tracked page {tracked_page_id}"
                
                # Generate AI insights
                ai_service = AIService(mock=mock)
                
                # Create request
                request = TrackedPageInsightRequest(
                    url=tracked_page.main_url,
                    title=tracked_page.title or "",
                    description=tracked_page.description or "",
                    content=latest_snapshot.markdown_content or "",
                    language=str(tracked_page.language.value)
                )
                
                try:
                    # Call AI service
                    response = await ai_service.generate_tracked_page_insights(request)
                    
                    if response.error:
                        logger.error(f"AI service error: {response.error}")
                        return f"Error: AI service failed: {response.error}"
                    
                    # Update tracked page with AI insights
                    tracked_page.ai_insights = response.insights
                    # No need for explicit commit here as it will be done by the transaction context manager
                    
                    logger.info(f"Successfully generated AI insights for tracked page {tracked_page_id}")
                    return f"Successfully generated AI insights for tracked page {tracked_page_id}"
                    
                except Exception as ai_error:
                    logger.error(f"Error generating AI insights: {str(ai_error)}")
                    return f"Error generating AI insights: {str(ai_error)}"
                
    except Exception as e:
        logger.error(f"Error in generate_tracked_page_ai_insights: {str(e)}")
        return f"Error in generate_tracked_page_ai_insights: {str(e)}" 