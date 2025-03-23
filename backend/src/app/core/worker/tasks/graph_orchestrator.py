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
from src.app.core.worker.utils import (
    get_deterministic_job_id, 
    get_tracked_pages, 
    get_job_status_safely,
    get_task_status_safely,
    diagnose_redis_key
)
from src.app.core.utils.task_graph import TaskGraph
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.utils.redis_helpers import update_task_status, safe_hmset, safe_hgetall, safe_hset, check_key_type, is_valid_key_type
# Import our common task helpers
from src.app.core.utils.task_helpers import (
    execute_task_with_progress,
    execute_arq_job_with_progress,
    execute_batch_tasks_with_progress,
    update_brief_metadata
)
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
    
    try:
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
        
        # Clear any task status keys
        status_keys = [
            f"brief:{brief_id}:task_chain",  # Legacy key
            f"brief:{brief_id}:task_graph",  # New key
            f"brief_processing_status:{brief_id}",  # Alternative key
            f"task_graph:brief_{brief_id}"  # Graph metadata key
        ]
        
        for key in status_keys:
            if await redis.exists(key):
                try:
                    await redis.delete(key)
                    logger.info(f"Deleted existing status key: {key}")
                except Exception as e:
                    logger.warning(f"Error deleting status key {key}: {str(e)}")
        
        for task_type in task_types:
            task_job_id = get_deterministic_job_id(task_type, brief_id)
            task_key = f"arq:result:{task_job_id}"
            task_status_key = f"task:brief_{brief_id}:{task_type}"
            
            # Add job result key
            keys.append(task_key)
            
            # Also clear any task status keys
            if await redis.exists(task_status_key):
                try:
                    await redis.delete(task_status_key)
                    logger.info(f"Deleted existing task status: {task_status_key}")
                except Exception as e:
                    logger.warning(f"Error deleting task status {task_status_key}: {str(e)}")
        
        # Remove duplicates
        keys = list(set(keys))
        
        if keys:
            logger.info(f"Clearing {len(keys)} job results for brief {brief_id}")
            # Delete keys in batches to avoid blocking Redis for too long
            batch_size = 50
            cleared_count = 0
            
            for i in range(0, len(keys), batch_size):
                batch = keys[i:i + batch_size]
                if batch:
                    try:
                        await redis.delete(*batch)
                        cleared_count += len(batch)
                    except Exception as e:
                        logger.error(f"Error deleting batch of keys: {str(e)}")
            
            return cleared_count
        else:
            logger.info(f"No job results found for brief {brief_id}")
            return 0
    except Exception as e:
        logger.error(f"Error in prepare_for_reprocessing: {str(e)}")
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
        # Create the Redis key using task_graph naming convention instead of task_chain
        status_key = f"brief:{brief_id}:task_graph"
        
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
        
        # Store in Redis in the format expected by the processing-status API using safe helpers
        try:
            # Use our comprehensive helper for better error handling
            await safe_hmset(
                redis=redis,
                key=status_key,
                mapping={
                    "tasks": json.dumps(initial_tasks),
                    "current_task": "initialization",
                    "errors": json.dumps([]),
                    "started_at": now,
                    "updated_at": now
                },
                expire_seconds=86400  # 24 hour TTL
            )
        except Exception as e:
            logger.error(f"Error initializing status in Redis: {str(e)}")
            # Continue despite this error, it's not critical
        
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
        from src.app.core.worker.tasks.content_analyzer_tasks import process_content_analysis_for_graph
        from src.app.core.worker.tasks.keyword_tasks import process_keyword_extraction_for_graph, process_keyword_placement_for_graph
        from src.app.core.worker.tasks.insights_tasks import process_ai_insights_for_graph
        
        # Define background tasks (non-blocking)
        task_graph.add_task("attach_sections", enqueue_attach_sections, redis, brief_id)
        task_graph.add_task("page_performance", enqueue_page_performance, redis, brief_id)
        
        # Define core processing tasks
        task_graph.add_task("tracked_pages", process_tracked_pages_for_graph, redis, brief_id)
        task_graph.add_task("serp_search", process_serp_search_for_graph, redis, brief_id)
        task_graph.add_task("competitor_scraping", process_competitors_for_graph, redis, brief_id)
        task_graph.add_task("content_analysis", process_content_analysis_for_graph, brief_id, redis=redis)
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
                    # Check if the task_key is valid before trying to update it
                    is_valid = await is_valid_key_type(redis, status_key, "hash")
                    if not is_valid:
                        # If key doesn't exist or is wrong type, recreate it
                        logger.warning(f"Status key {status_key} is not a hash or doesn't exist, recreating")
                        # Delete if exists (regardless of type)
                        if await redis.exists(status_key):
                            await redis.delete(status_key)
                            await asyncio.sleep(0.1)  # Small delay to ensure deletion completes
                        
                        # Reinitialize the key with proper hash type
                        await safe_hmset(
                            redis=redis,
                            key=status_key,
                            mapping={
                                "status": "running",
                                "progress": "0",
                                "current_task": "initialization",
                                "tasks": json.dumps(initial_tasks),
                                "started_at": str(datetime.now(UTC).timestamp()),
                                "updated_at": str(datetime.now(UTC).timestamp()),
                                "brief_id": str(brief_id)
                            },
                            expire_seconds=86400  # 24 hour TTL
                        )
                    
                    # Get current task status using task_graph.get_status
                    status = await task_graph.get_status(redis)
                    
                    # Get tasks data from status - no need for additional checking as task_graph.get_status handles this
                    tasks_data = status.get("tasks", {})
                    
                    # Update formatted_tasks and current_task with a helper function
                    def format_tasks_data(tasks_data):
                        """Format task data to be consistent and handle any encoding issues."""
                        formatted = {}
                        for name, details in tasks_data.items():
                            if isinstance(details, dict):
                                formatted[name] = {
                                    k.decode('utf-8') if isinstance(k, bytes) else k: 
                                    v.decode('utf-8') if isinstance(v, bytes) else v 
                                    for k, v in details.items()
                                }
                            else:
                                formatted[name] = details
                        return formatted
                    
                    formatted_tasks = format_tasks_data(tasks_data)
                    
                    # Calculate completed tasks by checking formatted status values
                    completed_tasks = sum(1 for task_data in formatted_tasks.values() 
                                      if isinstance(task_data, dict) and task_data.get("status") == "completed")
                    
                    # Determine current task from running tasks
                    running_tasks = [
                        task_name for task_name, task_data in tasks_data.items()
                        if (b"status" in task_data and task_data[b"status"] == b"running") or
                           ("status" in task_data and task_data["status"] == "running")
                    ]
                    
                    current_task = running_tasks[0] if running_tasks else ""
                    now = str(datetime.now(UTC).timestamp())
                    
                    # Calculate progress
                    progress = int(completed_tasks / total_tasks * 100) if total_tasks > 0 else 0
                    
                    # Use update_task_status for consistent Redis updates
                    await update_task_status(
                        redis=redis,
                        task_key=status_key,
                        status="running",
                        progress=progress,
                        task_name="brief_processing",
                        metadata={
                            "tasks": json.dumps(formatted_tasks),
                            "current_task": current_task,
                            "updated_at": now
                        }
                    )
                    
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
                                        "current_task": current_task,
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
        now = datetime.now(UTC).isoformat()
        
        # Use safe_hmset for the final status update
        try:
            await safe_hmset(
                redis=redis,
                key=status_key,
                mapping={
                    "current_task": "",  # Empty string instead of None
                    "updated_at": now,
                    "progress": "100"
                },
                expire_seconds=86400  # 24 hour TTL
            )
            logger.info("Successfully updated final status in Redis")
        except Exception as redis_error:
            logger.error(f"Final Redis update error: {type(redis_error).__name__}: {str(redis_error)}")
            # Try individual commands as a fallback
            try:
                await safe_hset(redis, status_key, "current_task", "")
                await safe_hset(redis, status_key, "updated_at", now)
                await safe_hset(redis, status_key, "progress", 100)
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
                await safe_hset(redis, status_key, "errors", json.dumps(errors))
            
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
                # Use safe Redis helpers for better error handling
                is_valid, redis_task_status = await check_key_type(
                    redis=redis,
                    key=status_key,
                    expected_type="hash",
                    return_default_if_wrong_type=True
                )
                
                if is_valid and "tasks" in redis_task_status:
                    tasks_value = redis_task_status["tasks"]
                    task_status = json.loads(tasks_value) if tasks_value else {}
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
        
        # Update brief metadata to store completed status
        try:
            async with optimized_transaction_pattern() as session:
                # Query in a short transaction
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if not brief:
                        logger.error(f"Brief {brief_id} not found when marking as completed")
                
                # Prepare metadata
                existing_metadata = {}
                if brief.brief_metadata and isinstance(brief.brief_metadata, dict):
                    existing_metadata = brief.brief_metadata
                
                metadata = {
                    **existing_metadata,
                    "process_completed_at": datetime.now(UTC).isoformat(),
                    "process_completed_with": "success",
                    "process_progress": 100
                }
                
                # Update with a new transaction
                async with session.begin():
                    updated_brief = await session.get(Brief, brief_id)
                    if updated_brief:
                        updated_brief.brief_metadata = metadata
        except Exception as update_error:
            logger.error(f"Error updating brief metadata: {str(update_error)}")
            
        # Update task chain status for the frontend
        now = str(datetime.now(UTC).timestamp())
        await update_task_status(
            redis=redis,
            task_key=status_key,
            status="completed",
            progress=100,
            task_name="brief_processing",
            metadata={
                "current_task": "",
                "updated_at": now,
                "status": "completed"
            }
        )
        
        # When all tasks done, update job progress to 100%
        await job_progress.update_progress(
            job_id=job_id,
            step="completed",
            status="completed",
            message="All processing completed",
            details={"brief_id": brief_id, "progress": 100}
        )
        
        # Store results in Redis with expiration
        try:
            results_key = f"brief_processing_results:{brief_id}"
            # Clear existing results to avoid type errors
            if await redis.exists(results_key):
                await redis.delete(results_key)
            await safe_hmset(redis, results_key, {
                "status": "completed",
                "timestamp": now,
                "tasks_completed": str(completed_tasks),
                "total_tasks": str(total_tasks)
            }, expire_seconds=86400 * 7)  # 7 days TTL
        except Exception as redis_error:
            logger.error(f"Error storing results in Redis: {str(redis_error)}")
        
        return f"Successfully processed brief {brief_id} with {completed_tasks}/{total_tasks} tasks completed"
        
    except Exception as e:
        logger.error(f"Error in task graph execution: {str(e)}")
        
        # Update Redis status to failed - use task_graph naming
        status_key = f"brief:{brief_id}:task_graph"
        now = str(datetime.now(UTC).timestamp())
        
        # Use our helper function for safer Redis operations
        await update_task_status(
            redis=redis,
            task_key=status_key,
            status="failed",
            progress=0,
            task_name="brief_processing",
            metadata={
                "error": str(e),
                "updated_at": now
            }
        )
        
        # Add error details in a separate key to avoid Redis entry size limits
        error_info = [
            {
                "task": "overall_processing",
                "error": str(e),
                "timestamp": now
            }
        ]
        
        # Store error details safely
        try:
            errors_key = f"brief_processing_errors:{brief_id}"
            # Use check_key_type to verify the key type before operations
            is_string, _ = await check_key_type(
                redis=redis,
                key=errors_key,
                expected_type="string",
                delete_if_wrong_type=True
            )
            
            # Store error details as a string value
            await redis.set(errors_key, json.dumps(error_info))
            await redis.expire(errors_key, 86400 * 7)  # 7 days TTL
        except Exception as redis_error:
            logger.error(f"Error storing error details: {str(redis_error)}")
        
        # Update brief metadata with error status
        try:
            async with optimized_transaction_pattern() as session:
                # Query in a short transaction
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if not brief:
                        logger.error(f"Brief {brief_id} not found when updating error status")
                
                # Prepare metadata
                existing_metadata = {}
                if brief and brief.brief_metadata and isinstance(brief.brief_metadata, dict):
                    existing_metadata = brief.brief_metadata
                
                metadata = {
                    **existing_metadata,
                    "process_completed_at": datetime.now(UTC).isoformat(),
                    "process_completed_with": "error",
                    "process_error": str(e)
                }
                
                # Update with a new transaction
                if brief:
                    async with session.begin():
                        updated_brief = await session.get(Brief, brief_id)
                        if updated_brief:
                            updated_brief.brief_metadata = metadata
        except Exception as metadata_error:
            logger.error(f"Error updating brief metadata with error: {str(metadata_error)}")
        
        # Update job progress
        await job_progress.update_progress(
            job_id=job_id,
            step="error",
            status="failed",
            message=f"Processing failed: {str(e)}",
            details={"brief_id": brief_id, "error": str(e)}
        )
        
        return f"Failed to process brief {brief_id}: {str(e)}"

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
    
    # Check if job is already running using our safer method
    job_status = await get_job_status_safely(job_id, redis, default_status="unknown")
    if job_status in ["queued", "in_progress", "started"]:
        logger.info(f"Section attachment job for brief {brief_id} already running with status: {job_status}")
        return f"Job already in queue with status: {job_status}"
    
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
    
    # Check if job is already running using our safer method
    job_status = await get_job_status_safely(job_id, redis, default_status="unknown")
    if job_status in ["queued", "in_progress", "started"]:
        logger.info(f"Page performance job for brief {brief_id} already running with status: {job_status}")
        return f"Job already in queue with status: {job_status}"
    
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