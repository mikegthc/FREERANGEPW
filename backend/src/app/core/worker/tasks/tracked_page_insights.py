"""
Worker task for generating AI insights for tracked pages with technical SEO analysis.
"""
from datetime import datetime, UTC
from typing import Dict, Any, Optional
import json

from arq import Worker
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from loguru import logger

from sqlalchemy.orm import selectinload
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
    Generate AI insights for a tracked page, including technical SEO analysis.
    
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
                ).order_by(PageSnapshot.scraped_at.desc()).options(selectinload(PageSnapshot.headings)).limit(1)
                result = await db.execute(stmt)
                latest_snapshot = result.scalar_one_or_none()
                
                if not latest_snapshot:
                    logger.error(f"No snapshot found for tracked page {tracked_page_id}")
                    return f"Error: No snapshot found for tracked page {tracked_page_id}"
                
                # Debug logging
                logger.debug(f"Snapshot found: id={latest_snapshot.id}, has_markdown_content={hasattr(latest_snapshot, 'markdown_content')}")
                if hasattr(latest_snapshot, 'markdown_content'):
                    content_length = len(latest_snapshot.markdown_content) if latest_snapshot.markdown_content else 0
                    logger.debug(f"Markdown content length: {content_length} chars")
                
                # Collect technical SEO data
                tech_data = {}
                
                # Include page meta data
                tech_data["meta"] = {
                    "title_length": len(tracked_page.title or ""),
                    "description_length": len(tracked_page.description or ""),
                    "has_canonical": hasattr(latest_snapshot, 'canonical_url') and latest_snapshot.canonical_url is not None,
                    "canonical_url": latest_snapshot.canonical_url if hasattr(latest_snapshot, 'canonical_url') else None,
                }
                
                # Include structured data if available
                if hasattr(latest_snapshot, 'structured_data') and latest_snapshot.structured_data:
                    if isinstance(latest_snapshot.structured_data, str):
                        try:
                            structured_data = json.loads(latest_snapshot.structured_data)
                            tech_data["structured_data_types"] = list(structured_data.keys()) if isinstance(structured_data, dict) else []
                        except json.JSONDecodeError:
                            tech_data["structured_data_types"] = []
                    else:
                        tech_data["structured_data_types"] = list(latest_snapshot.structured_data.keys()) if isinstance(latest_snapshot.structured_data, dict) else []
                
                # Include heading structure
                if hasattr(latest_snapshot, 'headings') and latest_snapshot.headings:
                    heading_counts = {
                        "h1": 0, "h2": 0, "h3": 0, "h4": 0, "h5": 0, "h6": 0
                    }
                    
                    for heading in latest_snapshot.headings:
                        if heading.level in heading_counts:
                            heading_counts[heading.level] += 1
                    
                    tech_data["headings"] = heading_counts
                
                # Include image data
                if hasattr(latest_snapshot, 'images') and latest_snapshot.images:
                    tech_data["images"] = {
                        "total_images": len(latest_snapshot.images),
                        "missing_alt": sum(1 for img in latest_snapshot.images if not img.alt_text)
                    }
                
                # Include link data
                if hasattr(latest_snapshot, 'links') and latest_snapshot.links:
                    internal_links = sum(1 for link in latest_snapshot.links if tracked_page.main_url in link.href)
                    external_links = sum(1 for link in latest_snapshot.links if tracked_page.main_url not in link.href)
                    tech_data["links"] = {
                        "total_links": len(latest_snapshot.links),
                        "internal_links": internal_links,
                        "external_links": external_links
                    }
                
                # Also include basic page type and status for compatibility with test script
                if hasattr(tracked_page, 'page_type') and tracked_page.page_type:
                    tech_data["page_type"] = str(tracked_page.page_type.value)
                if hasattr(tracked_page, 'status') and tracked_page.status:
                    tech_data["status"] = str(tracked_page.status.value)
                
                logger.debug(f"Tech data: {tech_data}")
                
                # Generate AI insights
                ai_service = AIService(mock=mock)
                
                # Prepare request parameters
                content = latest_snapshot.markdown_content if hasattr(latest_snapshot, 'markdown_content') else ""
                language = str(tracked_page.language.value) if hasattr(tracked_page, 'language') and tracked_page.language else "en"
                
                logger.debug(f"Creating request with: url={tracked_page.main_url}, title_length={len(tracked_page.title or '')}, content_length={len(content)}, language={language}")
                
                # Create request
                request = TrackedPageInsightRequest(
                    url=tracked_page.main_url,
                    title=tracked_page.title or "",
                    description=tracked_page.description or "",
                    content=content,
                    tech_data=tech_data,
                    language=language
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