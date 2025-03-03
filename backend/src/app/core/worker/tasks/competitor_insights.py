"""
Worker task for generating AI insights for competitor snapshots related to a brief.
"""
from typing import Dict, Any, Optional
import json

from arq import Worker
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from loguru import logger

from src.app.core.worker.db import get_db_session
from src.app.models.serp import BriefCompetitor, CompetitorPage, CompetitorSnapshot
from src.app.models.seo import Brief
from src.app.services.ai_service import AIService, CompetitorInsightRequest

async def generate_competitor_insights(
    ctx: Worker, 
    brief_competitor_id: int,
    mock: bool = False
) -> str:
    """
    Generate AI insights for a competitor related to a brief.
    
    Args:
        ctx: ARQ worker context
        brief_competitor_id: ID of the brief competitor
        mock: Whether to use mock data instead of calling the AI service
        
    Returns:
        String message indicating success or failure
    """
    logger.info(f"Starting AI insights generation for brief competitor [brief_competitor_id={brief_competitor_id}]")
    
    try:
        async with get_db_session() as db:
            # Wrap the entire database operation in a transaction
            async with db.begin():
                # Get brief competitor
                brief_competitor = await db.get(BriefCompetitor, brief_competitor_id)
                if not brief_competitor:
                    logger.error(f"Brief competitor {brief_competitor_id} not found")
                    return f"Error: Brief competitor {brief_competitor_id} not found"
                
                # Get competitor page
                competitor_page = await db.get(CompetitorPage, brief_competitor.competitor_page_id)
                if not competitor_page:
                    logger.error(f"Competitor page {brief_competitor.competitor_page_id} not found")
                    return f"Error: Competitor page {brief_competitor.competitor_page_id} not found"
                
                # Get latest snapshot
                query = select(CompetitorSnapshot).where(
                    CompetitorSnapshot.competitor_page_id == competitor_page.id
                ).order_by(CompetitorSnapshot.created_at.desc()).limit(1)
                
                result = await db.execute(query)
                snapshot = result.scalar_one_or_none()
                
                if not snapshot:
                    logger.error(f"No snapshot found for competitor page {competitor_page.id}")
                    return f"Error: No snapshot found for competitor page {competitor_page.id}"
                
                # Debug logging
                logger.debug(f"Snapshot found: id={snapshot.id}, has_markdown_content={hasattr(snapshot, 'markdown_content')}")
                if hasattr(snapshot, 'markdown_content'):
                    content_length = len(snapshot.markdown_content) if snapshot.markdown_content else 0
                    logger.debug(f"Markdown content length: {content_length} chars")
                
                # Generate AI insights
                ai_service = AIService(mock=mock)
                
                # Get the brief to use its language
                brief = await db.get(Brief, brief_competitor.brief_id)
                if not brief:
                    logger.error(f"Brief {brief_competitor.brief_id} not found")
                    return f"Error: Brief {brief_competitor.brief_id} not found"
                
                # Create request
                content = snapshot.markdown_content if hasattr(snapshot, 'markdown_content') else ""
                # Use the brief's language instead of the competitor's language
                language = str(brief.language.value) if hasattr(brief, 'language') and brief.language else "en"
                
                # Add detailed logging about the language
                if hasattr(brief, 'language') and brief.language:
                    logger.info(f"Using language '{language}' from brief (language code: {brief.language.name})")
                else:
                    logger.warning(f"Brief has no language set, defaulting to 'en'")
                
                logger.debug(f"Creating request with: url={competitor_page.url}, domain={competitor_page.domain}, content_length={len(content)}, language={language}")
                
                request = CompetitorInsightRequest(
                    url=competitor_page.url,
                    domain=competitor_page.domain,
                    content=content,
                    language=language
                )
                
                try:
                    # Call AI service
                    response = await ai_service.generate_competitor_insights(request)
                    
                    if response.error:
                        logger.error(f"AI service error: {response.error}")
                        return f"Error: AI service failed: {response.error}"
                    
                    # Update brief competitor with AI insights
                    brief_competitor.ai_insights = response.insights
                    # No need for explicit commit here as it will be done by the transaction context manager
                    
                    logger.info(f"Successfully generated AI insights for brief competitor {brief_competitor_id}")
                    return f"Successfully generated AI insights for brief competitor {brief_competitor_id}"
                    
                except Exception as ai_error:
                    logger.error(f"Error generating AI insights: {str(ai_error)}")
                    return f"Error generating AI insights: {str(ai_error)}"
                
    except Exception as e:
        logger.error(f"Error in generate_competitor_insights: {str(e)}")
        return f"Error in generate_competitor_insights: {str(e)}" 