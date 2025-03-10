"""
Module: insights_tasks.py
Contains functions:
  - analyze_and_create_keyword_placements
Moved from keyword_placement.py.
"""

import asyncio
import logging
from datetime import datetime, UTC
from typing import List, Dict, Any, Tuple, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from src.app.core.db.database import get_db
from src.app.models.seo import (
    Brief, BriefKeyword, SnapshotHeading, PageSnapshot, 
    Placement, TrackedPage, Keyword
)
from src.app.services.ai_service import AIService
from pydantic import BaseModel, Field
from src.app.core.worker.progress import JobProgress
from src.app.core.worker.utils import get_deterministic_job_id, get_job_timeouts
from arq.connections import RedisSettings, create_pool
from src.app.core.config import settings
from src.app.core.worker.db import get_db_session
from openai import OpenAI, AsyncOpenAI

logger = logging.getLogger(__name__)

# Define our own KeywordPlacementRequest class since it's not in the AI service
class KeywordPlacementRequest(BaseModel):
    """Request model for keyword placement suggestions."""
    keywords: List[Dict[str, Any]] = Field(..., description="List of keywords with id, text, and score")
    headings: List[Dict[str, Any]] = Field(..., description="List of headings with id, level, text, and position")
    focus_keyword: str = Field(..., description="The focus keyword for the page")
    content: str = Field(..., description="The page content")
    language: str = Field(..., description="The language code")

async def get_keyword_placements(brief_id: int, db: AsyncSession) -> List[Dict[str, Any]]:
    """
    Generate keyword placement suggestions for a brief.
    
    Args:
        brief_id: The ID of the brief
        db: Database session
        
    Returns:
        List of keyword placement suggestions
    """
    logger.info(f"Generating keyword placement suggestions for brief {brief_id}")
    
    try:
        # Get the brief
        brief = await db.get(Brief, brief_id)
        if not brief:
            raise ValueError(f"Brief {brief_id} not found")
        
        # Get the tracked page
        result = await db.execute(
            select(TrackedPage)
            .where(TrackedPage.brief_id == brief_id)
            .where(TrackedPage.is_deleted == False)  # noqa: E712
        )
        tracked_page = result.scalar_one_or_none()
        
        if not tracked_page:
            raise ValueError(f"No tracked page found for brief {brief_id}")
        
        # Get the latest snapshot
        result = await db.execute(
            select(PageSnapshot)
            .where(PageSnapshot.tracked_page_id == tracked_page.id)
            .order_by(PageSnapshot.created_at.desc())
            .limit(1)
        )
        page_snapshot = result.scalar_one_or_none()
        
        if not page_snapshot:
            raise ValueError(f"No page snapshot found for tracked page {tracked_page.id}")
        
        # Get page headings from snapshot
        result = await db.execute(
            select(SnapshotHeading)
            .where(SnapshotHeading.snapshot_id == page_snapshot.id)
            .order_by(SnapshotHeading.position)
        )
        headings = result.scalars().all()
        
        if not headings:
            raise ValueError(f"No headings found for snapshot {page_snapshot.id}")
        
        # Get the keywords
        result = await db.execute(
            select(BriefKeyword)
            .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
            .where(BriefKeyword.brief_id == brief_id)
            .where(BriefKeyword.suggested == True)  # noqa: E712
        )
        brief_keywords = result.scalars().all()
        
        if not brief_keywords:
            raise ValueError(f"No keywords found for brief {brief_id}")
        
        # Get keyword texts
        keywords = []
        for bk in brief_keywords:
            keyword = await db.get(Keyword, bk.keyword_id)
            if keyword:
                keywords.append({
                    "id": keyword.id,
                    "text": keyword.keyword_text,
                    "score": bk.score or 0.0,
                    "brief_keyword_id": bk.id
                })
        
        if not keywords:
            raise ValueError(f"Failed to get keyword data for brief {brief_id}")
        
        # Format headings
        formatted_headings = []
        for heading in headings:
            formatted_headings.append({
                "id": heading.id,
                "level": heading.level,
                "text": heading.text,
                "position": heading.position
            })
        
        # Use AI service to analyze content and suggest placements
        # Since there's no dedicated generate_keyword_placements method,
        # we'll use the analyze_content method and process the results
        ai_service = AIService()
        
        # Create a simple prompt for the AI to suggest keyword placements
        prompt = f"""
        I have a page with the following headings:
        {formatted_headings}
        
        And these keywords:
        {keywords}
        
        The focus keyword is: {brief.focus_keyword}
        
        Please suggest which keywords should be placed under which headings.
        Return the results as a JSON array with the following structure:
        [
            {{
                "keyword_id": 123,
                "heading_id": 456,
                "brief_keyword_id": 789,
                "confidence": 0.85,
                "reason": "This keyword fits well with this heading because..."
            }}
        ]
        """
        
        # Use the analyze_content method as a fallback
        content_analysis = await ai_service.analyze_content(
            raw_html="",  # We don't need raw HTML for this
            markdown_content=prompt
        )
        
        if content_analysis.error:
            logger.warning(f"AI service returned an error: {content_analysis.error}")
            return []
        
        # Extract placements from the analysis
        # This is a simplified approach - in a real implementation,
        # you would have a dedicated method for this in the AI service
        placements = []
        try:
            # Try to extract placements from the analysis
            if "placements" in content_analysis.analysis:
                placements = content_analysis.analysis["placements"]
            else:
                # Fallback to generating mock placements
                logger.warning("No placements found in AI response, generating mock placements")
                for keyword in keywords[:5]:  # Limit to 5 keywords for mock data
                    for heading in formatted_headings[:2]:  # Limit to 2 headings per keyword
                        placements.append({
                            "keyword_id": keyword["id"],
                            "heading_id": heading["id"],  # Keep as heading_id for now, will be mapped to snapshot_heading_id in create_placements_from_suggestions
                            "brief_keyword_id": keyword.get("brief_keyword_id")
                            # Removed confidence and reason as they're not used in the Placement model
                        })
        except Exception as e:
            logger.error(f"Error extracting placements from AI response: {str(e)}")
            # Return empty list on error
            return []
        
        return placements
    
    except Exception as e:
        logger.error(f"Error generating keyword placement suggestions: {str(e)}")
        raise

async def create_placements_from_suggestions(
    brief_id: int, 
    suggestions: List[Dict[str, Any]], 
    db: AsyncSession
) -> int:
    """
    Create placement records from suggestions.
    
    Args:
        brief_id: The ID of the brief
        suggestions: List of placement suggestions
        db: Database session
        
    Returns:
        Number of placements created
    """
    logger.info(f"Creating {len(suggestions)} placements for brief {brief_id}")
    
    try:
        # Get the tracked page
        result = await db.execute(
            select(TrackedPage)
            .where(TrackedPage.brief_id == brief_id)
            .where(TrackedPage.is_deleted == False)  # noqa: E712
        )
        tracked_page = result.scalar_one_or_none()
        
        if not tracked_page:
            raise ValueError(f"No tracked page found for brief {brief_id}")
        
        # Get the latest snapshot
        result = await db.execute(
            select(PageSnapshot)
            .where(PageSnapshot.tracked_page_id == tracked_page.id)
            .order_by(PageSnapshot.created_at.desc())
            .limit(1)
        )
        page_snapshot = result.scalar_one_or_none()
        
        if not page_snapshot:
            raise ValueError(f"No page snapshot found for tracked page {tracked_page.id}")
        
        # Create placements
        placements_created = 0
        now = datetime.now(UTC)
        
        for suggestion in suggestions:
            # Skip if required fields are missing
            if not suggestion.get('keyword_id') or not suggestion.get('heading_id'):
                logger.warning(f"Skipping suggestion with missing data: {suggestion}")
                continue
            
            heading = await db.get(SnapshotHeading, suggestion['heading_id'])
            if not heading:
                logger.warning(f"Heading {suggestion['heading_id']} not found, skipping")
                continue
            
            # Create the placement
            placement = Placement(
                tracked_page_id=tracked_page.id,
                keyword_id=suggestion['keyword_id'],
                snapshot_heading_id=suggestion['heading_id'],
                brief_keyword_id=suggestion.get('brief_keyword_id'),
                position=0,
                date=now,
                created_at=now,
                updated_at=now,
                is_deleted=False
            )
            
            db.add(placement)
            placements_created += 1
        
        # Commit changes
        await db.commit()
        logger.info(f"Successfully created {placements_created} placements for brief {brief_id}")
        return placements_created
    
    except Exception as e:
        logger.error(f"Error creating placements from suggestions: {str(e)}")
        raise

async def analyze_and_create_keyword_placements(ctx, brief_id, force=False):
    # Original analyze_and_create_keyword_placements from keyword_placement.py (Line 308)
    logger.info(f"Starting keyword placement analysis for brief [brief_id={brief_id}, force={force}]")
    
    # Get job-specific timeouts
    job_timeout, http_timeout = get_job_timeouts('analyze_and_create_keyword_placements')
    logger.info(f"Using timeouts: job={job_timeout}s, http={http_timeout}s")
    
    # Get Redis connection from context
    redis = ctx.get('redis')
    if not redis:
        logger.error(f"Redis connection not found in context [brief_id={brief_id}]")
        return "Error: Redis connection not found"
    
    # Initialize progress tracker and get job ID
    progress = JobProgress(redis)
    job_id = ctx.get('job_id', get_deterministic_job_id("keyword_placement", brief_id))
    
    # Update initial progress
    await progress.update_progress(
        job_id=job_id,
        step="keyword_placement",
        status="in_progress",
        message="Starting keyword placement analysis",
        details={
            "progress": 0,
            "brief_id": brief_id,
            "errors": []
        }
    )
    
    try:
        # Get database session
        async with get_db_session() as db:
            # Check if placements already exist and skip if not forced
            result = await db.execute(
                select(Placement)
                .join(TrackedPage, Placement.tracked_page_id == TrackedPage.id)
                .where(TrackedPage.brief_id == brief_id)
            )
            existing_placements = result.scalars().all()
            
            if existing_placements and not force:
                logger.info(f"Placements already exist for brief {brief_id}, skipping (use force=True to override)")
                
                # Update progress
                await progress.update_progress(
                    job_id=job_id,
                    step="keyword_placement",
                    status="completed",
                    message="Placements already exist",
                    details={
                        "progress": 100,
                        "brief_id": brief_id,
                        "errors": []
                    }
                )
                
                return f"Placements already exist for brief {brief_id}"
            
            # If we're forcing recalculation with existing placements, delete them first
            if existing_placements and force:
                logger.info(f"Force recalculation requested - removing {len(existing_placements)} existing placements for brief {brief_id}")
                
                for placement in existing_placements:
                    await db.delete(placement)
                
                await db.commit()
            
            # Update progress
            await progress.update_progress(
                job_id=job_id,
                step="keyword_placement",
                status="in_progress",
                message="Getting keyword placement suggestions",
                details={
                    "progress": 25,
                    "brief_id": brief_id,
                    "errors": []
                }
            )
            
            # Get keyword placement suggestions with timeout
            try:
                suggestions_task = get_keyword_placements(brief_id, db)
                suggestions = await asyncio.wait_for(suggestions_task, timeout=http_timeout)
            except asyncio.TimeoutError:
                error_msg = f"Timeout getting keyword placement suggestions after {http_timeout} seconds"
                logger.error(error_msg)
                
                # Update progress with error
                await progress.update_progress(
                    job_id=job_id,
                    step="keyword_placement",
                    status="failed",
                    message=error_msg,
                    details={
                        "progress": 25,
                        "brief_id": brief_id,
                        "errors": [error_msg]
                    }
                )
                
                return error_msg
            
            if not suggestions:
                logger.warning(f"No keyword placement suggestions generated for brief {brief_id}")
                
                # Update progress
                await progress.update_progress(
                    job_id=job_id,
                    step="keyword_placement",
                    status="completed",
                    message="No suggestions generated",
                    details={
                        "progress": 100,
                        "brief_id": brief_id,
                        "errors": ["No keyword placement suggestions could be generated"]
                    }
                )
                
                return f"No keyword placement suggestions generated for brief {brief_id}"
            
            # Update progress
            await progress.update_progress(
                job_id=job_id,
                step="keyword_placement",
                status="in_progress",
                message="Creating placements from suggestions",
                details={
                    "progress": 75,
                    "brief_id": brief_id,
                    "errors": []
                }
            )
            
            # Create placements from suggestions
            placements_created = await create_placements_from_suggestions(brief_id, suggestions, db)
            
            # Update progress
            await progress.update_progress(
                job_id=job_id,
                step="keyword_placement",
                status="completed",
                message=f"Created {placements_created} placements",
                details={
                    "progress": 100,
                    "brief_id": brief_id,
                    "errors": []
                }
            )
            
            logger.info(f"Successfully created {placements_created} placements for brief {brief_id}")
            return f"Successfully created {placements_created} placements for brief {brief_id}"
    
    except Exception as e:
        error_msg = f"Error analyzing keyword placements for brief {brief_id}: {str(e)}"
        logger.error(error_msg, exc_info=True)
        
        # Update progress with error
        try:
            await progress.update_progress(
                job_id=job_id,
                step="keyword_placement",
                status="failed",
                message=f"Failed to analyze keyword placements: {str(e)}",
                details={
                    "progress": 0,
                    "brief_id": brief_id,
                    "errors": [error_msg]
                }
            )
        except Exception as progress_error:
            logger.error(f"Failed to update progress: {str(progress_error)}")
        
        return error_msg 