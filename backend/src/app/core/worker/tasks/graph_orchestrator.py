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
        
        # Set up initial progress state directly in Redis for frontend
        # Create the Redis key that the processing-status API is looking for
        status_key = f"brief:{brief_id}:task_chain"
        
        # Initialize the task statuses and progress information
        now = datetime.now(UTC).isoformat()
        initial_tasks = {
            "tracked_pages": {"completed": False, "started_at": now, "completed_at": None},
            "serp_search": {"completed": False, "started_at": now, "completed_at": None},
            "competitor_scraping": {"completed": False, "started_at": now, "completed_at": None},
            "content_analysis": {"completed": False, "started_at": now, "completed_at": None},
            "keyword_extraction": {"completed": False, "started_at": now, "completed_at": None},
            "keyword_placement": {"completed": False, "started_at": now, "completed_at": None},
            "ai_insights": {"completed": False, "started_at": now, "completed_at": None},
            "attach_sections": {"completed": False, "started_at": now, "completed_at": None},
            "page_performance": {"completed": False, "started_at": now, "completed_at": None}
        }
        
        # Store in Redis in the format expected by the processing-status API
        pipeline = redis.pipeline()
        pipeline.hset(status_key, "tasks", json.dumps(initial_tasks))
        pipeline.hset(status_key, "current_task", "initialization")
        pipeline.hset(status_key, "errors", json.dumps([]))
        pipeline.hset(status_key, "started_at", now)
        pipeline.hset(status_key, "updated_at", now)
        pipeline.expire(status_key, 86400)  # 24 hour TTL
        await pipeline.execute()
        
        # Update initial progress
        await job_progress.update_progress(
            job_id=job_id,
            step="started",
            status="in_progress",
            message="Starting brief processing with graph",
            details={
                "brief_id": brief_id,
                "progress": 0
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
                "processing_type": "graph-based",
                "processing_progress": {
                    "status": "in_progress",
                    "progress": 0,
                    "current_task": "initialization",
                    "tasks": initial_tasks,
                    "started_at": now,
                    "updated_at": now
                }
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
        
        # Set up task execution tracking
        total_tasks = len(task_graph.tasks)
        completed_tasks = 0
        
        # Monitor task graph execution to update Redis with progress
        async def task_monitor():
            nonlocal completed_tasks
            last_stored_progress = 0
            last_stored_task = "initialization"
            
            while True:
                try:
                    # Get current task status
                    status = await task_graph.get_status(redis)
                    tasks_data = status.get("tasks", {})
                    
                    # Update completed task count - Handle bytes vs string in status values
                    completed_tasks = sum(1 for task_data in tasks_data.values() 
                                        if (b"status" in task_data and task_data[b"status"] == b"completed") or
                                           ("status" in task_data and task_data["status"] == "completed"))
                    
                    # Get current running tasks - Handle bytes vs string in status values
                    running_tasks = [
                        task_name for task_name, task_data in tasks_data.items()
                        if (b"status" in task_data and task_data[b"status"] == b"running") or
                           ("status" in task_data and task_data["status"] == "running")
                    ]
                    
                    # Calculate progress
                    progress = int(completed_tasks / total_tasks * 100) if total_tasks > 0 else 0
                    
                    # Update Redis for processing-status API
                    # Handle both bytes and string task names properly
                    current_task = None
                    if running_tasks:
                        task_name = running_tasks[0]
                        current_task = task_name.decode('utf-8') if isinstance(task_name, bytes) else task_name
                    
                    # Convert task_data to the format expected by the processing-status API
                    formatted_tasks = {}
                    for task_name, task_data in tasks_data.items():
                        # Safe decoding of task_name if needed
                        task_name_str = task_name.decode('utf-8') if isinstance(task_name, bytes) else task_name
                        
                        # Safe handling of status (might be bytes or string)
                        if b"status" in task_data:
                            status_val = task_data[b"status"].decode('utf-8')
                        elif "status" in task_data:
                            status_val = task_data["status"]
                        else:
                            status_val = "pending"
                        
                        # Safe handling of timestamps (might be bytes or string)
                        if b"start_time" in task_data:
                            started_at = task_data[b"start_time"].decode('utf-8')
                        elif "start_time" in task_data:
                            started_at = task_data["start_time"]
                        else:
                            started_at = ""
                        
                        if b"end_time" in task_data:
                            completed_at = task_data[b"end_time"].decode('utf-8')
                        elif "end_time" in task_data:
                            completed_at = task_data["end_time"]
                        else:
                            completed_at = None
                        
                        formatted_tasks[task_name_str] = {
                            "completed": status_val == "completed",
                            "started_at": started_at,
                            "completed_at": completed_at if status_val == "completed" else None
                        }
                    
                    # Update task chain status for the frontend
                    pipeline = redis.pipeline()
                    now = datetime.now(UTC).isoformat()
                    pipeline.hset(status_key, "tasks", json.dumps(formatted_tasks))
                    # Handle None values properly - Redis doesn't accept None
                    current_task_value = current_task if current_task is not None else ""
                    pipeline.hset(status_key, "current_task", current_task_value)
                    pipeline.hset(status_key, "updated_at", now)
                    pipeline.hset(status_key, "progress", progress)
                    try:
                        await pipeline.execute()
                    except Exception as redis_error:
                        logger.error(f"Redis pipeline error: {type(redis_error).__name__}: {str(redis_error)}")
                        # Try to execute commands one by one to identify the problematic command
                        try:
                            await redis.hset(status_key, "tasks", json.dumps(formatted_tasks))
                            await redis.hset(status_key, "current_task", current_task_value)
                            await redis.hset(status_key, "updated_at", now)
                            await redis.hset(status_key, "progress", progress)
                            logger.info("Successfully executed Redis commands individually")
                        except Exception as individual_error:
                            logger.error(f"Individual Redis command error: {type(individual_error).__name__}: {str(individual_error)}")
                            # Don't raise the exception, just continue monitoring
                    
                    # Update job progress
                    await job_progress.update_progress(
                        job_id=job_id,
                        step="processing" if progress < 100 else "completed",
                        status="in_progress" if progress < 100 else "completed",
                        message=f"Processing {current_task or 'tasks'}" if progress < 100 else "Processing completed",
                        details={
                            "brief_id": brief_id,
                            "progress": progress,
                            "current_task": current_task
                        }
                    )
                    
                    # Check if progress has changed significantly (>10% or new task) and update brief metadata
                    if (abs(progress - last_stored_progress) >= 10 or 
                        (current_task and current_task != last_stored_task)):
                        
                        # Update the brief metadata to store current progress
                        try:
                            async with optimized_transaction_pattern() as session:
                                # Step 1: Query data with a short transaction
                                async with session.begin():
                                    brief = await session.get(Brief, brief_id)
                                    if not brief:
                                        logger.error(f"Brief {brief_id} not found when updating progress")
                                        continue
                                
                                # Step 2: Prepare data
                                existing_metadata = {}
                                if brief.brief_metadata:
                                    if isinstance(brief.brief_metadata, dict):
                                        existing_metadata = brief.brief_metadata
                                    elif isinstance(brief.brief_metadata, str):
                                        try:
                                            existing_metadata = json.loads(brief.brief_metadata)
                                        except json.JSONDecodeError:
                                            logger.error(f"Failed to parse brief_metadata as JSON: {brief.brief_metadata}")
                                            continue
                                    else:
                                        logger.error(f"Unexpected brief_metadata type: {type(brief.brief_metadata)}")
                                        continue
                                
                                # Update the processing_progress field
                                metadata = {
                                    **existing_metadata,
                                    "processing_progress": {
                                        "status": "in_progress",
                                        "progress": progress,
                                        "current_task": current_task_value,
                                        "tasks": formatted_tasks,
                                        "started_at": existing_metadata.get("processing_progress", {}).get("started_at", now),
                                        "updated_at": now
                                    }
                                }
                                
                                # Step 3: Update with a new transaction
                                async with session.begin():
                                    brief = await session.get(Brief, brief_id)
                                    if brief:
                                        brief.brief_metadata = metadata
                                
                                # Update stored values
                                last_stored_progress = progress
                                last_stored_task = current_task if current_task else last_stored_task
                                
                                logger.info(f"Updated brief {brief_id} metadata with progress {progress}% for task {current_task}")
                        except Exception as e:
                            logger.error(f"Error updating brief metadata with progress: {str(e)}")
                    
                    # Sleep briefly before checking again
                    await asyncio.sleep(1)
                    
                    # If all tasks are complete, break the loop
                    if completed_tasks >= total_tasks:
                        break
                        
                except Exception as e:
                    # Log error but continue monitoring
                    logger.error(f"Error in task monitor: {str(e)}")
                    await asyncio.sleep(1)
        
        # Start the monitor task
        monitor_task = asyncio.create_task(task_monitor())
        
        # Execute the task graph and get results
        results = await task_graph.execute(redis)
        
        # Wait for monitor task to complete
        await monitor_task
        
        # Update Redis to show 100% completion
        pipeline = redis.pipeline()
        now = datetime.now(UTC).isoformat()
        # Redis doesn't accept None values, so use empty string instead
        pipeline.hset(status_key, "current_task", "")
        pipeline.hset(status_key, "updated_at", now)
        pipeline.hset(status_key, "progress", 100)
        try:
            await pipeline.execute()
        except Exception as redis_error:
            logger.error(f"Final Redis update error: {type(redis_error).__name__}: {str(redis_error)}")
            # Try individual commands
            try:
                await redis.hset(status_key, "current_task", "")
                await redis.hset(status_key, "updated_at", now)
                await redis.hset(status_key, "progress", 100)
                logger.info("Successfully completed final Redis update with individual commands")
            except Exception as individual_error:
                logger.error(f"Individual Redis command error during final update: {str(individual_error)}")
                # Continue with processing - don't let Redis errors fail the whole process
        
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
                
                # Update errors in Redis
                await redis.hset(status_key, "errors", json.dumps(errors))
            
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
            
            # Get final task status from Redis 
            task_status = {}
            try:
                redis_task_status = await redis.hget(status_key, "tasks")
                if redis_task_status:
                    task_status = json.loads(redis_task_status.decode('utf-8') if isinstance(redis_task_status, bytes) else redis_task_status)
            except Exception as e:
                logger.error(f"Error getting task status from Redis: {str(e)}")
            
            metadata = {
                **existing_metadata,
                "completed_at": datetime.now(UTC).isoformat(),
                "processing_type": "graph-based",
                "task_graph_results": {
                    k: str(v) if isinstance(v, Exception) else v 
                    for k, v in results.items()
                },
                "processing_progress": {
                    "status": status,
                    "progress": 100,
                    "current_task": "",
                    "tasks": task_status,
                    "started_at": existing_metadata.get("processing_progress", {}).get("started_at", now),
                    "updated_at": now,
                    "completed_at": now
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
                "completed_at": datetime.now(UTC).isoformat(),
                "progress": 100  # Mark as 100% complete
            }
        )
        
        return f"Brief {brief_id} processing completed with status: {status}"
        
    except Exception as e:
        logger.error(f"Error in graph-based brief processing: {str(e)}")
        
        # Update Redis with error status
        try:
            pipeline = redis.pipeline()
            now = datetime.now(UTC).isoformat()
            error_info = [{"task": "global", "error": str(e), "timestamp": now}]
            pipeline.hset(status_key, "errors", json.dumps(error_info))
            pipeline.hset(status_key, "updated_at", now)
            # Set current_task to empty string instead of None
            pipeline.hset(status_key, "current_task", "")
            # Set progress to 0 to show failure
            pipeline.hset(status_key, "progress", 0)
            try:
                await pipeline.execute()
            except Exception as pipeline_error:
                logger.error(f"Redis pipeline error during error handling: {type(pipeline_error).__name__}: {str(pipeline_error)}")
                # Try individual commands
                try:
                    await redis.hset(status_key, "errors", json.dumps(error_info))
                    await redis.hset(status_key, "updated_at", now)
                    await redis.hset(status_key, "current_task", "")
                    await redis.hset(status_key, "progress", 0)
                except Exception as cmd_error:
                    logger.error(f"Individual Redis command failed during error handling: {str(cmd_error)}")
        except Exception as redis_error:
            logger.error(f"Failed to update Redis with error: {str(redis_error)}")
        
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
                        "processing_type": "graph-based",
                        "processing_progress": {
                            "status": "failed",
                            "progress": 0,
                            "current_task": "",
                            "error": str(e),
                            "started_at": existing_metadata.get("processing_progress", {}).get("started_at", now),
                            "updated_at": now,
                            "failed_at": now
                        }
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
                    "error": str(e),
                    "progress": 0  # Failed at 0% progress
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