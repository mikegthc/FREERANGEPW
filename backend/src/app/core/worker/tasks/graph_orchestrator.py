"""
Graph-based orchestrator for brief processing.

This module implements a graph-based approach to brief processing, using the TaskGraph
class to define and execute tasks with dependencies.
"""

import asyncio
from datetime import datetime, UTC
from typing import Dict, Any, List, Optional
import json
from loguru import logger

from arq.worker import Worker, Retry
from sqlalchemy import select
from redis.asyncio import Redis

from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.core.worker.db import get_db_session
from src.app.core.worker.progress import JobProgress
from src.app.core.worker.utils import get_deterministic_job_id, get_tracked_pages
from src.app.core.utils.task_graph import TaskGraph
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.models.seo import Brief
from src.app.core.worker.constants import queue_name, WAIT_TIMEOUT, MAX_RETRIES

async def prepare_for_reprocessing(redis: Redis, brief_id: int) -> int:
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

async def process_brief_with_graph(ctx: Worker, brief_id: int) -> str:
    """
    Process a brief using the graph-based approach.
    
    Args:
        ctx: ARQ worker context
        brief_id: ID of the brief to process
        
    Returns:
        str: Result message
    """
    logger.info(f"🚀 Starting brief processing with graph [brief_id={brief_id}]")
    
    # Get Redis connection from context
    redis = ctx.get('redis')
    if not redis:
        logger.error(f"Redis connection not found in context [brief_id={brief_id}]")
        return "Error: Redis connection not found"
    
    # Initialize progress tracker
    job_id = ctx.get('job_id', f"brief_graph_{brief_id}")
    job_progress = JobProgress(redis)
    
    try:
        # Clear any previous job results for this brief
        cleared_jobs = await prepare_for_reprocessing(redis, brief_id)
        logger.info(f"Cleared {cleared_jobs} previous job results for brief {brief_id}")
        
        # Update initial progress
        await job_progress.update_progress(
            job_id=job_id,
            step="started",
            status="in_progress",
            message="Starting brief processing with graph",
            details={
                "brief_id": brief_id
            }
        )
        
        # Initialize brief status using optimized DB patterns
        async with optimized_transaction_pattern() as session:
            # Step 1: Query data with a short transaction
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief {brief_id} not found")
                # Commit happens here, releasing locks
            
            # Step 2: Prepare data (without holding locks)
            existing_metadata = {}
            if brief.brief_metadata:
                if isinstance(brief.brief_metadata, dict):
                    existing_metadata = brief.brief_metadata
                elif isinstance(brief.brief_metadata, str):
                    # Try to parse it as JSON if it's a string
                    try:
                        existing_metadata = json.loads(brief.brief_metadata)
                    except json.JSONDecodeError:
                        logger.error(f"Failed to parse brief_metadata as JSON: {brief.brief_metadata}")
                else:
                    logger.error(f"Unexpected brief_metadata type: {type(brief.brief_metadata)}")
            
            metadata = {
                **existing_metadata,
                "processing_started_at": datetime.now(UTC).isoformat(),
                "processing_type": "graph-based"
            }
            
            # Step 3: Update database with a new transaction
            async with session.begin():
                # Refresh the brief in case it was modified by another transaction
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief {brief_id} not found")
                
                brief.status = "processing"
                brief.brief_metadata = metadata
        
        # Create task graph
        task_graph = TaskGraph(f"brief_{brief_id}")
        
        # Import task processors
        from src.app.core.worker.tasks.tracked_page_tasks import process_tracked_pages_for_graph
        from src.app.core.worker.tasks.serp_tasks import process_serp_search_for_graph
        from src.app.core.worker.tasks.competitor_tasks import process_competitors_for_graph
        from src.app.core.worker.tasks.page_analysis_tasks import process_content_analysis_for_graph
        from src.app.core.worker.tasks.keyword_tasks import process_keyword_extraction_for_graph, process_keyword_placement_for_graph
        from src.app.core.worker.tasks.insights_tasks import process_ai_insights_for_graph
        
        # Define background tasks (non-blocking)
        task_graph.add_task("attach_sections", enqueue_attach_sections, redis, brief_id)
        task_graph.add_task("page_performance", enqueue_page_performance, redis, brief_id)
        
        # Define core processing tasks
        task_graph.add_task("tracked_pages", process_tracked_pages_for_graph, redis, brief_id)
        task_graph.add_task("serp_search", process_serp_search_for_graph, redis, brief_id)
        task_graph.add_task("competitor_scraping", process_competitors_for_graph, redis, brief_id)
        task_graph.add_task("content_analysis", process_content_analysis_for_graph, redis, brief_id)
        task_graph.add_task("keyword_extraction", process_keyword_extraction_for_graph, redis, brief_id)
        task_graph.add_task("keyword_placement", process_keyword_placement_for_graph, redis, brief_id)
        task_graph.add_task("ai_insights", process_ai_insights_for_graph, redis, brief_id)
        
        # Define dependencies
        task_graph.add_dependency("competitor_scraping", "serp_search")
        task_graph.add_dependency("content_analysis", "competitor_scraping")
        task_graph.add_dependency("content_analysis", "tracked_pages")
        task_graph.add_dependency("keyword_extraction", "content_analysis")
        task_graph.add_dependency("keyword_placement", "keyword_extraction")
        task_graph.add_dependency("ai_insights", "keyword_placement")
        
        # Execute the task graph
        logger.info(f"Executing task graph for brief {brief_id}")
        results = await task_graph.execute(redis)
        
        # Update brief status based on results
        async with optimized_transaction_pattern() as session:
            # Check for errors in results
            errors = []
            for task_name, result in results.items():
                if isinstance(result, Exception):
                    errors.append({
                        "task": task_name,
                        "error": str(result),
                        "timestamp": datetime.now(UTC).isoformat()
                    })
            
            # Determine final status
            status = "completed"
            if errors:
                status = "completed_with_warnings" if len(errors) < 3 else "failed"
            
            # Step 1: Query with a short transaction
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief {brief_id} not found")
                # Commit happens here, releasing locks
            
            # Step 2: Prepare metadata (without holding locks)
            existing_metadata = {}
            if brief.brief_metadata:
                if isinstance(brief.brief_metadata, dict):
                    existing_metadata = brief.brief_metadata
                elif isinstance(brief.brief_metadata, str):
                    # Try to parse it as JSON if it's a string
                    try:
                        existing_metadata = json.loads(brief.brief_metadata)
                    except json.JSONDecodeError:
                        logger.error(f"Failed to parse brief_metadata as JSON: {brief.brief_metadata}")
                else:
                    logger.error(f"Unexpected brief_metadata type: {type(brief.brief_metadata)}")
            
            metadata = {
                **existing_metadata,
                "completed_at": datetime.now(UTC).isoformat(),
                "processing_type": "graph-based",
                "task_graph_results": {
                    k: str(v) if isinstance(v, Exception) else v 
                    for k, v in results.items()
                }
            }
            
            if errors:
                metadata["errors"] = errors
            
            # Step 3: Update with a new transaction
            async with session.begin():
                # Refresh the brief in case it was modified
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief {brief_id} not found")
                
                brief.status = status
                brief.brief_metadata = metadata
                brief.completed_at = datetime.now(UTC) if status in ["completed", "completed_with_warnings"] else None
        
        # Update progress
        await job_progress.update_progress(
            job_id=job_id,
            step="completed",
            status="completed",
            message=f"Brief processing completed with status: {status}",
            details={
                "brief_id": brief_id,
                "errors": errors if errors else [],
                "completed_at": datetime.now(UTC).isoformat()
            }
        )
        
        return f"Brief {brief_id} processing completed with status: {status}"
        
    except Exception as e:
        logger.error(f"Error in graph-based brief processing: {str(e)}")
        
        # Update brief status to failed using optimized DB pattern
        try:
            async with optimized_transaction_pattern() as session:
                # Query with short transaction
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if not brief:
                        logger.error(f"Brief {brief_id} not found")
                    # Commit happens here
                
                if brief:
                    # Prepare metadata
                    existing_metadata = {}
                    if brief.brief_metadata:
                        if isinstance(brief.brief_metadata, dict):
                            existing_metadata = brief.brief_metadata
                        elif isinstance(brief.brief_metadata, str):
                            # Try to parse it as JSON if it's a string
                            try:
                                existing_metadata = json.loads(brief.brief_metadata)
                            except json.JSONDecodeError:
                                logger.error(f"Failed to parse brief_metadata as JSON: {brief.brief_metadata}")
                        else:
                            logger.error(f"Unexpected brief_metadata type: {type(brief.brief_metadata)}")
                    
                    metadata = {
                        **existing_metadata,
                        "error": str(e),
                        "failed_at": datetime.now(UTC).isoformat(),
                        "processing_type": "graph-based"
                    }
                    
                    # Update with new transaction
                    async with session.begin():
                        brief = await session.get(Brief, brief_id)
                        if brief:
                            brief.status = "failed"
                            brief.brief_metadata = metadata
        except Exception as db_error:
            logger.error(f"Failed to update brief status: {str(db_error)}")
        
        # Update progress to failed
        try:
            await job_progress.update_progress(
                job_id=job_id,
                step="failed",
                status="failed",
                message=f"Brief processing failed: {str(e)}",
                details={
                    "brief_id": brief_id,
                    "error": str(e)
                }
            )
        except Exception as progress_error:
            logger.error(f"Failed to update progress: {str(progress_error)}")
        
        raise

# Task functions

async def enqueue_attach_sections(redis: Redis, brief_id: int) -> str:
    """
    Enqueue a job to attach missing sections to a brief without waiting for completion.
    
    Args:
        redis: Redis client
        brief_id: ID of the brief
        
    Returns:
        str: Result message
    """
    logger.info(f"Enqueuing section attachment job for brief {brief_id}")
    
    # Generate a deterministic job ID
    job_id = get_deterministic_job_id("attach_sections", brief_id)
    
    # Enqueue job
    try:
        job = await redis.enqueue_job(
            "attach_missing_sections",
            brief_id,
            _queue_name=queue_name,
            _job_id=job_id
        )
        
        if job is None:
            logger.info(f"Section attachment job for brief {brief_id} already in queue or running")
            return "Job already in queue"
        else:
            logger.info(f"Queued section attachment job for brief {brief_id}")
            return "Job queued"
    except Exception as e:
        logger.error(f"Error enqueuing section attachment job: {str(e)}")
        return f"Error: {str(e)}"

async def enqueue_page_performance(redis: Redis, brief_id: int) -> str:
    """
    Enqueue a job to fetch page performance metrics without waiting for completion.
    
    Args:
        redis: Redis client
        brief_id: ID of the brief
        
    Returns:
        str: Result message
    """
    logger.info(f"Enqueuing page performance job for brief {brief_id}")
    
    # Generate a deterministic job ID
    job_id = get_deterministic_job_id("page_performance", brief_id)
    
    # Enqueue job
    try:
        job = await redis.enqueue_job(
            "fetch_page_performance",
            brief_id,
            _queue_name=queue_name,
            _job_id=job_id
        )
        
        if job is None:
            logger.info(f"Page performance job for brief {brief_id} already in queue or running")
            return "Job already in queue"
        else:
            logger.info(f"Queued page performance job for brief {brief_id}")
            return "Job queued"
    except Exception as e:
        logger.error(f"Error enqueuing page performance job: {str(e)}")
        return f"Error: {str(e)}"