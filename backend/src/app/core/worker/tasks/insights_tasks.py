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
from redis.asyncio import Redis
from pydantic import BaseModel, Field
from src.app.core.db.database import get_db
from src.app.models.seo import (
    Brief, BriefKeyword, SnapshotHeading, PageSnapshot, 
    Placement, TrackedPage, Keyword, PerformanceMetrics
)
from src.app.models.serp import BriefCompetitor
from src.app.services.ai_service import AIService
from src.app.core.worker.progress import JobProgress
from src.app.core.worker.utils import get_deterministic_job_id, get_job_timeouts, wait_for_job_with_timeout
from src.app.core.worker.db import get_db_session
from src.app.core.worker.constants import HTTP_TIMEOUT, JOB_TIMEOUT, queue_name, WAIT_TIMEOUT
from openai import AsyncOpenAI
from src.app.core.config import settings
from arq.connections import RedisSettings, create_pool
from loguru import logger
from src.app.core.utils.db_optimization import optimized_transaction_pattern


class KeywordPlacementAnalyzer:
    """
    Analyzes and suggests keyword placements for headings in a page.
    """
    
    def __init__(self, use_openai: bool = True):
        """
        Initialize the analyzer.
        
        Args:
            use_openai: Whether to use OpenAI (True) or Dify (False)
        """
        self.use_openai = use_openai
        # Pass mock=True if we're not using OpenAI
        self.ai_service = AIService(mock=not use_openai)
        
    async def analyze_keyword_placements(
        self, 
        keywords: List[Tuple[str, int]], 
        headings: List[Tuple[str, int]]
    ) -> List[Dict[str, Any]]:
        """
        Analyze keyword placements in headlines using AI.
        
        Args:
            keywords: List of tuples (keyword_text, keyword_id)
            headings: List of tuples (heading_text, heading_id)
            
        Returns:
            List of keyword placement suggestions
        """
        if not self.use_openai:
            # Use Dify if configured
            inputs = {
                "keywords": '\n'.join([f"{kw[0]},{kw[1]}" for kw in keywords]),
                "headings": '\n'.join([f"{hd[0]},{hd[1]}" for hd in headings]),
            }
            response = await self.ai_service.call_dify("get_keyword_placements", inputs)
            content = response
        else:
            # Use OpenAI via the AI service
            prompt = f"""You are mapping high-value SEO keywords to webpage headlines for Allianz insurance products. You are given a list of headlines and their ids in tuple format, as well as a list of keywords and their ids in tuple format. Headlines are sorted by their order of occurrence within the webpage, and they are labeled by their level h1-h6. Keywords are sorted based on their value for the SEO manager. 

For each headline, take into account:
- Topic focus and subject matter
- the Consumer journey stage it addresses
- Content hierarchy importance (H1/H2/H3)

STEP 1: MAPPING ALGORITHM
Apply these rules in sequence:
1. Prioritize higher-value keywords for higher level headlines.
2. Assign informational keywords to question-based headlines
3. Match coverage keywords to benefit-focused headlines
4. Ensure even distribution of high-value terms across major sections
5. Limit any single headline with level lower than h2 to max 3 keyword suggestions

STEP 2: OUTPUT FORMAT
headline_id; keyword_id1, keyword_id2, keyword_id3

IMPORTANT:
- Only output the list of keyword IDs, no other text or comments.
- Make sure the suggestions are lists of keyword IDs, not a list of keyword texts.
- Do not apply any markdown nor html formatting or tags. Just plain text according to the given format.
- re-using same keywords for different headlines is discouraged, but tolerated
- make sure every headline has at least 1 suggestion
- Do not leave out any given headlines. The input and output counts should match.

---------------------
HEADLINES: {headings}
KEYWORDS: {keywords}
            """
         
            try:
                # Use the AI service client
                logger.info(f"Making OpenAI API call with timeout of {HTTP_TIMEOUT} seconds")
                # Verify we have a valid client before making the call
                if self.ai_service.client is None:
                    raise Exception("OpenAI client is not initialized. Check if MOCK_API is enabled or if OPENAI_API_KEY is set.")
                    
                completion = await self.ai_service.client.chat.completions.create(
                    messages=[{"role": "user", "content": prompt}], 
                    model=settings.OPENAI_MODEL,
                    # @todo: move to constants
                    max_tokens=5000,
                    temperature=0.1
                )
                content = completion.choices[0].message.content
                logger.info("OpenAI API call completed successfully")
            except asyncio.TimeoutError:
                logger.error(f"OpenAI API call timed out after {HTTP_TIMEOUT} seconds")
                raise Exception(f"OpenAI API timeout after {HTTP_TIMEOUT} seconds")
            except Exception as e:
                logger.error(f"Error in OpenAI API call: {str(e)}")
                raise

        # Parse the response
        recommendations = content.split("\n")
        result = []
        
        for rec in recommendations:
            if ";" in rec:
                parts = rec.split(";")
                headline_id_str = parts[0].strip()
                
                # Convert headline_id to integer
                try:
                    headline_id = int(headline_id_str)
                except ValueError:
                    logger.warning(f"Invalid headline ID: {headline_id_str}, skipping")
                    continue
                
                # Process suggestions
                suggestions = []
                if len(parts) > 1 and parts[1].strip():
                    for kw_id_str in parts[1].split(","):
                        kw_id_str = kw_id_str.strip()
                        if kw_id_str:
                            try:
                                kw_id = int(kw_id_str)
                                suggestions.append(kw_id)
                            except ValueError:
                                logger.warning(f"Invalid keyword ID: {kw_id_str}, skipping")
                
                result.append({
                    "headline_id": headline_id,
                    "suggestions": suggestions
                })
        
        return result

# Define our own KeywordPlacementRequest class since it's not in the AI service
class KeywordPlacementRequest(BaseModel):
    """Request model for keyword placement suggestions."""
    keywords: List[Dict[str, Any]] = Field(..., description="List of keywords with id, text, and score")
    headings: List[Dict[str, Any]] = Field(..., description="List of headings with id, level, text, and position")
    focus_keyword: str = Field(..., description="The focus keyword for the page")
    content: str = Field(..., description="The page content")
    language: str = Field(..., description="The language code")

async def get_keyword_placements(
    brief_id: int,
    db: AsyncSession
) -> List[Dict[str, Any]]:
    """
    Get keyword placement suggestions for a brief.
    
    Args:
        brief_id: ID of the brief
        db: Database session
        
    Returns:
        List of keyword placement suggestions
    """
    # Get brief keywords
    result = await db.execute(
        select(BriefKeyword)
        .where(
            BriefKeyword.brief_id == brief_id,
            BriefKeyword.suggested == True,
            BriefKeyword.is_deleted == False
        )
        .join(Keyword)
        .order_by(Keyword.volume.desc().nullslast())
    )
    brief_keywords = result.scalars().all()
    
    if not brief_keywords:
        logger.warning(f"No keywords found for brief {brief_id}")
        return []
    
    # Get tracked pages
    result = await db.execute(
        select(TrackedPage)
        .where(
            TrackedPage.brief_id == brief_id,
            TrackedPage.is_deleted == False
        )
    )
    tracked_pages = result.scalars().all()
    
    if not tracked_pages:
        logger.warning(f"No tracked pages found for brief {brief_id}")
        return []
    
    # Get the latest snapshot
    result = await db.execute(
        select(PageSnapshot)
        .where(PageSnapshot.tracked_page_id == tracked_pages[0].id)
        .order_by(PageSnapshot.scraped_at.desc())
        .limit(1)
    )
    snapshot = result.scalar_one_or_none()
    
    if not snapshot:
        logger.warning(f"No snapshot found for tracked page {tracked_pages[0].id}")
        return []
    
    # Get headings
    result = await db.execute(
        select(SnapshotHeading)
        .where(SnapshotHeading.snapshot_id == snapshot.id)
        .order_by(SnapshotHeading.position)
    )
    headings = result.scalars().all()
    
    if not headings:
        logger.warning(f"No headings found for snapshot {snapshot.id}")
        return []
    # Prepare data for AI analysis
    keyword_data = []
    for kw in brief_keywords:
        keyword = await kw.awaitable_attrs.keyword
        keyword_data.append((keyword.keyword_text, kw.id))
    
    heading_data = []
    for heading in headings:
        heading_data.append((f"h{heading.level}:{heading.text}", heading.id))
    # Get AI suggestions
    analyzer = KeywordPlacementAnalyzer()
    suggestions = await analyzer.analyze_keyword_placements(keyword_data, heading_data)
    return suggestions

async def create_placements_from_suggestions(
    brief_id: int,
    suggestions: List[Dict[str, Any]],
    db: AsyncSession
) -> int:
    """
    Create placement records from AI suggestions.
    
    Args:
        brief_id: ID of the brief
        suggestions: List of keyword placement suggestions
        db: Database session
        
    Returns:
        Number of placements created
    """
    # Get tracked pages
    result = await db.execute(
        select(TrackedPage)
        .where(
            TrackedPage.brief_id == brief_id,
            TrackedPage.is_deleted == False
        )
    )
    tracked_pages = result.scalars().all()
    
    if not tracked_pages:
        logger.warning(f"No tracked pages found for brief {brief_id}")
        return 0
    
    tracked_page = tracked_pages[0]
    
    # Process each suggestion
    placements_created = 0
    now = datetime.now(UTC)
    
    for suggestion in suggestions:
        heading_id = suggestion["headline_id"]
        
        # Get the heading to verify it exists
        heading = await db.get(SnapshotHeading, heading_id)
        if not heading:
            logger.warning(f"Heading {heading_id} not found, skipping")
            continue
        
        # Process each keyword suggestion for this heading
        for position, keyword_id in enumerate(suggestion["suggestions"]):
            try:
                # Get the brief keyword to verify it exists and get the keyword_id
                brief_keyword = await db.get(BriefKeyword, keyword_id)
                if not brief_keyword:
                    logger.warning(f"Brief keyword {keyword_id} not found, skipping")
                    continue
                
                # Create the placement
                placement = Placement(
                    brief_keyword_id=brief_keyword.id,
                    snapshot_heading_id=heading.id,
                    manual=False,  # AI-suggested
                    tracked_page_id=tracked_page.id,
                    keyword_id=brief_keyword.keyword_id,
                    position=position,
                    date=now
                )
                db.add(placement)
                placements_created += 1
            except Exception as e:
                logger.error(f"Error creating placement for keyword {keyword_id} in heading {heading_id}: {str(e)}")
    
    if placements_created > 0:
        await db.commit()
    
    return placements_created

async def analyze_and_create_keyword_placements(ctx, brief_id, force=False):
    """
    ARQ task to analyze and create keyword placements for a brief.
    
    Args:
        ctx: ARQ worker context
        brief_id: ID of the brief to process
        force: If True, will recalculate placements even if they already exist
        
    Returns:
        String message indicating the result of the operation
    """
    logger.info(f"Starting keyword placement analysis for brief [brief_id={brief_id}, force={force}]")
    
    # Use timeouts from constants.py
    logger.info(f"Using timeouts: job={JOB_TIMEOUT}s, http={HTTP_TIMEOUT}s")
    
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
                suggestions = await asyncio.wait_for(suggestions_task, timeout=HTTP_TIMEOUT)
            except asyncio.TimeoutError:
                error_msg = f"Timeout getting keyword placement suggestions after {HTTP_TIMEOUT} seconds"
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
                
                return f"Error: {error_msg}"
            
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
                
                return f"Warning: No keyword placement suggestions generated for brief {brief_id}"
            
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
            return f"Success: Created {placements_created} keyword placements for brief {brief_id}"
    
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
        
        return f"Error: {error_msg}"

async def process_ai_insights_for_graph(redis: Redis, brief_id: int) -> Dict[str, Any]:
    """
    Process all AI insights for a brief using graph-based approach.
    
    Args:
        redis: Redis client
        brief_id: ID of the brief
        
    Returns:
        Dict[str, Any]: Results for all AI insights
    """
    logger.info(f"Processing AI insights for brief {brief_id}")
    
    # Results container
    results = {
        "tracked_page_insights": {},
        "competitor_insights": {},
        "performance_insights": {}
    }
    
    # Process tracked page insights
    tracked_page_results = await process_tracked_page_insights_for_graph(redis, brief_id)
    results["tracked_page_insights"] = tracked_page_results
    
    # Process competitor insights
    competitor_results = await process_competitor_insights_for_graph(redis, brief_id)
    results["competitor_insights"] = competitor_results
    
    # Process performance insights
    performance_results = await process_performance_insights_for_graph(redis, brief_id)
    results["performance_insights"] = performance_results
    
    # Update brief metadata with consolidated insights
    try:
        async with optimized_transaction_pattern() as session:
            # Step 1: Query with short transaction
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if not brief:
                    logger.error(f"Brief {brief_id} not found when updating insights")
            
            if brief:
                # Step 2: Prepare data
                metadata = {
                    **(brief.brief_metadata or {}),
                    "ai_insights_completed_at": datetime.now(UTC).isoformat(),
                    "ai_insights_summary": {
                        "tracked_pages": len(tracked_page_results.get("results", {})),
                        "competitors": len(competitor_results.get("results", {})),
                        "performance": "completed" if performance_results.get("status") == "success" else "failed"
                    }
                }
                
                # Step 3: Update with new transaction
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if brief:
                        brief.brief_metadata = metadata
    except Exception as e:
        logger.error(f"Error updating brief metadata for AI insights: {str(e)}")
    
    return results

async def process_tracked_page_insights_for_graph(redis: Redis, brief_id: int) -> Dict[str, Any]:
    """Process tracked page insights for a brief."""
    logger.info(f"Processing tracked page insights for brief {brief_id}")
    
    # Get tracked pages using optimized DB pattern
    tracked_pages = []
    
    try:
        async with optimized_transaction_pattern() as session:
            # Query with short transaction
            async with session.begin():
                stmt = (
                    select(TrackedPage)
                    .where(TrackedPage.brief_id == brief_id)
                )
                result = await session.execute(stmt)
                tracked_pages = result.scalars().all()
    except Exception as e:
        logger.error(f"Error querying tracked pages for insights: {str(e)}")
        return {"status": "error", "message": f"Database error: {str(e)}"}
    
    if not tracked_pages:
        logger.warning(f"No tracked pages found for brief {brief_id}")
        return {"status": "no_tracked_pages", "brief_id": brief_id}
    
    # Process each tracked page
    results = {}
    for tracked_page in tracked_pages:
        # Generate deterministic job ID
        job_id = get_deterministic_job_id("tracked_page_insights", tracked_page.id)
        
        # Enqueue job
        try:
            job = await redis.enqueue_job(
                "generate_tracked_page_ai_insights",
                tracked_page.id,
                _queue_name=queue_name,
                _job_id=job_id
            )
            
            if job is None:
                logger.info(f"Insights job for tracked page {tracked_page.id} already in queue")
                results[f"page_{tracked_page.id}"] = {"status": "job_already_in_queue"}
            else:
                # Wait with timeout
                result = await wait_for_job_with_timeout(job, WAIT_TIMEOUT)
                results[f"page_{tracked_page.id}"] = result if result else {"status": "completed", "tracked_page_id": tracked_page.id}
        except Exception as e:
            logger.error(f"Error processing insights for tracked page {tracked_page.id}: {str(e)}")
            results[f"page_{tracked_page.id}"] = {"status": "error", "message": str(e)}
    
    return {"status": "success", "results": results}

async def process_competitor_insights_for_graph(redis: Redis, brief_id: int) -> Dict[str, Any]:
    """Process competitor insights for a brief."""
    logger.info(f"Processing competitor insights for brief {brief_id}")
    
    # Get competitors using optimized DB pattern
    competitors = []
    
    try:
        async with optimized_transaction_pattern() as session:
            # Query with short transaction
            async with session.begin():
                stmt = (
                    select(BriefCompetitor)
                    .where(BriefCompetitor.brief_id == brief_id)
                )
                result = await session.execute(stmt)
                competitors = result.scalars().all()
    except Exception as e:
        logger.error(f"Error querying competitors for insights: {str(e)}")
        return {"status": "error", "message": f"Database error: {str(e)}"}
    
    if not competitors:
        logger.warning(f"No competitors found for brief {brief_id}")
        return {"status": "no_competitors", "brief_id": brief_id}
    
    # Process each competitor
    results = {}
    for competitor in competitors:
        # Generate deterministic job ID
        job_id = get_deterministic_job_id("competitor_insights", competitor.id)
        
        # Enqueue job
        try:
            job = await redis.enqueue_job(
                "generate_competitor_ai_insights",
                competitor.id,
                _queue_name=queue_name,
                _job_id=job_id
            )
            
            if job is None:
                logger.info(f"Insights job for competitor {competitor.id} already in queue")
                results[f"competitor_{competitor.id}"] = {"status": "job_already_in_queue"}
            else:
                # Wait with timeout
                result = await wait_for_job_with_timeout(job, WAIT_TIMEOUT)
                results[f"competitor_{competitor.id}"] = result if result else {"status": "completed", "competitor_id": competitor.id}
        except Exception as e:
            logger.error(f"Error processing insights for competitor {competitor.id}: {str(e)}")
            results[f"competitor_{competitor.id}"] = {"status": "error", "message": str(e)}
    
    return {"status": "success", "results": results}

async def process_performance_insights_for_graph(redis: Redis, brief_id: int) -> Dict[str, Any]:
    """Process performance insights for a brief."""
    logger.info(f"Processing performance insights for brief {brief_id}")
    
    # Get performance metrics using optimized DB pattern
    metrics = None
    
    try:
        async with optimized_transaction_pattern() as session:
            # Query with short transaction
            async with session.begin():
                stmt = (
                    select(PerformanceMetrics)
                    .join(TrackedPage)
                    .where(TrackedPage.brief_id == brief_id)
                    .order_by(PerformanceMetrics.date.desc())
                    .limit(1)
                )
                result = await session.execute(stmt)
                metrics = result.scalar_one_or_none()
    except Exception as e:
        logger.error(f"Error querying performance metrics: {str(e)}")
        return {"status": "error", "message": f"Database error: {str(e)}"}
    
    if not metrics:
        logger.warning(f"No performance metrics found for brief {brief_id}")
        return {"status": "no_metrics", "brief_id": brief_id}
    
    # Generate deterministic job ID
    job_id = get_deterministic_job_id("performance_insights", metrics.id)
    
    # Enqueue job
    try:
        job = await redis.enqueue_job(
            "generate_performance_metrics_insights",
            metrics.id,
            _queue_name=queue_name,
            _job_id=job_id
        )
        
        if job is None:
            logger.info(f"Insights job for metrics {metrics.id} already in queue")
            return {"status": "job_already_in_queue"}
        else:
            # Wait with timeout
            result = await wait_for_job_with_timeout(job, WAIT_TIMEOUT)
            return {"status": "success", "result": result if result else {"status": "completed", "metrics_id": metrics.id}}
    except Exception as e:
        logger.error(f"Error processing performance insights: {str(e)}")
        return {"status": "error", "message": str(e)} 