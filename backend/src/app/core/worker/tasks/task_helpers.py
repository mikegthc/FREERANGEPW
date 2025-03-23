"""
Task helpers for standardizing task execution patterns.

This module provides utility functions to handle common task execution patterns,
including background workers, graph tasks, and proper error handling.
"""

import asyncio
import json
from datetime import datetime, UTC
from typing import Any, Dict, Optional, Union, Callable
from loguru import logger
from redis.asyncio import Redis
from arq.worker import Worker

from src.app.core.utils.redis_helpers import update_task_status, safe_hgetall
from src.app.core.worker.utils import get_deterministic_job_id
from src.app.core.worker.constants import WAIT_TIMEOUT, queue_name
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.models.seo import Brief

async def execute_task_with_progress(
    redis: Redis,
    brief_id: int,
    task_name: str,
    task_func: Callable,
    task_args: list = None,
    timeout: int = WAIT_TIMEOUT,
    progress_update_interval: int = 5
) -> Dict[str, Any]:
    """
    Execute a task with progress tracking.
    
    This function provides a standardized pattern for task execution with:
    - Proper Redis status tracking
    - Progress updates
    - Error handling
    - Timeout handling
    - Consistent metadata updates
    
    Args:
        redis: Redis client
        brief_id: ID of the brief to process
        task_name: Name of the task
        task_func: Function to execute
        task_args: Arguments to pass to the function (brief_id will be added as first arg)
        timeout: Maximum execution time in seconds
        progress_update_interval: Seconds between progress updates
        
    Returns:
        Dict[str, Any]: Results of task execution
    """
    args = task_args or []
    task_key = f"task:brief_{brief_id}:{task_name}"
    job_id = get_deterministic_job_id(task_name, brief_id)
    
    # Initialize task status
    await update_task_status(
        redis=redis,
        task_key=task_key,
        status="running",
        progress=0,
        task_name=task_name,
        metadata={"brief_id": brief_id}
    )
    
    try:
        # Progress updater function
        async def update_progress_periodically():
            progress = 10
            while progress < 90:
                await asyncio.sleep(progress_update_interval)
                try:
                    # Increment progress
                    progress += 2
                    progress = min(progress, 89)  # Cap at 89% until complete
                    
                    # Update task status
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="running",
                        progress=progress,
                        task_name=task_name
                    )
                except Exception as e:
                    logger.error(f"Error updating progress for {task_name}: {str(e)}")
        
        # Start progress updater
        progress_task = asyncio.create_task(update_progress_periodically())
        
        # Execute task with timeout
        try:
            all_args = [brief_id] + args
            result = await asyncio.wait_for(
                task_func(*all_args),
                timeout=timeout
            )
            
            # Update task status to completed
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="completed",
                progress=100,
                task_name=task_name,
                result=result
            )
            
            # Update brief metadata
            await update_brief_metadata(
                brief_id=brief_id,
                metadata={
                    f"{task_name}_completed_at": datetime.now(UTC).isoformat(),
                    f"{task_name}_status": "completed",
                    f"{task_name}_result": str(result) if isinstance(result, (str, int, float, bool)) else "completed"
                }
            )
            
            return {
                "status": "completed",
                "message": str(result),
                "brief_id": brief_id
            }
            
        except asyncio.TimeoutError:
            # Handle timeout
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="timeout",
                progress=50,
                task_name=task_name,
                error=f"Task timed out after {timeout}s"
            )
            
            await update_brief_metadata(
                brief_id=brief_id,
                metadata={
                    f"{task_name}_completed_at": datetime.now(UTC).isoformat(),
                    f"{task_name}_status": "timeout",
                    f"{task_name}_error": f"Task timed out after {timeout}s"
                }
            )
            
            return {
                "status": "timeout",
                "message": f"Task timed out after {timeout}s",
                "brief_id": brief_id
            }
        finally:
            # Clean up progress task
            progress_task.cancel()
            try:
                await progress_task
            except asyncio.CancelledError:
                pass
    
    except Exception as e:
        # Handle unexpected errors
        logger.error(f"Error in {task_name} for brief {brief_id}: {str(e)}")
        
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="failed",
            progress=0,
            task_name=task_name,
            error=str(e)
        )
        
        await update_brief_metadata(
            brief_id=brief_id,
            metadata={
                f"{task_name}_completed_at": datetime.now(UTC).isoformat(),
                f"{task_name}_status": "failed",
                f"{task_name}_error": str(e)
            }
        )
        
        return {
            "status": "error",
            "message": str(e),
            "brief_id": brief_id
        }

async def execute_arq_job_with_progress(
    redis: Redis,
    brief_id: int,
    task_name: str,
    job_func_name: str,
    job_args: list = None,
    timeout: int = WAIT_TIMEOUT,
    progress_update_interval: int = 5
) -> Dict[str, Any]:
    """
    Submit an ARQ job and track its progress.
    
    Args:
        redis: Redis client
        brief_id: ID of the brief to process
        task_name: Name of the task for display
        job_func_name: ARQ function name to call
        job_args: Arguments to pass to the function (brief_id will be added as first arg)
        timeout: Maximum wait time in seconds
        progress_update_interval: Seconds between progress updates
        
    Returns:
        Dict[str, Any]: Results of task execution
    """
    args = job_args or []
    task_key = f"task:brief_{brief_id}:{task_name}"
    job_id = get_deterministic_job_id(job_func_name, brief_id)
    
    # Initialize task status
    await update_task_status(
        redis=redis,
        task_key=task_key,
        status="running",
        progress=0,
        task_name=task_name,
        metadata={"brief_id": brief_id}
    )
    
    try:
        # Enqueue ARQ job
        all_args = [brief_id] + args
        job = await redis.enqueue_job(
            job_func_name,
            *all_args,
            _queue_name=queue_name,
            _job_id=job_id
        )
        
        if job is None:
            logger.info(f"{task_name} job for brief {brief_id} already in queue or running")
            # Update status
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="running",
                progress=10,
                task_name=task_name,
                metadata={"message": "Job already in queue"}
            )
            return {"status": "job_already_in_queue", "brief_id": brief_id}
        
        # Progress updater function
        async def update_progress_periodically():
            progress = 10
            while progress < 90:
                await asyncio.sleep(progress_update_interval)
                try:
                    # Check job status
                    job_key = f"arq:job:{job_id}"
                    if await redis.exists(job_key):
                        job_info = await redis.hgetall(job_key)
                        if job_info:
                            status_bytes = job_info.get(b'status', b'')
                            status = status_bytes.decode('utf-8') if isinstance(status_bytes, bytes) else str(status_bytes)
                            
                            if status == 'complete':
                                # Update to 90% when job completes
                                await update_task_status(
                                    redis=redis,
                                    task_key=task_key,
                                    status="running",
                                    progress=90,
                                    task_name=task_name
                                )
                                return
                            elif status == 'failed':
                                # Mark as failed
                                await update_task_status(
                                    redis=redis,
                                    task_key=task_key,
                                    status="failed",
                                    progress=progress,
                                    task_name=task_name
                                )
                                return
                    
                    # Increment progress
                    progress += 2
                    progress = min(progress, 89)  # Cap at 89% until complete
                    
                    # Update task status
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="running",
                        progress=progress,
                        task_name=task_name
                    )
                except Exception as e:
                    logger.error(f"Error updating progress for {task_name}: {str(e)}")
        
        # Start progress updater
        progress_task = asyncio.create_task(update_progress_periodically())
        
        # Wait for job with timeout
        try:
            result = await asyncio.wait_for(job.result(), timeout=timeout)
            
            # Update task status to completed
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="completed",
                progress=100,
                task_name=task_name,
                result=result
            )
            
            # Update brief metadata
            await update_brief_metadata(
                brief_id=brief_id,
                metadata={
                    f"{task_name}_completed_at": datetime.now(UTC).isoformat(),
                    f"{task_name}_status": "completed",
                    f"{task_name}_result": str(result) if isinstance(result, (str, int, float, bool)) else "completed"
                }
            )
            
            return {
                "status": "completed",
                "message": str(result),
                "brief_id": brief_id
            }
            
        except asyncio.TimeoutError:
            # Handle timeout
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="timeout",
                progress=50,
                task_name=task_name,
                error=f"Job timed out after {timeout}s"
            )
            
            await update_brief_metadata(
                brief_id=brief_id,
                metadata={
                    f"{task_name}_completed_at": datetime.now(UTC).isoformat(),
                    f"{task_name}_status": "timeout",
                    f"{task_name}_error": f"Job timed out after {timeout}s"
                }
            )
            
            return {
                "status": "timeout",
                "message": f"Task timed out after {timeout}s",
                "brief_id": brief_id
            }
        finally:
            # Clean up progress task
            progress_task.cancel()
            try:
                await progress_task
            except asyncio.CancelledError:
                pass
    
    except Exception as e:
        # Handle unexpected errors
        logger.error(f"Error in {task_name} for brief {brief_id}: {str(e)}")
        
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="failed",
            progress=0,
            task_name=task_name,
            error=str(e)
        )
        
        await update_brief_metadata(
            brief_id=brief_id,
            metadata={
                f"{task_name}_completed_at": datetime.now(UTC).isoformat(),
                f"{task_name}_status": "failed",
                f"{task_name}_error": str(e)
            }
        )
        
        return {
            "status": "error",
            "message": str(e),
            "brief_id": brief_id
        }

async def update_brief_metadata(brief_id: int, metadata: Dict[str, Any]) -> bool:
    """
    Update a brief's metadata with error handling.
    
    Args:
        brief_id: ID of the brief to update
        metadata: Metadata to update
        
    Returns:
        bool: True if update was successful, False otherwise
    """
    try:
        # Use optimized transaction pattern
        async with optimized_transaction_pattern() as session:
            # Query in a short transaction
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if not brief:
                    logger.error(f"Brief {brief_id} not found")
                    return False
            
            # Prepare metadata
            existing_metadata = {}
            if brief.brief_metadata:
                if isinstance(brief.brief_metadata, dict):
                    existing_metadata = brief.brief_metadata
                elif isinstance(brief.brief_metadata, str):
                    try:
                        existing_metadata = json.loads(brief.brief_metadata)
                    except json.JSONDecodeError:
                        logger.error(f"Failed to parse brief_metadata as JSON: {brief.brief_metadata}")
                else:
                    logger.error(f"Unexpected brief_metadata type: {type(brief.brief_metadata)}")
            
            # Merge metadata
            updated_metadata = {**existing_metadata, **metadata}
            
            # Update with a new transaction
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if brief:
                    brief.brief_metadata = updated_metadata
                    return True
                return False
    except Exception as e:
        logger.error(f"Error updating brief metadata for brief {brief_id}: {str(e)}")
        return False 