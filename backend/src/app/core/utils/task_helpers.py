"""Task execution helpers for graph-based orchestration.

This module provides standardized patterns for task execution with progress tracking, error handling, and consistent
Redis operations.
"""

import asyncio
import json
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime
from typing import Any, TypeVar

from arq.connections import ArqRedis
from loguru import logger
from redis.asyncio import Redis

from src.app.core.config import settings
from src.app.core.protocols.document import HasAnalysisMetadata
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.utils.redis_helpers import update_task_status
from src.app.core.worker.constants import WAIT_TIMEOUT
from src.app.core.worker.utils import wait_for_job_with_timeout, \
    enqueue_job_with_observability_meta
from src.app.models.seo import Brief, Document
from src.app.utils import get_observation_meta

T = TypeVar("T")
R = TypeVar("R")


async def execute_task_with_progress(
    redis: ArqRedis | Redis,
    task_key: str,
    task_name: str,
    document_id: int,
    task_function: Callable[..., Awaitable[R]],
    function_args: list[Any] | None = None,
    timeout: int = WAIT_TIMEOUT,
    progress_update_interval: int = 5,
    should_update_metadata: bool = False,
    completion_metadata: dict[str, Any] | None = None,
) -> R | dict[str, Any]:
    """Execute a task with consistent progress tracking and error handling.

    Args:
        redis: Redis client
        task_key: Redis key for tracking task status
        task_name: Name of the task for progress tracking
        document_id: ID of the document
        task_function: Async function to execute
        function_args: Positional arguments to pass to the task function
        timeout: Timeout in seconds for task execution
        progress_update_interval: Interval in seconds to update progress
        should_update_metadata: Whether to update brief metadata with result
        completion_metadata: Additional metadata to add to brief on completion

    Returns:
        Any: Result of the task execution
    """
    function_args = function_args or []
    completion_metadata = completion_metadata or {}

    try:
        # Initialize task status
        await update_task_status(redis=redis, task_key=task_key, status="running", progress=0, task_name=task_name)
        await redis.expire(task_key, 86400)  # 24 hours TTL
    except Exception as e:
        logger.error(f"Error initializing Redis task key for {task_name}: {str(e)}")

    try:
        # Execute the task function
        logger.info(f"Starting task {task_name} for document {document_id}")

        # Setup progress update task
        progress = 0
        stop_progress_updates = asyncio.Event()

        async def update_progress_periodically() -> None:
            nonlocal progress
            while not stop_progress_updates.is_set():
                try:
                    # Only increase progress up to 90% during execution
                    if progress < 90:
                        progress += 2
                        progress = min(progress, 89)  # Cap at 89% until complete

                    await update_task_status(
                        redis=redis, task_key=task_key, status="running", progress=progress, task_name=task_name
                    )
                except Exception as e:
                    logger.error(f"Error updating progress for {task_name}: {str(e)}")

                await asyncio.sleep(progress_update_interval)

        # Start progress update task
        progress_task = asyncio.create_task(update_progress_periodically())

        # Execute the task with timeout
        try:
            result = await asyncio.wait_for(task_function(*function_args), timeout=timeout)

            # Stop progress updates
            stop_progress_updates.set()
            try:
                await progress_task
            except asyncio.CancelledError:
                pass

            # Update task status to completed
            await update_task_status(
                redis=redis, task_key=task_key, status="completed", progress=100, task_name=task_name, result=result
            )

            # Determine task status based on result
            status = "completed"
            message = str(result) if result else ""

            if isinstance(result, dict):
                result_status = result.get("status")
                if result_status and result_status in ["error", "failed", "timeout"]:
                    status = result_status
                    message = result.get("message", "")
                elif "error" in message.lower() or "failed" in message.lower():
                    status = "completed_with_warnings"

            # Update brief metadata with completion information if needed
            if should_update_metadata:
                merged_metadata = {
                    f"{task_name}_completed_at": datetime.now(UTC).isoformat(),
                    f"{task_name}_status": status,
                    f"{task_name}_message": message,
                    **completion_metadata,
                }

                # Import the function within this context to avoid shadowing the parameter name
                from src.app.core.utils.task_helpers import update_brief_metadata

                await update_brief_metadata(document_id, merged_metadata)

            return result

        except TimeoutError:
            # Stop progress updates
            stop_progress_updates.set()
            try:
                await progress_task
            except asyncio.CancelledError:
                pass

            error_msg = f"Task {task_name} timed out after {timeout} seconds"
            logger.error(error_msg)

            # Update task status to error
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="timeout",
                progress=progress,
                task_name=task_name,
                error=error_msg,
            )

            return {
                "status": "timeout",
                "message": error_msg,
                "document_id": document_id,
            }
    except Exception as e:
        # Handle any task execution errors
        error_msg = f"Error executing task {task_name}: {str(e)}"
        logger.error(error_msg)

        # Add stack trace for better debugging
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")

        try:
            # Update task status to error
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="failed",
                progress=progress if "progress" in locals() else 0,
                task_name=task_name,
                error=error_msg,
            )
        except Exception as redis_error:
            logger.error(f"Error updating task status: {str(redis_error)}")

        return {"status": "error", "message": error_msg, "document_id": document_id}


async def execute_arq_job_with_progress(
    redis: ArqRedis,
    document_id: int,
    task_name: str,
    job_func_name: str,
    job_args: dict[str, Any] | None = None,
    timeout: int = WAIT_TIMEOUT,
    progress_update_interval: int = 5,
) -> Any:
    """Execute an ARQ job with progress tracking and error handling.

    Args:
        redis: Redis client
        document_id: ID of the document
        task_name: Name of the task for progress tracking
        job_func_name: Name of the ARQ job function
        job_args: Arguments to pass to the job function
        timeout: Timeout in seconds for task execution
        progress_update_interval: Interval in seconds to update progress

    Returns:
        Any: Result of the task execution
    """
    from src.app.core.worker.constants import queue_name
    from src.app.core.worker.utils import get_deterministic_job_id

    if job_args is None:
        job_args = {}

    # Initialize task key for tracking progress
    task_key = f"task:document_{document_id}:{task_name}"

    try:
        # Check if key exists before deleting to avoid creating a "none" type key
        exists = await redis.exists(task_key)
        if exists:
            logger.info(f"Deleting existing task key: {task_key}")
            await redis.delete(task_key)
            # Small delay to ensure deletion propagates in Redis
            await asyncio.sleep(0.1)

        # Initialize task status
        await update_task_status(redis=redis, task_key=task_key, status="running", progress=0, task_name=task_name)
        await redis.expire(task_key, 86400)  # 24 hours TTL
    except Exception as e:
        logger.error(f"Error initializing Redis task key for {task_name}: {str(e)}")

    try:
        # Generate a deterministic job ID
        job_id = get_deterministic_job_id(task_name, document_id)

        # Prepare job arguments - don't automatically add document_id to all jobs
        # This caused problems with functions that don't accept document_id
        all_job_args = job_args.copy() if job_args else {}

        # Enqueue the job
        logger.info(
            f"Enqueuing job {job_func_name} with ID {job_id} for document {document_id}"
        )
        job = await enqueue_job_with_observability_meta(
            redis,
            job_func_name,
            **all_job_args,
            _queue_name=queue_name,
            _job_id=job_id,
        )

        if job is None:
            # Job already exists, retrieve it
            logger.info(f"Job {job_id} already exists, retrieving")
            from arq.jobs import Job

            job = Job(job_id, redis, _queue_name=queue_name)

        # Wait for job completion with progress updates
        progress = 10
        stop_progress_updates = asyncio.Event()

        async def update_progress_periodically() -> None:
            nonlocal progress
            while not stop_progress_updates.is_set():
                try:
                    # Only increase progress up to 90% during execution
                    if progress < 90:
                        progress += 1

                    await update_task_status(
                        redis=redis, task_key=task_key, status="running", progress=progress, task_name=task_name
                    )
                except Exception as e:
                    logger.error(f"Error updating progress for {task_name}: {str(e)}")

                await asyncio.sleep(progress_update_interval)

        # Start progress update task
        progress_task = asyncio.create_task(update_progress_periodically())

        # Wait for job completion with timeout
        try:
            result = await wait_for_job_with_timeout(job, timeout)

            # Stop progress updates
            stop_progress_updates.set()
            await progress_task

            # Update task status to completed
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="completed",
                progress=100,
                task_name=task_name,
                result=json.dumps(result) if result is not None else None,
            )

            return result
        except TimeoutError:
            # Stop progress updates
            stop_progress_updates.set()
            await progress_task

            error_msg = f"Job {job_id} timed out after {timeout} seconds"
            logger.error(error_msg)

            # Update task status to error
            await update_task_status(
                redis=redis, task_key=task_key, status="error", progress=progress, task_name=task_name, error=error_msg
            )

            return {"status": "error", "message": error_msg}
    except Exception as e:
        # Handle any job execution errors
        error_msg = f"Error executing job {job_func_name}: {str(e)}"
        logger.error(error_msg)

        try:
            # Update task status to error
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="error",
                progress=progress if "progress" in locals() else 0,
                task_name=task_name,
                error=error_msg,
            )
        except Exception as redis_error:
            logger.error(f"Error updating task status: {str(redis_error)}")

        return {"status": "error", "message": error_msg}


async def update_brief_metadata(
    document_id: int, metadata: dict[str, Any], redis: Redis | None = None
) -> bool:
    """Update brief metadata with optimized transaction pattern.

    Args:
        document_id: ID of the document
        metadata: Metadata to update or merge

    Returns:
        bool: True if update succeeded, False otherwise
    """
    try:
        async with optimized_transaction_pattern() as session:
            # Step 1: Query data with a short transaction
            async with session.begin():
                document = await session.get(Document, document_id)
                if not document:
                    logger.error(
                        f"Document {document_id} not found when updating metadata"
                    )
                    return False
                if not isinstance(document, HasAnalysisMetadata):
                    logger.error(
                        "Document %s does not support analysis_metadata", document_id
                    )
                    return False
                # Commit happens here, releasing locks

            # Step 2: Prepare data (without holding locks)
            existing_metadata = {}
            if document.analysis_metadata:
                if isinstance(document.analysis_metadata, dict):
                    existing_metadata = document.analysis_metadata
                elif isinstance(document.analysis_metadata, str):
                    # Try to parse it as JSON if it's a string
                    try:
                        existing_metadata = json.loads(document.analysis_metadata)
                    except json.JSONDecodeError:
                        logger.error(
                            f"Failed to parse document.analysis_metadata as JSON: {document.analysis_metadata}"
                        )
                else:
                    logger.error(
                        f"Unexpected document.analysis_metadata type: {type(document.analysis_metadata)}"
                    )

            if "keyword_scoring_weights" in metadata:
                if len(metadata["keyword_scoring_weights"]) != len(settings.KEYWORD_SCORING_WEIGHTS):
                    logger.error("Keyword scoring weights must have the same length as default weights")
                    return False
                metadata["keyword_scoring_weights"] = [
                    w / sum(metadata["keyword_scoring_weights"]) for w in metadata["keyword_scoring_weights"]
                ]
            updated_metadata = {**existing_metadata, **metadata}

            # Step 3: Update database with a new transaction
            async with session.begin():
                # Refresh the document in case it was modified by another transaction
                document = await session.get(Document, document_id)
                if not document:
                    logger.error(
                        f"Document {document_id} not found when updating metadata"
                    )
                    return False
                if not isinstance(document, HasAnalysisMetadata):
                    logger.error(
                        "Document %s does not support analysis_metadata", document_id
                    )
                    return False

                document.analysis_metadata = updated_metadata

            return True
    except Exception as e:
        logger.error(f"Error updating document metadata: {str(e)}")
        return False


async def execute_batch_tasks_with_progress(
    redis: Redis,
    document_id: int,
    task_name: str,
    items: Sequence[T],
    process_item_func: Callable[[T], Awaitable[R]],
    concurrency_limit: int = 5,
    item_name: str = "item",
) -> dict[str, Any]:
    """Execute batch tasks with progress tracking and concurrency control.

    Args:
        redis: Redis client
        document_id: ID of the document
        task_name: Name of the task for progress tracking
        items: List of items to process
        process_item_func: Async function to process each item
        concurrency_limit: Maximum number of concurrent tasks
        item_name: Name of items for logging (e.g., "competitor", "page")

    Returns:
        dict[str, Any]: Results for all items
    """
    # Initialize task key for tracking progress
    task_key = f"task:document_{document_id}:{task_name}"

    try:
        # Check if key exists before deleting to avoid creating a "none" type key
        exists = await redis.exists(task_key)
        if exists:
            logger.info(f"Deleting existing task key: {task_key}")
            await redis.delete(task_key)
            # Small delay to ensure deletion propagates in Redis
            await asyncio.sleep(0.1)

        # Initialize task status
        await update_task_status(redis=redis, task_key=task_key, status="running", progress=0, task_name=task_name)
        await redis.expire(task_key, 86400)  # 24 hours TTL
    except Exception as e:
        logger.error(f"Error initializing Redis task key for {task_name}: {str(e)}")

    if not items:
        logger.warning(f"No {item_name}s found for document {document_id}")
        try:
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="completed",
                progress=100,
                task_name=task_name,
                metadata={"message": f"No {item_name}s found", "end_time": str(datetime.now(UTC).timestamp())},
            )
        except Exception:
            pass
        return {"status": f"no_{item_name}s", "document_id": document_id}

    # Update progress - found items
    try:
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=20,
            task_name=task_name,
            metadata={f"total_{item_name}s": str(len(items))},
        )
    except Exception as redis_error:
        logger.error(f"Redis error updating progress: {str(redis_error)}")

    # Process each item
    results = {}
    completed = 0
    failed = 0
    skipped = 0

    # Process items with a concurrency limit
    max_concurrent = min(concurrency_limit, len(items))
    semaphore = asyncio.Semaphore(max_concurrent)

    async def process_item(item: T) -> None:
        nonlocal completed, failed, skipped

        async with semaphore:
            try:
                # Call the process function
                item_result = await process_item_func(item)

                # Process results
                item_key = f"{item_name}_{getattr(item, 'id', id(item))}"

                if isinstance(item_result, dict) and item_result.get("status") == "skipped":
                    skipped += 1
                    results[item_key] = item_result
                elif isinstance(item_result, dict) and item_result.get("status") in ["error", "failed"]:
                    failed += 1
                    results[item_key] = item_result
                else:
                    completed += 1
                    results[item_key] = {
                        "status": "completed",
                        f"{item_name}_id": getattr(item, "id", id(item)),
                        "result": item_result,
                    }

                # Update progress after each item
                try:
                    progress = int(20 + (completed + failed + skipped) * 70 / len(items))
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="running",
                        progress=min(progress, 90),
                        task_name=task_name,
                        metadata={"completed": str(completed), "failed": str(failed), "skipped": str(skipped)},
                    )
                except Exception as redis_error:
                    logger.error(f"Redis error updating progress: {str(redis_error)}")

            except Exception as e:
                logger.error(f"Failed to process {item_name} {getattr(item, 'id', id(item))}: {str(e)}")
                failed += 1
                results[f"{item_name}_{getattr(item, 'id', id(item))}"] = {
                    "status": "error",
                    "message": str(e),
                    f"{item_name}_id": getattr(item, "id", id(item)),
                }

                # Update progress after each error
                try:
                    progress = int(20 + (completed + failed + skipped) * 70 / len(items))
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="running",
                        progress=min(progress, 90),
                        task_name=task_name,
                        metadata={"completed": str(completed), "failed": str(failed), "skipped": str(skipped)},
                    )
                except Exception as redis_error:
                    logger.error(f"Redis error updating progress: {str(redis_error)}")

    # Process all items concurrently with controlled concurrency
    tasks = [process_item(item) for item in items]
    await asyncio.gather(*tasks)

    # Update progress to 100%
    try:
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="completed",
            progress=100,
            task_name=task_name,
            metadata={
                "end_time": str(datetime.now(UTC).timestamp()),
                "completed": str(completed),
                "failed": str(failed),
                "skipped": str(skipped),
                "total": str(len(items)),
            },
        )
    except Exception as redis_error:
        logger.error(f"Redis error updating final status: {str(redis_error)}")

    # Update brief metadata
    try:
        metadata = {
            f"{task_name}_completed_at": datetime.now(UTC).isoformat(),
            f"{task_name}_stats": {"total": len(items), "completed": completed, "failed": failed, "skipped": skipped},
        }
        await update_brief_metadata(document_id, metadata)
    except Exception as e:
        logger.error(f"Error updating brief metadata for {task_name}: {str(e)}")

    return {
        "status": "completed",
        "document_id": document_id,
        "stats": {
            "total": len(items),
            "completed": completed,
            "failed": failed,
            "skipped": skipped,
        },
        "results": results,
    }
