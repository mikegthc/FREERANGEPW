import asyncio
from urllib.parse import urlparse
from datetime import datetime, UTC, timedelta
from typing import Optional, Dict, Any, List
import json
import httpx
from bs4 import BeautifulSoup
from loguru import logger
import re
from src.app.models.enums import LanguageEnum
import uvloop
from arq.worker import Worker, Retry
from arq.connections import RedisSettings, create_pool
from serpapi import GoogleSearch
from sqlalchemy import select, insert, case, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.dialects.postgresql import insert as pg_insert
import numpy as np
from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.models.seo import Brief, BriefSection, Keyword, TrackedPage, PageSnapshot, SnapshotHeading, BriefKeyword, SectionTemplate, Placement
from src.app.models.serp import (
    CompetitorHeading,
    CompetitorPage,
    CompetitorSnapshot,
    CompetitorSnapshotKeyword,
    SerpQuery,
    SerpEntry,
    BriefCompetitor
)
from firecrawl import FirecrawlApp
from src.app.services.firecrawl import FirecrawlService
from src.app.services.ai_service import AIService, KeywordExtractionRequest, KeywordGenerationRequest, KeywordEmbeddingRequest, ContentAnalysisRequest, KeywordIntentRequest
from src.app.services.serp_service import SerpService, SerpApiRequest, SerpApiKeywordRequest, SerpApiKeywordResponse
from src.app.services.semrush_service import SemrushService, SemrushKeywordRequest, SemrushKeywordResponse, SemrushKeywordDataRequest
from src.app.core.content_analyzer import ContentAnalyzer
from src.app.core.worker.db import get_db_session
from src.app.core.worker.task_chain import BriefTaskChain
from src.app.core.worker.progress import JobProgress
from src.app.core.worker.utils import get_deterministic_job_id, get_job_timeouts, get_tracked_pages
from src.app.core.worker.tasks.brief_tasks import process_all_ai_insights
from src.app.core.worker.constants import queue_name, WAIT_TIMEOUT, MAX_RETRIES
from src.app.utils import extract_domain

async def prepare_for_reprocessing(redis, brief_id):
    """
    Clear all job results associated with a brief before reprocessing.
    
    Args:
        redis: Redis client
        brief_id: ID of the brief to prepare for reprocessing
        
    Returns:
        int: Number of job results cleared
    """
    logger.info(f"Preparing brief {brief_id} for reprocessing by clearing previous job results")
    
    # Get all job IDs associated with this brief
    job_prefix = f"brief_{brief_id}"
    keys = await redis.keys(f"arq:result:*{job_prefix}*")
    
    # Also clear task-specific job results
    task_types = [
        "serp_search", "tracked_page", "competitor_scrape", 
        "analyze_content", "keyword_placement", "keyword_extraction",
        "competitor_ai_insights", "tracked_page_ai_insights", 
        "performance_metrics_ai_insights"
    ]
    
    for task_type in task_types:
        task_job_id = get_deterministic_job_id(task_type, brief_id)
        task_key = f"arq:result:{task_job_id}"
        keys.append(task_key)
    
    # Remove duplicates
    keys = list(set(keys))
    
    if keys:
        logger.info(f"Clearing {len(keys)} job results for brief {brief_id}")
        await redis.delete(*keys)
        return len(keys)
    else:
        logger.info(f"No job results found for brief {brief_id}")
        return 0

async def process_brief(ctx, brief_id):
    """
    Process a brief and run all required tasks.
    
    Args:
        ctx: ARQ worker context containing Redis connection
        brief_id: The ID of the brief to process
    """
    logger.info(f"🚀 Starting brief processing [brief_id={brief_id}]")
    
    # Debug Redis connection
    logger.info(f"Redis connection in context: {ctx.get('redis', 'Not found')}")
    logger.info(f"Context keys: {list(ctx.keys())}")
    
    task_chain = BriefTaskChain(brief_id)
    job_id = ctx.get('job_id')
    
    # Initialize progress tracker
    job_progress = JobProgress(ctx['redis'])
    
    # Store the Redis connection for reuse
    redis = ctx['redis']
    
    # Check Redis connection and reconnect if needed
    try:
        # Test Redis connection with a ping
        ping_result = await redis.ping()
        logger.info(f"Redis ping result: {ping_result}")
        if not ping_result:
            logger.warning("Redis ping failed, attempting to reconnect")
            # Reconnect logic would go here if needed
    except Exception as e:
        logger.error(f"Redis connection error: {str(e)}")
        # Try to reconnect to Redis
        try:
            redis_settings = RedisSettings(
                host=settings.REDIS_QUEUE_HOST,
                port=settings.REDIS_QUEUE_PORT,
                password=settings.REDIS_PASSWORD if hasattr(settings, 'REDIS_PASSWORD') and settings.REDIS_PASSWORD else None,
                conn_timeout=5,
                conn_retries=10,
                conn_retry_delay=1,
                retry_on_timeout=True
            )
            logger.info(f"Reconnecting to Redis at {settings.REDIS_QUEUE_HOST}:{settings.REDIS_QUEUE_PORT}")
            ctx['redis'] = await create_pool(redis_settings)
            redis = ctx['redis']
            logger.info("Successfully reconnected to Redis")
        except Exception as reconnect_error:
            logger.error(f"Failed to reconnect to Redis: {str(reconnect_error)}")
    
    # Define the queue name to use consistently
    logger.info(f"Using queue name: {queue_name}")
    
    try:
        # Clear any previous job results for this brief
        cleared_jobs = await prepare_for_reprocessing(redis, brief_id)
        logger.info(f"Cleared {cleared_jobs} previous job results for brief {brief_id}")
        
        # Reset task chain state before starting
        logger.info("Resetting task chain state")
        if not await task_chain.reset_state(redis):
            logger.error("Failed to reset task chain state")
            raise RuntimeError("Failed to reset task chain state")
        
        # Update initial progress in Redis - SIMPLIFIED
        try:
            await job_progress.update_progress(
                job_id=job_id,
                step="started",
                status="in_progress",
                message="Starting brief processing",
                details={
                    "brief_id": brief_id
                }
            )
        except Exception as e:
            logger.error(f"Failed to update progress: {str(e)}")
        
        async with get_db_session() as session:
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief {brief_id} not found")
                
                # Initialize processing state with task chain
                brief.status = "processing"
                brief.brief_metadata = {
                    **(brief.brief_metadata or {}),
                    "task_chain": await task_chain.to_dict(redis),
                    "processing_started_at": datetime.now(UTC).isoformat()
                }
                await session.commit()
                logger.info("Brief status updated to processing with task chain initialized")
                
                # First, ensure all section templates are attached as a non-blocking background task
                try:
                    # Generate a deterministic job ID
                    attach_sections_job_id = get_deterministic_job_id("attach_sections", brief_id)
                    
                    # Enqueue job to attach missing sections - no need to defer this operation
                    # as it won't be awaited, so it's naturally non-blocking
                    attach_sections_job = await redis.enqueue_job(
                        "attach_missing_sections",
                        brief_id,
                        _queue_name=queue_name,
                        _job_id=attach_sections_job_id
                    )
                    
                    if attach_sections_job is None:
                        logger.info(f"Section attachment job for brief {brief_id} already in queue or running")
                    else:
                        logger.info(f"Queued section attachment job for brief {brief_id} (background task)")
                    
                    # Important: We do NOT await the section attachment job completion
                    # This ensures it won't block the main workflow
                except Exception as e:
                    logger.warning(f"Error queueing section attachment job: {str(e)}")
                    # Continue with processing even if this fails
                
                # Start page performance task as a properly tracked but non-blocking task
                try:
                    # Generate a deterministic job ID for page performance
                    page_perf_job_id = get_deterministic_job_id("page_performance", brief_id)
                    
                    # Enqueue job to fetch page performance metrics
                    # We don't need to explicitly defer this as we won't be awaiting it
                    page_perf_job = await redis.enqueue_job(
                        "fetch_page_performance",
                        brief_id,
                        _queue_name=queue_name,
                        _job_id=page_perf_job_id
                    )
                    
                    if page_perf_job is None:
                        logger.info(f"Page performance job for brief {brief_id} already in queue or running")
                    else:
                        logger.info(f"Queued page performance job for brief {brief_id} (background task)")
                    
                    # The key difference: We add it to the task chain but mark it complete immediately
                    # This keeps it in the task chain for tracking purposes but doesn't block execution
                    await task_chain.update_task_status(redis, 'page_performance', True)
                    logger.info(f"Marked page performance task as complete in task chain (running in background)")
                except Exception as e:
                    logger.warning(f"Error queueing page performance job: {str(e)}")
                    # Continue with processing even if this fails
                
        # Next, update progress for tracked pages
        await task_chain.set_current_task(redis, 'tracked_pages')
        
        tracked_pages = await get_tracked_pages(brief_id)
        tracked_page_tasks = []
        
        # Update step progress with total tracked pages
        total_tracked_pages = len(tracked_pages)
        await task_chain.update_step_progress(
            redis,
            'tracked_pages',
            'initialization',
            0,
            total_tracked_pages,
            details={"message": f"Found {total_tracked_pages} tracked pages to process"}
        )
        
        for i, tracked_page in enumerate(tracked_pages, 1):
            logger.info(f"Processing tracked page [tracked_page_id={tracked_page.id}]")
            try:
                # Update step progress for current page
                await task_chain.update_step_progress(
                    redis,
                    'tracked_pages',
                    f'page_{tracked_page.id}',
                    i,
                    total_tracked_pages,
                    details={
                        "url": tracked_page.main_url,
                        "message": f"Processing page {i} of {total_tracked_pages}"
                    }
                )
                
                # Safely enqueue job with retry logic
                retry_count = 0
                max_retries = MAX_RETRIES
                job = None
                job_already_queued = False
                
                while retry_count < max_retries and job is None and not job_already_queued:
                    try:
                        # Generate a deterministic job ID
                        tracked_page_job_id = get_deterministic_job_id("tracked_page", tracked_page.id, f"brief_{brief_id}")
                        
                        # Use the stored Redis connection directly
                        job = await redis.enqueue_job(
                            "tracked_page_scrape",
                            tracked_page.id,
                            _queue_name=queue_name,
                            _job_id=tracked_page_job_id
                        )
                        
                        if job is None:
                            logger.info(f"Tracked page job for page {tracked_page.id} already in queue or running")
                            tracked_page_tasks.append(True)
                            job_already_queued = True
                            break
                        else:
                            logger.info(f"Successfully enqueued job for tracked page {tracked_page.id}")
                            tracked_page_tasks.append(job)
                            
                            # Update step progress to show job was queued
                            await task_chain.update_step_progress(
                                redis,
                                'tracked_pages',
                                f'page_{tracked_page.id}',
                                i,
                                total_tracked_pages,
                                details={
                                    "url": tracked_page.main_url,
                                    "message": f"Page {i} queued for processing",
                                    "job_id": tracked_page_job_id
                                }
                            )
                    except Exception as enqueue_error:
                        retry_count += 1
                        logger.error(f"Error enqueueing job (attempt {retry_count}/{max_retries}): {str(enqueue_error)}")
                        await asyncio.sleep(1)
                
                if job is None and not job_already_queued:
                    error_msg = f"Failed to enqueue tracked page scraping for {tracked_page.id} after {max_retries} attempts"
                    logger.error(error_msg)
                    await task_chain.add_error(redis, 'tracked_pages', error_msg)
                    
                    # Update step progress to show error
                    await task_chain.update_step_progress(
                        redis,
                        'tracked_pages',
                        f'page_{tracked_page.id}',
                        i,
                        total_tracked_pages,
                        status="failed",
                        details={
                            "url": tracked_page.main_url,
                            "error": error_msg
                        }
                    )
            except Exception as e:
                error_msg = f"Failed to queue tracked page {tracked_page.id}: {str(e)}"
                logger.error(error_msg)
                await task_chain.add_error(redis, 'tracked_pages', error_msg)
                
                # Update step progress to show error
                await task_chain.update_step_progress(
                    redis,
                    'tracked_pages',
                    f'page_{tracked_page.id}',
                    i,
                    total_tracked_pages,
                    status="failed",
                    details={
                        "url": tracked_page.main_url,
                        "error": error_msg
                    }
                )

        # Wait for tracked pages to complete
        if tracked_page_tasks:
            # Filter out None values and handle placeholder values (True)
            valid_jobs = [job for job in tracked_page_tasks if isinstance(job, object) and not isinstance(job, bool)]
            if valid_jobs:
                tracked_results = await asyncio.gather(*[job.result() for job in valid_jobs], return_exceptions=True)
                
                # Update final status for tracked pages task
                if any(isinstance(result, Exception) for result in tracked_results):
                    failed_pages = [
                        str(result) for result in tracked_results 
                        if isinstance(result, Exception)
                    ]
                    error_msg = f"Some tracked pages failed: {', '.join(failed_pages)}"
                    await task_chain.add_error(redis, 'tracked_pages', error_msg)
                    await task_chain.update_step_progress(
                        redis,
                        'tracked_pages',
                        'completion',
                        total_tracked_pages,
                        total_tracked_pages,
                        status="completed_with_errors",
                        details={"message": error_msg}
                    )
                else:
                    await task_chain.update_step_progress(
                        redis,
                        'tracked_pages',
                        'completion',
                        total_tracked_pages,
                        total_tracked_pages,
                        status="completed",
                        details={"message": "All tracked pages processed successfully"}
                    )
            
            await task_chain.mark_task_complete(redis, 'tracked_pages')

        # Update task chain state in database
        async with get_db_session() as session:
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                brief.brief_metadata["task_chain"] = await task_chain.to_dict(redis)
                await session.commit()

        # Start SERP search
        await task_chain.set_current_task(redis, 'serp_search')
        logger.info(f"Starting SERP search [brief_id={brief_id}]")
        
        try:
            # Safely enqueue SERP job with retry logic
            retry_count = 0
            max_retries = MAX_RETRIES
            serp_job = None
            job_already_queued = False  # Flag to track if job is already in queue
            
            while retry_count < max_retries and serp_job is None and not job_already_queued:
                try:
                    # Generate a deterministic job ID
                    serp_job_id = get_deterministic_job_id("serp_search", brief_id)
                    
                    serp_job = await redis.enqueue_job(
                        "serp_api_search",
                        brief_id,
                        _queue_name=queue_name,  # Use consistent queue name
                        _job_id=serp_job_id
                    )
                    
                    if serp_job is None:
                        # This is not an error - it means the job is already in the queue
                        logger.info(f"SERP search job for brief {brief_id} already in queue or running")
                        # We'll need to wait for it to complete
                        serp_job = True  # Just use a placeholder to indicate we're tracking this
                        job_already_queued = True  # Set flag to indicate job is already queued
                        break  # No need to retry
                    else:
                        logger.info(f"Successfully enqueued SERP job for brief {brief_id}")
                except Exception as enqueue_error:
                    retry_count += 1
                    logger.error(f"Error enqueueing SERP job (attempt {retry_count}/{max_retries}): {str(enqueue_error)}")
                    await asyncio.sleep(1)  # Short delay before retry
            
            # Check if job was successfully enqueued
            if serp_job is None and not job_already_queued:
                error_msg = f"Failed to enqueue SERP search job after {max_retries} attempts"
                logger.error(error_msg)
                await task_chain.add_error(redis, 'serp_search', error_msg)
                
                # Update progress in Redis with error
                try:
                    await job_progress.update_progress(
                        job_id=job_id,
                        step="failed",
                        status="failed",
                        message=f"Failed to start SERP search: {error_msg}",
                        details={
                            "brief_id": brief_id,
                            "errors": (await task_chain.get_task_chain(redis)).get("errors", [])
                        }
                    )
                except Exception as e:
                    logger.error(f"Failed to update progress: {str(e)}")
                
                # Continue with other tasks instead of failing completely
                await task_chain.mark_task_complete(redis, 'serp_search')
                logger.warning("Skipping SERP search due to enqueuing failure, continuing with other tasks")
            else:
                try:
                    # Wait for SERP search to complete
                    if isinstance(serp_job, bool):
                        # This is a placeholder for a job that was already in the queue
                        # We can't wait for its result, so we'll just mark the task as complete
                        logger.info("SERP search was already running, marking task as complete")
                        await task_chain.mark_task_complete(redis, 'serp_search')
                    else:
                        serp_result = await serp_job.result(timeout=WAIT_TIMEOUT)
                        await task_chain.mark_task_complete(redis, 'serp_search')
                        logger.info(f"SERP search completed: {serp_result}")
                    logger.info(f"Process brief will now handle competitor scraping as the central orchestrator")
                except Exception as e:
                    error_msg = f"SERP search job failed: {str(e)}"
                    logger.error(error_msg)
                    await task_chain.add_error(redis, 'serp_search', error_msg)
                    
                    # Update progress in Redis with error
                    try:
                        await job_progress.update_progress(
                            job_id=job_id,
                            step="failed",
                            status="failed",
                            message=f"SERP search failed: {error_msg}",
                            details={
                                "brief_id": brief_id,
                                "errors": (await task_chain.get_task_chain(redis)).get("errors", [])
                            }
                        )
                    except Exception as e:
                        logger.error(f"Failed to update progress: {str(e)}")
                    
                    # Continue with other tasks instead of failing completely
                    await task_chain.mark_task_complete(redis, 'serp_search')
                    logger.warning("SERP search failed, but continuing with other tasks")
            
            # Queue competitor scraping
            await task_chain.set_current_task(redis, 'competitor_scraping')
            
            # Get competitor pages from SERP results
            async with get_db_session() as session:
                stmt = (
                    select(CompetitorPage)
                    .join(BriefCompetitor)
                    .where(BriefCompetitor.brief_id == brief_id)
                )
                result = await session.execute(stmt)
                competitors = result.scalars().all()
                
                logger.info(f"Found {len(competitors)} competitors to process for brief {brief_id}")
                
                competitor_tasks = []
                for competitor in competitors:
                    try:
                        # Safely enqueue competitor job with retry logic
                        retry_count = 0
                        max_retries = MAX_RETRIES
                        job = None
                        job_already_queued = False  # Flag to track if job is already in queue
                        
                        while retry_count < max_retries and job is None and not job_already_queued:
                            try:
                                # Generate a deterministic job ID
                                competitor_job_id = get_deterministic_job_id("competitor_scrape", competitor.id, f"brief_{brief_id}")
                                
                                job = await redis.enqueue_job(
                                    'competitor_page_scrape',
                                    competitor.id,
                                    _queue_name=queue_name,  # Use consistent queue name
                                    _job_id=competitor_job_id
                                )
                                
                                if job is None:
                                    # This is not an error - it means the job is already in the queue
                                    logger.info(f"Competitor scraping job for competitor {competitor.id} already in queue or running")
                                    # We still need to track this job for completion
                                    competitor_tasks.append(True)  # Just add a placeholder to indicate we're tracking this
                                    job_already_queued = True  # Set flag to indicate job is already queued
                                    break  # No need to retry
                                else:
                                    logger.info(f"Successfully enqueued job for competitor {competitor.id}")
                                    competitor_tasks.append(job)
                            except Exception as enqueue_error:
                                retry_count += 1
                                logger.error(f"Error enqueueing competitor job (attempt {retry_count}/{max_retries}): {str(enqueue_error)}")
                                await asyncio.sleep(1)  # Short delay before retry
                        
                        if job is None and not job_already_queued:
                            error_msg = f"Failed to enqueue competitor scraping for {competitor.id} after {max_retries} attempts"
                            logger.error(error_msg)
                            await task_chain.add_error(redis, 'competitor_scraping', error_msg)
                    except Exception as e:
                        error_msg = f"Failed to queue competitor {competitor.id}: {str(e)}"
                        logger.error(error_msg)
                        await task_chain.add_error(redis, 'competitor_scraping', error_msg)

                # Wait for competitor scraping to complete
                if competitor_tasks:
                    # Filter out None values and handle placeholder values (True)
                    valid_jobs = [job for job in competitor_tasks if isinstance(job, object) and not isinstance(job, bool)]
                    if valid_jobs:
                        competitor_results = await asyncio.gather(*[job.result() for job in valid_jobs], return_exceptions=True)
                        
                        if any(isinstance(result, Exception) for result in competitor_results):
                            failed_competitors = [
                                str(result) for result in competitor_results 
                                if isinstance(result, Exception)
                            ]
                            error_msg = f"Some competitor scraping failed: {', '.join(failed_competitors)}"
                            await task_chain.add_error(redis, 'competitor_scraping', error_msg)
                            logger.error(error_msg)
                        else:
                            await task_chain.mark_task_complete(redis, 'competitor_scraping')
                            logger.info("All competitors scraped successfully")
                    else:
                        # All jobs were None or placeholders
                        logger.warning("No valid competitor jobs to process")
                        await task_chain.mark_task_complete(redis, 'competitor_scraping')
                else:
                    await task_chain.mark_task_complete(redis, 'competitor_scraping')
                    logger.info("No competitors to scrape")

                # Start content analysis
                await task_chain.set_current_task(redis, 'content_analysis')
                
                analysis_tasks = []
                
                # Analyze competitor content - FIX: Query for actual snapshot IDs first
                for competitor in competitors:
                    try:
                        # Get the latest snapshot for this competitor page
                        snapshot_query = (
                            select(CompetitorSnapshot)
                            .where(CompetitorSnapshot.competitor_page_id == competitor.id)
                            .order_by(CompetitorSnapshot.scraped_at.desc())
                            .limit(1)
                        )
                        snapshot_result = await session.execute(snapshot_query)
                        snapshot = snapshot_result.scalar_one_or_none()
                        
                        if not snapshot:
                            logger.warning(f"No snapshot found for competitor page {competitor.id}, skipping analysis")
                            continue
                            
                        logger.info(f"Found snapshot {snapshot.id} for competitor page {competitor.id}")
                        
                        # Safely enqueue analysis job with retry logic
                        retry_count = 0
                        max_retries = MAX_RETRIES
                        job = None
                        job_already_queued = False  # Flag to track if job is already in queue
                        
                        while retry_count < max_retries and job is None and not job_already_queued:
                            try:
                                # Generate a deterministic job ID
                                analysis_job_id = get_deterministic_job_id("analyze_content", snapshot.id)
                                
                                job = await redis.enqueue_job(
                                    'analyze_competitor_content',
                                    snapshot.id,  # Use the actual snapshot ID, not competitor.id
                                    _queue_name=queue_name,  # Use consistent queue name
                                    _job_id=analysis_job_id
                                )
                                
                                if job is None:
                                    # This is not an error - it means the job is already in the queue
                                    logger.info(f"Analysis job for snapshot {snapshot.id} already in queue or running")
                                    # We still need to track this job for completion
                                    analysis_tasks.append(True)  # Just add a placeholder to indicate we're tracking this
                                    job_already_queued = True  # Set flag to indicate job is already queued
                                    break  # No need to retry
                                else:
                                    logger.info(f"Successfully enqueued analysis job for snapshot {snapshot.id} (competitor {competitor.id})")
                                    analysis_tasks.append(job)
                            except Exception as enqueue_error:
                                retry_count += 1
                                logger.error(f"Error enqueueing analysis job (attempt {retry_count}/{max_retries}): {str(enqueue_error)}")
                                await asyncio.sleep(1)  # Short delay before retry
                        
                        if job is None and not job_already_queued:
                            error_msg = f"Failed to enqueue content analysis for snapshot {snapshot.id} (competitor {competitor.id}) after {max_retries} attempts"
                            logger.error(error_msg)
                            await task_chain.add_error(redis, 'content_analysis', error_msg)
                    except Exception as e:
                        error_msg = f"Failed to queue analysis for competitor {competitor.id}: {str(e)}"
                        logger.error(error_msg)
                        await task_chain.add_error(redis, 'content_analysis', error_msg)

                # Wait for content analysis to complete
                if analysis_tasks:
                    # Filter out None values and handle placeholder values (True)
                    valid_jobs = [job for job in analysis_tasks if isinstance(job, object) and not isinstance(job, bool)]
                    placeholder_jobs = [job for job in analysis_tasks if isinstance(job, bool)]
                    
                    if valid_jobs:
                        analysis_results = await asyncio.gather(*[job.result() for job in valid_jobs], return_exceptions=True)
                        
                        if any(isinstance(result, Exception) for result in analysis_results):
                            failed_analysis = [
                                str(result) for result in analysis_results 
                                if isinstance(result, Exception)
                            ]
                            error_msg = f"Some content analysis failed: {', '.join(failed_analysis)}"
                            await task_chain.add_error(redis, 'content_analysis', error_msg)
                            logger.error(error_msg)
                        else:
                            await task_chain.mark_task_complete(redis, 'content_analysis')
                            logger.info("All content analysis completed successfully")
                    else:
                        # All jobs were None or placeholders
                        if placeholder_jobs:
                            logger.info(f"All {len(placeholder_jobs)} content analysis jobs were already in queue - marking task as complete")
                        else:
                            logger.warning("No valid analysis jobs to process")
                        await task_chain.mark_task_complete(redis, 'content_analysis')
                else:
                    await task_chain.mark_task_complete(redis, 'content_analysis')
                    logger.info("No content to analyze")

                # Start keyword extraction
                await task_chain.set_current_task(redis, 'keyword_extraction')
                
                # Update progress in Redis
                try:
                    # Get the task chain data
                    task_chain_data = await task_chain.get_task_chain(redis)
                    
                    # Calculate progress percentage
                    progress_percentage = calculate_progress(task_chain_data)
                    
                    # Get errors safely
                    errors = task_chain_data.get("errors", []) if isinstance(task_chain_data, dict) else []
                    
                    # Update progress in Redis
                    await job_progress.update_progress(
                        job_id=f"brief_process_{brief_id}",
                        step="processing",
                        status="in_progress",
                        message=f"Processing brief {brief_id}",
                        details={
                            "progress": progress_percentage,
                            "brief_id": brief_id,
                            "errors": errors
                        }
                    )
                except Exception as e:
                    logger.error(f"Failed to update progress: {str(e)}")
                
                try:
                    keyword_job_id = get_deterministic_job_id("full_keyword_extraction", brief_id)
                    job = await redis.enqueue_job(
                        'extract_keywords',
                        brief_id,
                        _queue_name=queue_name,  # Use consistent queue name
                        _job_id=keyword_job_id
                    )

                    if job is None:
                        logger.warning(f"Failed to enqueue keyword extraction job for brief {brief_id}")
                    else:
                        result = await job.result(timeout=WAIT_TIMEOUT)
                        if isinstance(result, Exception):
                            await task_chain.add_error(redis, 'keyword_extraction', str(result))
                            logger.error(result)
                        else:
                            await task_chain.mark_task_complete(redis, 'keyword_extraction')
                            logger.info("Keyword extraction completed successfully")
                except Exception as e:
                    error_msg = f"Failed to queue keyword extraction for brief {brief_id}: {str(e)}"
                    logger.error(error_msg)
                    await task_chain.add_error(redis, 'keyword_extraction', error_msg)
                            
                                # Start keyword placement analysis
                await task_chain.set_current_task(redis, 'keyword_placement')
                
                try:
                    # Generate a deterministic job ID
                    placement_job_id = get_deterministic_job_id("keyword_placement", brief_id)
                    
                    # Enqueue job for keyword placement analysis
                    placement_job = await redis.enqueue_job(
                        'analyze_and_create_keyword_placements',
                        brief_id,
                        _queue_name=queue_name,
                        _job_id=placement_job_id
                    )
                    
                    if placement_job is None:
                        # Job is already in queue
                        logger.info(f"Keyword placement job for brief {brief_id} already in queue or running")
                        await task_chain.mark_task_complete(redis, 'keyword_placement')
                    else:
                        # Wait for the job to complete
                        placement_result = await placement_job.result(timeout=WAIT_TIMEOUT)
                        logger.info(f"Keyword placement completed: {placement_result}")
                        await task_chain.mark_task_complete(redis, 'keyword_placement')
                except Exception as e:
                    error_msg = f"Keyword placement failed: {str(e)}"
                    logger.error(error_msg)
                    await task_chain.add_error(redis, 'keyword_placement', error_msg)
                    
                    # Continue with other tasks instead of failing completely
                    await task_chain.mark_task_complete(redis, 'keyword_placement')
                    logger.warning("Keyword placement failed, but continuing with other tasks")
                
                # Process AI insights tasks
                await process_all_ai_insights(ctx, brief_id, redis, task_chain, queue_name, WAIT_TIMEOUT)
                
                # Update final status based on task chain state
                task_chain_data = await task_chain.get_task_chain(redis)
                tasks = task_chain_data.get("tasks", {})
                errors = task_chain_data.get("errors", [])
                
                # Check if all tasks are complete (regardless of errors)
                all_tasks_complete = all(status.get("completed", False) for status in tasks.values()) if tasks else False
                
                # Reload the brief to get the most current state
                brief = await session.get(Brief, brief_id)

                # Store final task statuses in brief metadata
                final_task_statuses = {}
                for task_name, task_data in tasks.items():
                    final_task_statuses[task_name] = {
                        "completed": task_data.get("completed", False),
                        "current_step": task_data.get("current_step"),
                        "steps": task_data.get("steps", {}),
                        "started_at": task_data.get("started_at"),
                        "completed_at": task_data.get("completed_at"),
                        "status": "completed" if task_data.get("completed") else "in_progress"
                    }
                
                # Create complete task_chain structure for metadata
                task_chain_for_metadata = await task_chain.to_dict(redis)
                # Ensure the tasks in task_chain have the final status values
                task_chain_for_metadata["tasks"] = final_task_statuses
                
                if all_tasks_complete:
                    # If there are errors, but they're not critical, still mark as completed
                    # We'll store the errors in metadata for reference
                    if errors:
                        logger.warning(f"Brief {brief_id} completed with non-critical errors: {errors}")
                        brief.status = "completed_with_warnings"
                        brief.completed_at = datetime.now(UTC)
                        brief.brief_metadata.update({
                            "completed_at": brief.completed_at.isoformat(),
                            "warnings": errors,
                            "tasks": final_task_statuses,  # Store final task statuses
                            "task_chain": task_chain_for_metadata,  # Store complete task chain with final statuses
                            "current_task": None,  # Clear current task since processing is complete
                            "processing_progress": 100  # Set progress to 100%
                        })
                        
                        # First commit the database changes
                        await session.commit()
                        
                        # Then update final progress in Redis - SIMPLIFIED
                        try:
                            await job_progress.update_progress(
                                job_id=job_id,
                                step="completed_with_warnings",
                                status="completed",
                                message="Brief processing completed with warnings",
                                details={
                                    "brief_id": brief_id,
                                    "warnings": errors,
                                    "completed_at": brief.completed_at.isoformat()
                                }
                            )
                            
                            # Explicitly clean up any sub-jobs that might still be in Redis
                            # This ensures they can be reprocessed if needed
                            for task_id in task_chain.get_all_task_ids():
                                try:
                                    # Handle task IDs with different formats
                                    if '_' in task_id:
                                        parts = task_id.split('_')
                                        if len(parts) >= 2 and parts[-1].isdigit():
                                            # Format: task_type_entity_id
                                            task_type = '_'.join(parts[:-1])
                                            entity_id = int(parts[-1])
                                            task_job_id = get_deterministic_job_id(task_type, entity_id)
                                        else:
                                            # Just use the task_id as is
                                            task_job_id = task_id
                                    else:
                                        # Just use the task_id as is
                                        task_job_id = task_id
                                        
                                    # Remove job result to allow reprocessing
                                    result_key = f"arq:result:{task_job_id}"
                                    await redis.delete(result_key)
                                    logger.info(f"Cleaned up result for task {task_id}: {task_job_id}")
                                except Exception as e:
                                    logger.warning(f"Failed to clean up task {task_id}: {str(e)}")
                        except Exception as e:
                            logger.error(f"Failed to update progress: {str(e)}")
                    else:
                        # No errors, mark as fully completed
                        brief.status = "completed"
                        brief.completed_at = datetime.now(UTC)
                        brief.brief_metadata.update({
                            "completed_at": brief.completed_at.isoformat(),
                            "tasks": final_task_statuses,  # Store final task statuses
                            "task_chain": task_chain_for_metadata,  # Store complete task chain with final statuses
                            "current_task": None,  # Clear current task since processing is complete
                            "processing_progress": 100  # Set progress to 100%
                        })
                        
                        # First commit the database changes
                        await session.commit()
                        
                        # Then update final progress in Redis - SIMPLIFIED
                        try:
                            await job_progress.update_progress(
                                job_id=job_id,
                                step="completed",
                                status="completed",
                                message="Brief processing completed successfully",
                                details={
                                    "brief_id": brief_id,
                                    "completed_at": brief.completed_at.isoformat()
                                }
                            )
                            
                            # Explicitly clean up any sub-jobs that might still be in Redis
                            # This ensures they can be reprocessed if needed
                            for task_id in task_chain.get_all_task_ids():
                                try:
                                    # Handle task IDs with different formats
                                    if '_' in task_id:
                                        parts = task_id.split('_')
                                        if len(parts) >= 2 and parts[-1].isdigit():
                                            # Format: task_type_entity_id
                                            task_type = '_'.join(parts[:-1])
                                            entity_id = int(parts[-1])
                                            task_job_id = get_deterministic_job_id(task_type, entity_id)
                                        else:
                                            # Just use the task_id as is
                                            task_job_id = task_id
                                    else:
                                        # Just use the task_id as is
                                        task_job_id = task_id
                                        
                                    # Remove job result to allow reprocessing
                                    result_key = f"arq:result:{task_job_id}"
                                    await redis.delete(result_key)
                                    logger.info(f"Cleaned up result for task {task_id}: {task_job_id}")
                                except Exception as e:
                                    logger.warning(f"Failed to clean up task {task_id}: {str(e)}")
                        except Exception as e:
                            logger.error(f"Failed to update progress: {str(e)}")
                else:
                    # If there are errors, mark as failed
                    if errors:
                        brief.status = "failed"
                        brief.brief_metadata.update({
                            "error_message": errors[0].get("error"),
                            "tasks": final_task_statuses,  # Store final task statuses
                            "task_chain": task_chain_for_metadata,  # Store complete task chain with final statuses
                            "current_task": None,  # Clear current task since processing failed
                            "processing_progress": calculate_progress(task_chain_data)  # Store final progress
                        })
                        
                        # First commit the database changes
                        await session.commit()
                        
                        # Then update final progress in Redis with error - SIMPLIFIED
                        try:
                            await job_progress.update_progress(
                                job_id=job_id,
                                step="failed",
                                status="failed",
                                message=f"Brief processing failed: {brief.brief_metadata['error_message']}",
                                details={
                                    "brief_id": brief_id,
                                    "errors": errors
                                }
                            )
                            
                            # Explicitly clean up any sub-jobs that might still be in Redis
                            # This ensures they can be reprocessed if needed
                            for task_id in task_chain.get_all_task_ids():
                                try:
                                    # Handle task IDs with different formats
                                    if '_' in task_id:
                                        parts = task_id.split('_')
                                        if len(parts) >= 2 and parts[-1].isdigit():
                                            # Format: task_type_entity_id
                                            task_type = '_'.join(parts[:-1])
                                            entity_id = int(parts[-1])
                                            task_job_id = get_deterministic_job_id(task_type, entity_id)
                                        else:
                                            # Just use the task_id as is
                                            task_job_id = task_id
                                    else:
                                        # Just use the task_id as is
                                        task_job_id = task_id
                                        
                                    # Remove job result to allow reprocessing
                                    result_key = f"arq:result:{task_job_id}"
                                    await redis.delete(result_key)
                                    logger.info(f"Cleaned up result for task {task_id}: {task_job_id}")
                                except Exception as e:
                                    logger.warning(f"Failed to clean up task {task_id}: {str(e)}")
                        except Exception as e:
                            logger.error(f"Failed to update progress: {str(e)}")
                    else:
                        # No errors but not all tasks complete - this is an unexpected state
                        logger.error(f"Brief {brief_id} in unexpected state: Not all tasks complete but no errors recorded")
                        brief.status = "failed"
                        brief.brief_metadata.update({
                            "error_message": "Brief processing incomplete with no specific errors",
                            "tasks": final_task_statuses,  # Store final task statuses
                            "task_chain": task_chain_for_metadata,  # Store complete task chain with final statuses
                            "current_task": None  # Clear current task since processing failed
                        })
                        
                        # Commit the database changes
                        await session.commit()
                
                # Remove the duplicate commit here since we've moved it up into each condition
                # await session.commit()
                
                return f"Brief {brief_id} processing completed with status: {brief.status}"

        except Exception as e:
            error_msg = f"SERP search failed: {str(e)}"
            logger.error(error_msg)
            await task_chain.add_error(redis, 'serp_search', error_msg)
            
            async with get_db_session() as session:
                brief = await session.get(Brief, brief_id)
                brief.status = "failed"
                
                # Get updated task chain data with the error included
                task_chain_data = await task_chain.get_task_chain(redis)
                tasks = task_chain_data.get("tasks", {})
                
                # Prepare final task statuses 
                final_task_statuses = {}
                for task_name, task_data in tasks.items():
                    final_task_statuses[task_name] = {
                        "completed": task_data.get("completed", False),
                        "current_step": task_data.get("current_step"),
                        "steps": task_data.get("steps", {}),
                        "started_at": task_data.get("started_at"),
                        "completed_at": task_data.get("completed_at"),
                        "status": "completed" if task_data.get("completed") else "in_progress"
                    }
                
                # Get the complete task chain dict and ensure it has the final statuses
                task_chain_for_metadata = await task_chain.to_dict(redis)
                task_chain_for_metadata["tasks"] = final_task_statuses
                
                # Update the brief metadata
                brief.brief_metadata.update({
                    "task_chain": task_chain_for_metadata,
                    "tasks": final_task_statuses,
                    "error": error_msg,
                    "failed_at": datetime.now(UTC).isoformat()
                })
                
                await session.commit()
            
            raise

    except Exception as e:
        error_msg = f"Brief processing failed: {str(e)}"
        logger.error(error_msg)
        
        # Update progress in Redis with error - SIMPLIFIED
        try:
            # Handle the case where task_chain is None
            errors = []
            if task_chain:
                try:
                    errors = (await task_chain.get_task_chain(redis)).get("errors", [])
                except Exception as calc_error:
                    logger.error(f"Error getting task chain data: {str(calc_error)}")
            
            await job_progress.update_progress(
                job_id=job_id,
                step="failed",
                status="failed",
                message=error_msg,
                details={
                    "brief_id": brief_id,
                    "errors": errors or [{"task": "process_brief", "error": str(e), "timestamp": datetime.now(UTC).isoformat()}]
                }
            )
        except Exception as e:
            logger.error(f"Failed to update error status: {str(e)}")
        
        # Update brief status in database
        try:
            async with get_db_session() as session:
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if brief:
                        brief.status = "failed"
                        
                        # Get task chain data if possible
                        task_chain_data = {}
                        final_task_statuses = {}
                        
                        if task_chain and redis:
                            try:
                                # Get the task chain data
                                task_chain_data = await task_chain.get_task_chain(redis)
                                tasks = task_chain_data.get("tasks", {})
                                
                                # Prepare final task statuses
                                for task_name, task_data in tasks.items():
                                    final_task_statuses[task_name] = {
                                        "completed": task_data.get("completed", False),
                                        "current_step": task_data.get("current_step"),
                                        "steps": task_data.get("steps", {}),
                                        "started_at": task_data.get("started_at"),
                                        "completed_at": task_data.get("completed_at"),
                                        "status": "completed" if task_data.get("completed") else "in_progress"
                                    }
                                
                                # Get complete task chain with final statuses
                                task_chain_for_metadata = await task_chain.to_dict(redis)
                                task_chain_for_metadata["tasks"] = final_task_statuses
                                
                                # Include in brief metadata
                                brief.brief_metadata = {
                                    **(brief.brief_metadata or {}),
                                    "error_message": error_msg,
                                    "failed_at": datetime.now(UTC).isoformat(),
                                    "task_chain": task_chain_for_metadata,
                                    "tasks": final_task_statuses
                                }
                            except Exception as tc_error:
                                logger.error(f"Failed to get task chain data: {str(tc_error)}")
                                brief.brief_metadata = {
                                    **(brief.brief_metadata or {}),
                                    "error_message": error_msg,
                                    "failed_at": datetime.now(UTC).isoformat()
                                }
                        else:
                            brief.brief_metadata = {
                                **(brief.brief_metadata or {}),
                                "error_message": error_msg,
                                "failed_at": datetime.now(UTC).isoformat()
                            }
                        
                        await session.commit()
        except Exception as db_error:
            logger.error(f"Failed to update brief status: {str(db_error)}")
        
        raise

def calculate_progress(task_chain_data):
    """
    Calculate the progress percentage based on completed tasks in the task chain.
    
    Args:
        task_chain_data: The task chain data dictionary
        
    Returns:
        float: Progress percentage (0-100)
    """
    if not task_chain_data or not isinstance(task_chain_data, dict):
        return 0.0
        
    tasks = task_chain_data.get("tasks", {})
    if not tasks or not isinstance(tasks, dict):
        return 0.0
        
    total_tasks = len(tasks)
    
    if total_tasks == 0:
        return 0.0
        
    completed_tasks = sum(1 for status in tasks.values() if status.get("completed", False))
    
    # Calculate percentage
    progress = (completed_tasks / total_tasks) * 100
    
    # Cap at 100%
    return min(progress, 100.0)

