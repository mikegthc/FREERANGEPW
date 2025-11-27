"""Graph-based orchestrator for brief processing.

This module implements a graph-based approach to brief processing, using the TaskGraph class to define and execute tasks
with dependencies.
"""

import asyncio
import json
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from arq.connections import ArqRedis
from langfuse import observe
from loguru import logger
from redis.asyncio import Redis
from sqlalchemy import select

from src.app.core.exceptions.generation_exceptions import GenerationFailedError
from src.app.core.utils.common import get_nested
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.utils.redis_helpers import (
    check_key_type,
    safe_hmset,
    safe_hset,
    update_task_status,
)
from src.app.core.utils.task_graph import TaskGraph

# Import our common task helpers
from src.app.core.worker.constants import queue_name
from src.app.core.worker.progress import JobProgress
from src.app.core.worker.tasks.document_tasks_generic import (
    process_ai_insights_generic,
    process_competitor_scraping_generic,
    process_keyword_extraction_generic,
    process_semrush_data_generic,
    process_serp_search_generic,
)
from src.app.core.worker.utils import (
    get_deterministic_job_id,
    get_job_status_safely,
    is_valid_key_type,
)
from src.app.models.seo import Brief, CompetitorAnalysis, KeywordAnalysis

# Define the task priority list at the module level for consistent use
# Define core processing tasks (these count toward progress)
core_tasks = [
    "tracked_pages",
    "serp_search",
    "competitor_scraping",
    "content_analysis",
    "keyword_extraction",
    "semrush_data",
    "keyword_placement",
    "ai_insights",
]

# Define task priority for displaying current task - order based on execution flow
task_priority = [
    "tracked_pages",  # Can start in parallel with serp_search
    "serp_search",  # First task
    "competitor_scraping",  # Depends on serp_search
    "content_analysis",  # Depends on competitor_scraping and tracked_pages
    "keyword_extraction",  # Depends on content_analysis
    "semrush_data",  # Depends on keyword_extraction
    "keyword_placement",  # Depends on semrush_data
    "ai_insights",  # Final core task, depends on keyword_placement
]

# Define background tasks (these don't count toward progress calculation)
background_tasks = ["attach_sections", "page_performance"]


async def prepare_for_reprocessing(redis: Redis, document_id: int) -> int:
    """Clear all job results associated with a brief before reprocessing.

    Args:
        redis: Redis client
        document_id: ID of the brief to prepare for reprocessing

    Returns:
        int: Number of job results cleared
    """
    logger.info(f"Preparing brief {document_id} for reprocessing by clearing previous job results")

    try:
        # Clear all job-related keys for better cleanup
        keys_to_clear = []

        # Get all job IDs associated with this brief
        job_prefix = f"brief_{document_id}"
        result_keys = await redis.keys(f"arq:result:*{job_prefix}*")
        keys_to_clear.extend(result_keys)

        # Also clear job keys (not just results)
        job_keys = await redis.keys(f"arq:job:*{job_prefix}*")
        keys_to_clear.extend(job_keys)

        # Also clear task-specific job results
        task_types = [
            "serp_search",
            "tracked_page",
            "competitor_scrape",
            "analyze_content",
            "keyword_placement",
            "keyword_extraction",
            "competitor_ai_insights",
            "tracked_page_ai_insights",
            "performance_metrics_ai_insights",
        ]

        # Clear any task status keys
        status_keys = [
            f"document:{document_id}:task_chain",  # Legacy key
            f"document:{document_id}:task_graph",  # New key format
            f"document_processing_status:{document_id}",  # Alternative key
            f"task_graph:document_{document_id}",  # Graph metadata key
            f"document_processing_results:{document_id}",  # Results key
            f"document_processing_errors:{document_id}",  # Errors key
        ]

        # Find more variations using pattern matching
        for pattern in [
            f"document:{document_id}:*",
            f"document_*:{document_id}:*",
            f"*:{document_id}:task_*",
        ]:
            pattern_keys = await redis.keys(pattern)
            for key in pattern_keys:
                key_str = key.decode("utf-8") if isinstance(key, bytes) else key
                status_keys.append(key_str)

        # Explicitly clear ALL task:document_ keys with this document_id
        task_pattern = f"task:document_{document_id}:*"
        task_keys = await redis.keys(task_pattern)
        logger.info(f"Found {len(task_keys)} task keys matching {task_pattern}")

        # Add all found task keys to our deletion list
        for key in task_keys:
            key_str = key.decode("utf-8") if isinstance(key, bytes) else key
            status_keys.append(key_str)

        # Log all the status keys we're going to delete
        logger.debug(f"Will delete these status keys for brief {document_id}: {status_keys}")

        # Delete all status keys
        for key in status_keys:
            if await redis.exists(key):
                try:
                    await redis.delete(key)
                    logger.info(f"Deleted existing status key: {key}")
                except Exception as e:
                    logger.warning(f"Error deleting status key {key}: {str(e)}")

        # Add all regular task job IDs
        for task_type in task_types:
            task_job_id = get_deterministic_job_id(task_type, document_id)
            task_key = f"arq:result:{task_job_id}"
            keys_to_clear.append(task_key)

            # Also clear job keys
            job_key = f"arq:job:{task_job_id}"
            keys_to_clear.append(job_key)

            # Clear any specific error keys
            error_key = f"{task_type}_error:{document_id}"
            keys_to_clear.append(error_key)

        # Remove duplicates
        keys_to_clear = list(set(keys_to_clear))

        if keys_to_clear:
            logger.info(f"Clearing {len(keys_to_clear)} job results for brief {document_id}")
            # Delete keys in batches to avoid blocking Redis for too long
            batch_size = 50
            cleared_count = 0

            for i in range(0, len(keys_to_clear), batch_size):
                batch = keys_to_clear[i : i + batch_size]
                if batch:
                    try:
                        deleted = await redis.delete(*batch)
                        cleared_count += deleted
                        logger.debug(f"Deleted batch of {deleted} keys")
                    except Exception as e:
                        logger.error(f"Error deleting batch of keys: {str(e)}")

            logger.info(f"Successfully cleared {cleared_count} keys for brief {document_id}")
            return cleared_count
        else:
            logger.info(f"No job results found for brief {document_id}")
            return 0
    except Exception as e:
        logger.error(f"Error in prepare_for_reprocessing: {str(e)}")
        return 0


@observe(name="process_brief_with_graph", as_type="span")
async def process_brief_with_graph(ctx: Mapping[str, Any], document_id: int, force: bool = False) -> str:
    """Process a brief using the graph-based approach.

    Args:
        ctx: ARQ worker context
        document_id: ID of the brief to process
        force: If True, will force reprocessing of all steps even if data already exists

    Returns:
        str: Result message
    """
    logger.info(f"🚀 Starting brief processing with graph [document_id={document_id}, force={force}]")

    # Get Redis connection from context
    redis = ctx.get("redis")
    if not redis:
        logger.error(f"Redis connection not found in context [document_id={document_id}]")
        return "Error: Redis connection not found"

    # Initialize progress tracker
    job_id = ctx.get("job_id", f"brief_graph_{document_id}")
    job_progress = JobProgress(redis)

    try:
        # Clear any previous job results for this brief
        cleared_jobs = await prepare_for_reprocessing(redis, document_id)
        logger.info(f"Cleared {cleared_jobs} previous job results for brief {document_id}")

        # Set up initial progress state directly in Redis for frontend
        # Create the Redis key using task_graph naming convention
        status_key = f"document:{document_id}:task_graph"

        # Initialize the task statuses and progress information
        now = datetime.now(UTC).isoformat()
        initial_tasks = {}

        # Add core tasks
        for task in core_tasks:
            initial_tasks[task] = {"completed": False, "started_at": now, "completed_at": None, "is_core_task": True}

        # Add background tasks
        for task in background_tasks:
            initial_tasks[task] = {"completed": False, "started_at": now, "completed_at": None, "is_core_task": False}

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
                    "updated_at": now,
                },
                expire_seconds=86400,  # 24 hour TTL
            )
        except Exception as e:
            logger.error(f"Error initializing status in Redis: {str(e)}")
            # Continue despite this error, it's not critical

        # In the log message right after Redis initialization:
        logger.debug(f"Created initial status key in Redis: {status_key}")

        # Update initial progress
        await job_progress.update_progress(
            job_id=job_id,
            step="started",
            status="in_progress",
            message="Starting brief processing with graph",
            details={"document_id": document_id, "progress": 0},
        )

        # Initialize brief status using optimized DB patterns
        async with optimized_transaction_pattern() as session:
            # Step 1: Query data with a short transaction
            async with session.begin():
                brief = await session.get(Brief, document_id)
                if not brief:
                    raise ValueError(f"Brief {document_id} not found")
                # Commit happens here, releasing locks

            # Step 2: Prepare data (without holding locks)
            existing_metadata = {}
            if brief.analysis_metadata:
                if isinstance(brief.analysis_metadata, dict):
                    existing_metadata = brief.analysis_metadata
                elif isinstance(brief.analysis_metadata, str):
                    # Try to parse it as JSON if it's a string
                    try:
                        existing_metadata = json.loads(brief.analysis_metadata)
                    except json.JSONDecodeError:
                        logger.error(
                            f"Failed to parse brief_metadata as JSON: {brief.analysis_metadata}"
                        )
                else:
                    logger.error(
                        f"Unexpected brief_metadata type: {type(brief.analysis_metadata)}"
                    )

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
                    "updated_at": now,
                },
            }

            # Step 3: Update database with a new transaction
            async with session.begin():
                # Refresh the brief in case it was modified by another transaction
                brief = await session.get(Brief, document_id)
                if not brief:
                    raise ValueError(f"Brief {document_id} not found")

                brief.status = "processing"
                brief.analysis_metadata = metadata

        # Create task graph
        task_graph = TaskGraph(f"brief_{document_id}")

        # Import task processors
        from src.app.core.worker.tasks.competitor_tasks import (
            process_competitors_for_graph_brief,
        )
        from src.app.core.worker.tasks.insights_tasks import (
            process_ai_insights_for_graph,
            process_keyword_placement_for_graph,
        )
        from src.app.core.worker.tasks.keyword_extraction_tasks import process_keyword_extraction_for_graph

        # Import our optimized modules
        from src.app.core.worker.tasks.optimize_semrush_data import process_semrush_data_for_graph
        from src.app.core.worker.tasks.serp_tasks import process_serp_search_for_graph
        from src.app.core.worker.tasks.tracked_page_tasks import process_tracked_pages_for_graph
        from src.app.core.worker.tasks.unified_page_analysis import process_unified_content_analysis_for_graph

        # Define background tasks (non-blocking)
        task_graph.add_task("attach_sections", enqueue_attach_sections, redis, document_id, force)
        task_graph.add_task("page_performance", enqueue_page_performance, redis, document_id, force)

        # Define core processing tasks
        task_graph.add_task("tracked_pages", process_tracked_pages_for_graph, redis, document_id, force)
        task_graph.add_task("serp_search", process_serp_search_for_graph, redis, document_id, force)
        task_graph.add_task(
            "competitor_scraping",
            process_competitors_for_graph_brief,
            redis,
            document_id,
            force,
        )
        task_graph.add_task("content_analysis", process_unified_content_analysis_for_graph, redis, document_id, force)
        task_graph.add_task("keyword_extraction", process_keyword_extraction_for_graph, redis, document_id, force)
        task_graph.add_task("semrush_data", process_semrush_data_for_graph, redis, document_id, force)
        task_graph.add_task("keyword_placement", process_keyword_placement_for_graph, redis, document_id, force)
        task_graph.add_task("ai_insights", process_ai_insights_for_graph, redis, document_id, force)

        # Define dependencies
        task_graph.add_dependency("competitor_scraping", "serp_search")
        task_graph.add_dependency("content_analysis", "competitor_scraping")
        task_graph.add_dependency("content_analysis", "tracked_pages")
        task_graph.add_dependency("keyword_extraction", "content_analysis")
        task_graph.add_dependency("semrush_data", "keyword_extraction")
        task_graph.add_dependency("keyword_placement", "semrush_data")
        task_graph.add_dependency("ai_insights", "keyword_extraction")
        task_graph.add_dependency("ai_insights", "content_analysis")

        # Execute the task graph
        logger.info(f"Executing task graph for brief {document_id}")

        # Set up task execution tracking
        total_tasks = len(task_graph.tasks)
        completed_tasks = 0
        total_core_tasks = 0

        # Monitor task graph execution to update Redis with progress
        async def task_monitor() -> None:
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
                                "document_id": str(document_id),
                            },
                            expire_seconds=86400,  # 24 hour TTL
                        )

                    # Get current task status using task_graph.get_status
                    status = await task_graph.get_status(redis)

                    # Get tasks data from status - no need for additional checking as task_graph.get_status handles this
                    tasks_data = status.get("tasks", {})

                    # Update formatted_tasks and current_task with a helper function
                    def format_tasks_data(tasks_data: dict[str, Any]) -> dict[str, Any]:
                        """Format task data to be consistent and handle any encoding issues."""
                        formatted = {}
                        for name, details in tasks_data.items():
                            if isinstance(details, dict):
                                formatted[name] = {
                                    k.decode("utf-8") if isinstance(k, bytes) else k: v.decode("utf-8")
                                    if isinstance(v, bytes)
                                    else v
                                    for k, v in details.items()
                                }
                            else:
                                formatted[name] = details
                        return formatted

                    formatted_tasks = format_tasks_data(tasks_data)

                    # Log only critical task counting info
                    core_task_names = [name for name in formatted_tasks.keys() if name in core_tasks]
                    background_task_names = [name for name in formatted_tasks.keys() if name in background_tasks]
                    unexpected_tasks = [
                        name
                        for name in formatted_tasks.keys()
                        if name not in core_tasks and name not in background_tasks
                    ]

                    if unexpected_tasks:
                        logger.warning(
                            f"Found unexpected tasks not in core_tasks or background_tasks: {unexpected_tasks}"
                        )

                    # Ensure we're only counting core tasks in formatted_tasks
                    completed_core_tasks = 0
                    found_core_tasks = 0

                    # Counter to track ALL completed tasks for diagnostics
                    all_completed_tasks = 0

                    for task_name, task_data in formatted_tasks.items():
                        if isinstance(task_data, dict):
                            # For diagnostics, count all completed tasks regardless of type
                            if (
                                (task_data.get("status") == "completed")
                                or (task_data.get("completed") is True)
                                or (task_data.get("completed") == "true")
                            ):
                                all_completed_tasks += 1

                            # Skip background tasks using both checks
                            is_background_task = task_name in background_tasks
                            is_core_task = task_data.get("is_core_task", None)

                            # Skip if explicitly marked as non-core or if it's in background_tasks list
                            if is_background_task or is_core_task is False:
                                continue

                            # Count this as a core task
                            found_core_tasks += 1

                            # Check various ways a task might be marked as completed
                            if (
                                (task_data.get("status") == "completed")
                                or (task_data.get("completed") is True)
                                or (task_data.get("completed") == "true")
                            ):
                                completed_core_tasks += 1

                    # Use the fixed list of core tasks to ensure a consistent total
                    total_core_tasks = len(core_tasks)
                    if found_core_tasks != total_core_tasks:
                        # Log only if there's a mismatch in core tasks
                        missing_tasks = [task for task in core_tasks if task not in core_task_names]
                        if missing_tasks:
                            logger.warning(
                                f"Core task count mismatch: found {found_core_tasks} but expected {total_core_tasks}. Missing tasks: {missing_tasks}"
                            )

                    # Calculate progress based only on CORE tasks
                    progress = int(completed_core_tasks / max(total_core_tasks, 1) * 100)

                    # Determine current active task(s)
                    running_tasks = []
                    for task_name, task_data in formatted_tasks.items():
                        if isinstance(task_data, dict):
                            # Skip background tasks when calculating current task
                            if task_name in ["attach_sections", "page_performance"]:
                                continue

                            # Check various ways a task might be marked as running
                            if (task_data.get("status") == "running") or (
                                task_data.get("started_at")
                                and not task_data.get("completed_at")
                                and not task_data.get("completed")
                            ):
                                running_tasks.append(task_name)

                    # Set current task - prioritize core tasks over background tasks
                    current_task = ""
                    if running_tasks:
                        # Sort running tasks by priority (using the global task_priority variable)
                        running_tasks.sort(key=lambda t: task_priority.index(t) if t in task_priority else 999)
                        current_task = running_tasks[0]

                    # If no running tasks but not all tasks completed, find first incomplete core task
                    if not current_task and completed_core_tasks < len(core_tasks):
                        for task_name in task_priority:
                            task_data = formatted_tasks.get(task_name, {})
                            if isinstance(task_data, dict):
                                if not task_data.get("completed") and not task_data.get("status") == "completed":
                                    current_task = task_name
                                    break

                    now = str(datetime.now(UTC).timestamp())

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
                            "updated_at": now,
                        },
                    )

                    # Update job progress
                    await job_progress.update_progress(
                        job_id=job_id,
                        step="processing" if progress < 100 else "completed",
                        status="in_progress" if progress < 100 else "completed",
                        message=f"Processing {current_task or 'tasks'}" if progress < 100 else "Processing completed",
                        details={"document_id": document_id, "progress": progress, "current_task": current_task},
                    )

                    # Check if progress has changed significantly (>10% or new task) and update brief metadata
                    if abs(progress - last_stored_progress) >= 10 or (
                        current_task and current_task != last_stored_task
                    ):
                        # Update the brief metadata to store current progress
                        try:
                            async with optimized_transaction_pattern() as session:
                                # Step 1: Query data with a short transaction
                                async with session.begin():
                                    brief = await session.get(Brief, document_id)
                                    if not brief:
                                        logger.error(f"Brief {document_id} not found when updating progress")
                                        continue

                                # Step 2: Prepare data
                                existing_metadata = {}
                                if brief.analysis_metadata:
                                    if isinstance(brief.analysis_metadata, dict):
                                        existing_metadata = brief.analysis_metadata
                                    elif isinstance(brief.analysis_metadata, str):
                                        try:
                                            existing_metadata = json.loads(
                                                brief.analysis_metadata
                                            )
                                        except json.JSONDecodeError:
                                            logger.error(
                                                f"Failed to parse brief_metadata as JSON: {brief.analysis_metadata}"
                                            )
                                            continue
                                    else:
                                        logger.error(
                                            f"Unexpected brief_metadata type: {type(brief.analysis_metadata)}"
                                        )
                                        continue

                                # Update the processing_progress field
                                metadata = {
                                    **existing_metadata,
                                    "processing_progress": {
                                        "status": "in_progress",
                                        "progress": progress,
                                        "current_task": current_task,
                                        "tasks": formatted_tasks,
                                        "started_at": get_nested(
                                            existing_metadata, ["processing_progress", "started_at"], now
                                        ),
                                        "updated_at": now,
                                    },
                                }

                                # Step 3: Update with a new transaction
                                async with session.begin():
                                    brief = await session.get(Brief, document_id)
                                    if brief:
                                        brief.analysis_metadata = metadata

                                # Update stored values
                                last_stored_progress = progress
                                last_stored_task = current_task if current_task else last_stored_task

                                logger.info(
                                    f"Updated brief {document_id} metadata with progress {progress}% for task {current_task}"
                                )
                        except Exception as e:
                            logger.error(f"Error updating brief metadata with progress: {str(e)}")

                    # Sleep briefly before checking again
                    await asyncio.sleep(1)

                    # If all tasks are complete, break the loop
                    if progress >= 100:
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

        # Ensure all task statuses are properly set in Redis
        try:
            # First get all task status data
            is_valid, current_data = await check_key_type(
                redis=redis, key=status_key, expected_type="hash", return_default_if_wrong_type=True
            )

            if is_valid and "tasks" in current_data:
                try:
                    tasks_dict = json.loads(current_data["tasks"])

                    # Mark all tasks as completed
                    for task_name, task_info in tasks_dict.items():
                        if (
                            isinstance(task_info, dict)
                            and not task_info.get("completed")
                            and not task_info.get("status") == "completed"
                        ):
                            tasks_dict[task_name]["completed"] = True
                            tasks_dict[task_name]["status"] = "completed"
                            tasks_dict[task_name]["completed_at"] = now

                    # Update Redis with final task statuses
                    await safe_hmset(
                        redis=redis,
                        key=status_key,
                        mapping={
                            "current_task": "",  # Empty string instead of None
                            "updated_at": now,
                            "progress": "100",
                            "tasks": json.dumps(tasks_dict),
                            "status": "completed",
                        },
                        expire_seconds=86400,  # 24 hour TTL
                    )
                    logger.info("Successfully updated final status in Redis with all tasks completed")
                except Exception as json_error:
                    logger.error(f"Error parsing tasks JSON: {str(json_error)}")
                    # Fall back to simple update
                    await safe_hmset(
                        redis=redis,
                        key=status_key,
                        mapping={
                            "current_task": "",  # Empty string instead of None
                            "updated_at": now,
                            "progress": "100",
                            "status": "completed",
                        },
                        expire_seconds=86400,  # 24 hour TTL
                    )
            else:
                # Simple update if tasks data isn't available
                await safe_hmset(
                    redis=redis,
                    key=status_key,
                    mapping={
                        "current_task": "",  # Empty string instead of None
                        "updated_at": now,
                        "progress": "100",
                        "status": "completed",
                    },
                    expire_seconds=86400,  # 24 hour TTL
                )
            logger.info("Successfully updated final status in Redis")
        except Exception as redis_error:
            logger.error(f"Final Redis update error: {type(redis_error).__name__}: {str(redis_error)}")
            # Try individual commands as a fallback
            try:
                await safe_hset(redis, status_key, "current_task", "")
                await safe_hset(redis, status_key, "updated_at", now)
                await safe_hset(redis, status_key, "progress", 100)
                await safe_hset(redis, status_key, "status", "completed")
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
                    errors.append({"task": task_name, "error": str(result), "timestamp": datetime.now(UTC).isoformat()})

            # Determine final status
            status = "completed"
            if errors:
                status = "completed_with_warnings" if len(errors) < 3 else "failed"

                # Update errors in Redis
                await safe_hset(redis, status_key, "errors", json.dumps(errors))

            # Step 1: Query with a short transaction
            async with session.begin():
                brief = await session.get(Brief, document_id)
                if not brief:
                    raise ValueError(f"Brief {document_id} not found")
                # Commit happens here, releasing locks

            # Step 2: Prepare metadata (without holding locks)
            existing_metadata = {}
            if brief.analysis_metadata:
                if isinstance(brief.analysis_metadata, dict):
                    existing_metadata = brief.analysis_metadata
                elif isinstance(brief.analysis_metadata, str):
                    # Try to parse it as JSON if it's a string
                    try:
                        existing_metadata = json.loads(brief.analysis_metadata)
                    except json.JSONDecodeError:
                        logger.error(
                            f"Failed to parse brief_metadata as JSON: {brief.analysis_metadata}"
                        )
                else:
                    logger.error(
                        f"Unexpected brief_metadata type: {type(brief.analysis_metadata)}"
                    )

            # Get final task status from Redis
            task_status: dict[str, Any] = {}
            try:
                # Use safe Redis helpers for better error handling
                is_valid, redis_task_status = await check_key_type(
                    redis=redis, key=status_key, expected_type="hash", return_default_if_wrong_type=True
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
                "task_graph_results": {k: str(v) if isinstance(v, Exception) else v for k, v in results.items()},
                "processing_progress": {
                    "status": status,
                    "progress": 100,
                    "current_task": "",
                    "tasks": task_status,
                    "started_at": get_nested(existing_metadata, ["processing_progress", "started_at"], now),
                    "updated_at": now,
                    "completed_at": now,
                },
            }

            if errors:
                metadata["errors"] = errors

            # Step 3: Update with a new transaction
            async with session.begin():
                # Refresh the brief in case it was modified
                brief = await session.get(Brief, document_id)
                if not brief:
                    raise ValueError(f"Brief {document_id} not found")

                brief.status = status.replace("completed", "draft")
                brief.analysis_metadata = metadata
                brief.completed_at = datetime.now(UTC) if status in ["completed", "completed_with_warnings"] else None

        # Update progress
        await job_progress.update_progress(
            job_id=job_id,
            step="completed",
            status="completed",
            message=f"Brief processing completed with status: {status}",
            details={
                "document_id": document_id,
                "errors": errors if errors else [],
                "completed_at": datetime.now(UTC).isoformat(),
                "progress": 100,  # Mark as 100% complete
            },
        )

        # Update brief metadata to store completed status
        try:
            async with optimized_transaction_pattern() as session:
                # Query in a short transaction
                async with session.begin():
                    brief = await session.get(Brief, document_id)
                    if not brief:
                        logger.error(f"Brief {document_id} not found when marking as completed")
                # Prepare metadata
                existing_metadata = {}
                if (
                    brief
                    and brief.analysis_metadata
                    and isinstance(brief.analysis_metadata, dict)
                ):
                    existing_metadata = brief.analysis_metadata

                metadata = {
                    **existing_metadata,
                    "process_completed_at": datetime.now(UTC).isoformat(),
                    "process_completed_with": "success",
                    "process_progress": 100,
                }

                # Update with a new transaction
                async with session.begin():
                    updated_brief = await session.get(Brief, document_id)
                    if updated_brief:
                        updated_brief.analysis_metadata = metadata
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
            metadata={"current_task": "", "updated_at": now, "status": "completed"},
        )

        # When all tasks done, update job progress to 100%
        await job_progress.update_progress(
            job_id=job_id,
            step="completed",
            status="completed",
            message="All processing completed",
            details={"document_id": document_id, "progress": 100},
        )

        # Store results in Redis with expiration
        try:
            results_key = f"brief_processing_results:{document_id}"
            # Clear existing results to avoid type errors
            if await redis.exists(results_key):
                await redis.delete(results_key)
            await safe_hmset(
                redis,
                results_key,
                {
                    "status": "completed",
                    "timestamp": now,
                    "tasks_completed": str(completed_tasks),
                    "total_tasks": str(total_tasks),
                },
                expire_seconds=86400 * 7,
            )  # 7 days TTL
        except Exception as redis_error:
            logger.error(f"Error storing results in Redis: {str(redis_error)}")

        # Initialize variables that were defined in task_monitor but are used here
        completed_core_tasks = 0
        total_core_tasks = len(core_tasks)
        all_completed_tasks = 0

        # Log detailed task counts
        logger.debug(
            f"Progress calculation: {completed_core_tasks}/{total_core_tasks} core tasks completed ({all_completed_tasks} total completed tasks)"
        )

        # Count how many core tasks were actually completed
        final_completed_core_tasks = 0
        total_core_tasks = len(core_tasks)

        for task_name in core_tasks:
            task_data = results.get(task_name, {})
            if not isinstance(task_data, Exception) and task_data:
                final_completed_core_tasks += 1

        # Log detailed task counts
        logger.debug(f"Final task calculation: {final_completed_core_tasks}/{total_core_tasks} core tasks completed")

        return f"Successfully processed brief {document_id} with {final_completed_core_tasks}/{total_core_tasks} core tasks completed"

    except Exception as e:
        logger.error(f"Error in task graph execution: {str(e)}")

        # Update Redis status to failed - use task_graph naming
        status_key = f"document:{document_id}:task_graph"
        now = str(datetime.now(UTC).timestamp())

        # Use our helper function for safer Redis operations
        await update_task_status(
            redis=redis,
            task_key=status_key,
            status="failed",
            progress=0,
            task_name="brief_processing",
            metadata={"error": str(e), "updated_at": now},
        )

        # Add error details in a separate key to avoid Redis entry size limits
        error_info = [{"task": "overall_processing", "error": str(e), "timestamp": now}]

        # Store error details safely
        try:
            errors_key = f"brief_processing_errors:{document_id}"
            # Use check_key_type to verify the key type before operations
            is_string, _ = await check_key_type(
                redis=redis, key=errors_key, expected_type="string", delete_if_wrong_type=True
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
                    brief = await session.get(Brief, document_id)
                    if not brief:
                        logger.error(f"Brief {document_id} not found when updating error status")

                # Prepare metadata
                existing_metadata = {}
                if (
                    brief
                    and brief.analysis_metadata
                    and isinstance(brief.analysis_metadata, dict)
                ):
                    existing_metadata = brief.analysis_metadata

                metadata = {
                    **existing_metadata,
                    "process_completed_at": datetime.now(UTC).isoformat(),
                    "process_completed_with": "error",
                    "process_error": str(e),
                }

                # Update with a new transaction
                if brief:
                    async with session.begin():
                        updated_brief = await session.get(Brief, document_id)
                        if updated_brief:
                            updated_brief.analysis_metadata = metadata
                            if isinstance(e, GenerationFailedError):
                                updated_brief.status = "failed"
        except Exception as metadata_error:
            logger.error(f"Error updating brief metadata with error: {str(metadata_error)}")

        # Update job progress
        await job_progress.update_progress(
            job_id=job_id,
            step="error",
            status="failed",
            message=f"Processing failed: {str(e)}",
            details={"document_id": document_id, "error": str(e)},
        )

        return f"Failed to process brief {document_id}: {str(e)}"


# Task functions


async def enqueue_attach_sections(redis: ArqRedis, document_id: int, force: bool = False) -> str:
    """Enqueue a job to attach missing sections to a brief without waiting for completion.

    Args:
        redis: Redis client
        document_id: ID of the brief
        force: Whether to force the job to run even if it's already queued or running

    Returns:
        str: Result message
    """
    logger.info(f"Enqueuing section attachment job for brief {document_id} with force={force}")

    # Generate a deterministic job ID
    job_id = get_deterministic_job_id("attach_sections", document_id)

    # Check if job is already running using our safer method
    job_status = await get_job_status_safely(job_id, redis, default_status="unknown")
    if job_status in ["queued", "in_progress", "started"] and not force:
        logger.info(f"Section attachment job for brief {document_id} already running with status: {job_status}")
        return f"Job already in queue with status: {job_status}"

    # If force is true, check and delete existing job first
    if force:
        # Check if job result exists
        result_exists = await redis.exists(f"arq:result:{job_id}")
        if result_exists:
            logger.info(f"Force parameter used - removing existing job result for {job_id}")
            await redis.delete(f"arq:result:{job_id}")

        # Check if job is in progress
        job_exists = await redis.exists(f"arq:job:{job_id}")
        if job_exists:
            logger.info(f"Force parameter used - removing existing job for {job_id}")
            await redis.delete(f"arq:job:{job_id}")

    # Enqueue job
    try:
        job = await redis.enqueue_job(
            "attach_missing_sections",
            document_id,
            force=force,  # Pass force parameter to the job
            _queue_name=queue_name,
            _job_id=job_id,
        )

        if job is None:
            logger.info(f"Section attachment job for brief {document_id} already in queue or running")
            return "Job already in queue"
        else:
            logger.info(f"Queued section attachment job for brief {document_id}")
            return "Job queued"
    except Exception as e:
        logger.error(f"Error enqueuing section attachment job: {str(e)}")
        return f"Error: {str(e)}"


async def enqueue_page_performance(redis: ArqRedis, document_id: int, force: bool = False) -> str:
    """Enqueue a job to fetch page performance metrics without waiting for completion.

    Args:
        redis: Redis client
        document_id: ID of the brief
        force: Whether to force the job to run even if it's already queued or running

    Returns:
        str: Result message
    """
    logger.info(f"Enqueuing page performance job for brief {document_id} with force={force}")

    # Generate a deterministic job ID
    job_id = get_deterministic_job_id("page_performance", document_id)

    # Check if job is already running using our safer method
    job_status = await get_job_status_safely(job_id, redis, default_status="unknown")
    if job_status in ["queued", "in_progress", "started"] and not force:
        logger.info(f"Page performance job for brief {document_id} already running with status: {job_status}")
        return f"Job already in queue with status: {job_status}"

    # If force is true, check and delete existing job first
    if force:
        # Check if job result exists
        result_exists = await redis.exists(f"arq:result:{job_id}")
        if result_exists:
            logger.info(f"Force parameter used - removing existing job result for {job_id}")
            await redis.delete(f"arq:result:{job_id}")

        # Check if job is in progress
        job_exists = await redis.exists(f"arq:job:{job_id}")
        if job_exists:
            logger.info(f"Force parameter used - removing existing job for {job_id}")
            await redis.delete(f"arq:job:{job_id}")

    # Enqueue job
    try:
        job = await redis.enqueue_job(
            "fetch_page_performance",
            document_id,
            force_refresh=force,  # Map our force parameter to force_refresh, which is what fetch_page_performance expects
            _queue_name=queue_name,
            _job_id=job_id,
        )

        if job is None:
            logger.info(f"Page performance job for brief {document_id} already in queue or running")
            return "Job already in queue"
        else:
            logger.info(f"Queued page performance job for brief {document_id}")
            return "Job queued"
    except Exception as e:
        logger.error(f"Error enqueuing page performance job: {str(e)}")
        return f"Error: {str(e)}"


# ============================================================================
# KEYWORD ANALYSIS GRAPH ORCHESTRATOR
# ============================================================================

# Define core processing tasks for KeywordAnalysis (these count toward progress)
keyword_analysis_core_tasks = [
    "serp_search",
    "competitor_scraping",
    "keyword_extraction",
    "semrush_data",
    "ai_insights",
]

# Define task priority for KeywordAnalysis workflow
keyword_analysis_task_priority = [
    "serp_search",
    "competitor_scraping",
    "keyword_extraction",
    "semrush_data",
    "ai_insights",
]


async def process_keyword_analysis_with_graph(ctx: Mapping[str, Any], keyword_analysis_id: int, force: bool = False) -> str:
    """Process a KeywordAnalysis document using a graph-based task orchestrator.

    This is a subset of the Brief workflow focused only on keyword-related tasks.

    Args:
        ctx: Worker context containing database sessions and services
        keyword_analysis_id: ID of the KeywordAnalysis document to process
        force: Whether to force reprocessing even if already completed

    Returns:
        Processing status message
    """
    redis: Redis = ctx["redis"]

    try:
        # Validate KeywordAnalysis document exists
        async with optimized_transaction_pattern() as session:
            result = await session.execute(
                select(KeywordAnalysis).where(
                    KeywordAnalysis.id == keyword_analysis_id,
                    KeywordAnalysis.is_deleted.is_(False)
                )
            )
            keyword_analysis = result.scalar_one_or_none()

            if not keyword_analysis:
                raise ValueError(f"KeywordAnalysis {keyword_analysis_id} not found or deleted")

            logger.info(f"Starting KeywordAnalysis processing for document {keyword_analysis_id}: {keyword_analysis.title}")

        # Set up Redis keys for tracking (generic pattern)
        status_key = f"task_graph:keyword_analysis_{keyword_analysis_id}"

        # Initialize status tracking
        await safe_hmset(
            redis,
            status_key,
            {
                "status": "processing",
                "started_at": datetime.now(UTC).isoformat(),
                "total_tasks": len(keyword_analysis_core_tasks),
                "completed_tasks": 0,
                "current_task": "initialization",
                "progress": 0,
                "document_id": keyword_analysis_id,
                "document_type": "keyword_analysis"
            }
        )

        # Create TaskGraph for KeywordAnalysis workflow
        task_graph = TaskGraph(f"keyword_analysis_{keyword_analysis_id}")

        # Define KeywordAnalysis workflow using generic tasks
        from src.app.core.worker.tasks.competitor_tasks import (
            process_competitors_for_graph_brief,
        )
        from src.app.core.worker.tasks.keyword_extraction_tasks import process_keyword_extraction_for_graph
        from src.app.core.worker.tasks.serp_tasks import process_serp_search_for_graph

        task_graph.add_task(
            "serp_search",
            process_serp_search_for_graph,
            redis,
            keyword_analysis_id,
            force,
        )
        task_graph.add_task(
            "competitor_scraping",
            process_competitors_for_graph_brief,
            redis,
            keyword_analysis_id,
            force,
        )
        task_graph.add_task("keyword_extraction", process_keyword_extraction_for_graph, redis, keyword_analysis_id, force)
        task_graph.add_task("semrush_data", process_semrush_data_generic, redis, keyword_analysis_id, force)
        task_graph.add_task("ai_insights", process_ai_insights_generic, redis, keyword_analysis_id, force)

        # Dependencies
        task_graph.add_dependency("competitor_scraping", "serp_search")
        task_graph.add_dependency("keyword_extraction", "competitor_scraping")
        task_graph.add_dependency("semrush_data", "keyword_extraction")
        task_graph.add_dependency("ai_insights", "semrush_data")

        # Execute the task graph
        logger.info(f"Executing KeywordAnalysis task graph for document {keyword_analysis_id}")

        # Set up task execution tracking
        total_tasks = len(task_graph.tasks)
        completed_tasks = 0

        # Monitor task graph execution to update Redis with progress
        async def task_monitor() -> None:
            nonlocal completed_tasks
            last_stored_progress = 0
            last_stored_task = "initialization"

            while True:
                try:
                    # Check if the task_key is valid before trying to update it

                    is_valid = await is_valid_key_type(redis, status_key, "hash")
                    if not is_valid:
                        logger.warning(f"Status key {status_key} is not a hash or doesn't exist, recreating")
                        await redis.delete(status_key)
                        await safe_hmset(
                            redis,
                            status_key,
                            {
                                "status": "processing",
                                "started_at": datetime.now(UTC).isoformat(),
                                "total_tasks": len(keyword_analysis_core_tasks),
                                "completed_tasks": completed_tasks,
                                "current_task": last_stored_task,
                                "progress": last_stored_progress,
                                "document_id": keyword_analysis_id,
                                "document_type": "keyword_analysis"
                            }
                        )

                    # Get current graph status and tasks from Redis
                    graph_status = await task_graph.get_status(redis)
                    tasks_data = graph_status.get("tasks", {})

                    # Count completed tasks from tasks_data
                    completed_tasks = sum(
                        1 for name in keyword_analysis_core_tasks
                        if isinstance(tasks_data.get(name), dict) and tasks_data.get(name, {}).get("status") == "completed"
                    )

                    total_core_tasks = len(keyword_analysis_core_tasks)
                    current_progress = int((completed_tasks / total_core_tasks) * 100) if total_core_tasks else 0

                    # Determine current task based on priority
                    current_task = "completed"
                    for task_id in keyword_analysis_task_priority:
                        status = tasks_data.get(task_id, {}).get("status") if isinstance(tasks_data.get(task_id), dict) else None
                        if status != "completed":
                            current_task = task_id
                            break

                    # Only update Redis if there's a meaningful change
                    if current_progress != last_stored_progress or current_task != last_stored_task:
                        await safe_hmset(
                            redis,
                            status_key,
                            {
                                "completed_tasks": completed_tasks,
                                "current_task": current_task,
                                "progress": current_progress,
                                "updated_at": datetime.now(UTC).isoformat()
                            }
                        )
                        last_stored_progress = current_progress
                        last_stored_task = current_task

                    # Check if all tasks are completed
                    if completed_tasks >= len(keyword_analysis_core_tasks):
                        logger.info(f"All KeywordAnalysis tasks completed for document {keyword_analysis_id}")
                        break

                    # Sleep for a short interval before checking again
                    await asyncio.sleep(1)

                except Exception as e:
                    logger.error(f"Error in KeywordAnalysis task monitor: {str(e)}")
                    await asyncio.sleep(2)

        # Start monitoring in background
        monitor_task = asyncio.create_task(task_monitor())

        try:
            # Execute all tasks
            results = await task_graph.execute(redis)

            # Wait for monitoring to complete
            await monitor_task

            # Final status update
            await safe_hmset(
                redis,
                status_key,
                {
                    "status": "completed",
                    "completed_at": datetime.now(UTC).isoformat(),
                    "completed_tasks": len(keyword_analysis_core_tasks),
                    "current_task": "completed",
                    "progress": 100
                }
            )

            # Update KeywordAnalysis document status
            async with optimized_transaction_pattern() as session:
                result = await session.execute(
                    select(KeywordAnalysis).where(KeywordAnalysis.id == keyword_analysis_id)
                )
                ka = result.scalar_one_or_none()
                if ka:
                    ka.status = "completed"
                    # Merge processing results into analysis_metadata without overwriting prior task writes
                    existing = ka.analysis_metadata if isinstance(ka.analysis_metadata, dict) else {}
                    merged = {
                        **existing,
                        "processed_at": datetime.now(UTC).isoformat(),
                        "task_results": results,
                        "workflow_type": "keyword_analysis_graph",
                        "tasks_completed": keyword_analysis_core_tasks,
                    }
                    ka.analysis_metadata = merged
                    await session.commit()

            logger.info(f"KeywordAnalysis processing completed successfully for document {keyword_analysis_id}")
            return f"KeywordAnalysis {keyword_analysis_id} processed successfully"

        except Exception as e:
            # Cancel monitoring task
            if not monitor_task.done():
                monitor_task.cancel()

            # Update status to failed
            await safe_hmset(
                redis,
                status_key,
                {
                    "status": "failed",
                    "error": str(e),
                    "failed_at": datetime.now(UTC).isoformat()
                }
            )

            # Update KeywordAnalysis document status
            async with optimized_transaction_pattern() as session:
                result = await session.execute(
                    select(KeywordAnalysis).where(KeywordAnalysis.id == keyword_analysis_id)
                )
                ka = result.scalar_one_or_none()
                if ka:
                    ka.status = "failed"
                    await session.commit()

            logger.error(f"KeywordAnalysis processing failed for document {keyword_analysis_id}: {str(e)}")
            raise

    except Exception as e:
        logger.error(f"Error in KeywordAnalysis graph orchestrator for document {keyword_analysis_id}: {str(e)}")
        return f"Error: {str(e)}"


# ============================================================================
# COMPETITOR ANALYSIS GRAPH ORCHESTRATOR
# ============================================================================

# Define core processing tasks for CompetitorAnalysis (these count toward progress)
competitor_analysis_core_tasks = [
    "serp_search",
    "competitor_scraping",
    "content_analysis",
    "ai_insights",
]

# Define task priority for CompetitorAnalysis workflow
competitor_analysis_task_priority = [
    "serp_search",
    "competitor_scraping",
    "content_analysis",
    "ai_insights",
]


async def process_competitor_analysis_with_graph(ctx: Mapping[str, Any], competitor_analysis_id: int, force: bool = False) -> str:
    """Process a CompetitorAnalysis document using a graph-based task orchestrator.

    This is a subset of the Brief workflow focused only on competitor-related tasks.

    Args:
        ctx: Worker context containing database sessions and services
        competitor_analysis_id: ID of the CompetitorAnalysis document to process
        force: Whether to force reprocessing even if already completed

    Returns:
        Processing status message
    """
    redis: Redis = ctx["redis"]

    try:
        # Validate CompetitorAnalysis document exists
        async with optimized_transaction_pattern() as session:
            result = await session.execute(
                select(CompetitorAnalysis).where(
                    CompetitorAnalysis.id == competitor_analysis_id,
                    CompetitorAnalysis.is_deleted.is_(False)
                )
            )
            competitor_analysis = result.scalar_one_or_none()

            if not competitor_analysis:
                raise ValueError(f"CompetitorAnalysis {competitor_analysis_id} not found or deleted")

            logger.info(f"Starting CompetitorAnalysis processing for document {competitor_analysis_id}: {competitor_analysis.title}")

        # Set up Redis keys for tracking (generic pattern)
        status_key = f"task_graph:competitor_analysis_{competitor_analysis_id}"

        # Initialize status tracking
        await safe_hmset(
            redis,
            status_key,
            {
                "status": "processing",
                "started_at": datetime.now(UTC).isoformat(),
                "total_tasks": len(competitor_analysis_core_tasks),
                "completed_tasks": 0,
                "current_task": "initialization",
                "progress": 0,
                "document_id": competitor_analysis_id,
                "document_type": "competitor_analysis"
            }
        )

        # Create TaskGraph for CompetitorAnalysis workflow
        task_graph = TaskGraph(f"competitor_analysis_{competitor_analysis_id}")

        # Define CompetitorAnalysis workflow using generic tasks
        from src.app.core.worker.tasks.competitor_tasks import process_competitors_for_graph
        from src.app.core.worker.tasks.serp_tasks import process_serp_search_for_graph
        from src.app.core.worker.tasks.unified_page_analysis import (
            process_unified_content_analysis_for_graph,
        )

        task_graph.add_task(
            "serp_search",
            process_serp_search_for_graph,
            redis,
            competitor_analysis_id,
            force,
        )
        task_graph.add_task("competitor_scraping", process_competitors_for_graph, redis, competitor_analysis_id, force)
        task_graph.add_task(
            "content_analysis",
            process_unified_content_analysis_for_graph,
            redis,
            competitor_analysis_id,
            force,
        )

        task_graph.add_task("ai_insights", process_ai_insights_generic, redis, competitor_analysis_id, force)

        # Dependencies
        task_graph.add_dependency("competitor_scraping", "serp_search")
        task_graph.add_dependency("content_analysis", "competitor_scraping")
        task_graph.add_dependency("ai_insights", "content_analysis")

        # Execute the task graph
        logger.info(f"Executing CompetitorAnalysis task graph for document {competitor_analysis_id}")

        # Set up task execution tracking
        total_tasks = len(task_graph.tasks)
        completed_tasks = 0

        # Monitor task graph execution to update Redis with progress
        async def task_monitor() -> None:
            nonlocal completed_tasks
            last_stored_progress = 0
            last_stored_task = "initialization"

            while True:
                try:
                    # Check if the task_key is valid before trying to update it

                    is_valid = await is_valid_key_type(redis, status_key, "hash")
                    if not is_valid:
                        logger.warning(f"Status key {status_key} is not a hash or doesn't exist, recreating")
                        await redis.delete(status_key)
                        await safe_hmset(
                            redis,
                            status_key,
                            {
                                "status": "processing",
                                "started_at": datetime.now(UTC).isoformat(),
                                "total_tasks": len(competitor_analysis_core_tasks),
                                "completed_tasks": completed_tasks,
                                "current_task": last_stored_task,
                                "progress": last_stored_progress,
                                "document_id": competitor_analysis_id,
                                "document_type": "competitor_analysis"
                            }
                        )

                    # Get current graph status and tasks from Redis
                    graph_status = await task_graph.get_status(redis)
                    tasks_data = graph_status.get("tasks", {})

                    # Count completed tasks from tasks_data
                    completed_tasks = sum(
                        1 for name in competitor_analysis_core_tasks
                        if isinstance(tasks_data.get(name), dict) and tasks_data.get(name, {}).get("status") == "completed"
                    )

                    total_core_tasks = len(competitor_analysis_core_tasks)
                    current_progress = int((completed_tasks / total_core_tasks) * 100) if total_core_tasks else 0

                    # Determine current task based on priority
                    current_task = "completed"
                    for task_id in competitor_analysis_task_priority:
                        status = tasks_data.get(task_id, {}).get("status") if isinstance(tasks_data.get(task_id), dict) else None
                        if status != "completed":
                            current_task = task_id
                            break

                    # Only update Redis if there's a meaningful change
                    if current_progress != last_stored_progress or current_task != last_stored_task:
                        await safe_hmset(
                            redis,
                            status_key,
                            {
                                "completed_tasks": completed_tasks,
                                "current_task": current_task,
                                "progress": current_progress,
                                "updated_at": datetime.now(UTC).isoformat()
                            }
                        )
                        last_stored_progress = current_progress
                        last_stored_task = current_task

                    # Check if all tasks are completed
                    if completed_tasks >= len(competitor_analysis_core_tasks):
                        logger.info(f"All CompetitorAnalysis tasks completed for document {competitor_analysis_id}")
                        break

                    # Sleep for a short interval before checking again
                    await asyncio.sleep(1)

                except Exception as e:
                    logger.error(f"Error in CompetitorAnalysis task monitor: {str(e)}")
                    await asyncio.sleep(2)

        # Start monitoring in background
        monitor_task = asyncio.create_task(task_monitor())

        try:
            # Execute all tasks
            results = await task_graph.execute(redis)

            # Wait for monitoring to complete
            await monitor_task

            # Final status update
            await safe_hmset(
                redis,
                status_key,
                {
                    "status": "completed",
                    "completed_at": datetime.now(UTC).isoformat(),
                    "completed_tasks": len(competitor_analysis_core_tasks),
                    "current_task": "completed",
                    "progress": 100
                }
            )

            # Update CompetitorAnalysis document status
            async with optimized_transaction_pattern() as session:
                result = await session.execute(
                    select(CompetitorAnalysis).where(CompetitorAnalysis.id == competitor_analysis_id)
                )
                ca = result.scalar_one_or_none()
                if ca:
                    ca.status = "completed"
                    # Merge processing results into analysis_metadata without overwriting prior task writes
                    existing = ca.analysis_metadata if isinstance(ca.analysis_metadata, dict) else {}
                    merged = {
                        **existing,
                        "processed_at": datetime.now(UTC).isoformat(),
                        "task_results": results,
                        "workflow_type": "competitor_analysis_graph",
                        "tasks_completed": competitor_analysis_core_tasks,
                    }
                    ca.analysis_metadata = merged
                    await session.commit()

            logger.info(f"CompetitorAnalysis processing completed successfully for document {competitor_analysis_id}")
            return f"CompetitorAnalysis {competitor_analysis_id} processed successfully"

        except Exception as e:
            # Cancel monitoring task
            if not monitor_task.done():
                monitor_task.cancel()

            # Update status to failed
            await safe_hmset(
                redis,
                status_key,
                {
                    "status": "failed",
                    "error": str(e),
                    "failed_at": datetime.now(UTC).isoformat()
                }
            )

            # Update CompetitorAnalysis document status
            async with optimized_transaction_pattern() as session:
                result = await session.execute(
                    select(CompetitorAnalysis).where(CompetitorAnalysis.id == competitor_analysis_id)
                )
                ca = result.scalar_one_or_none()
                if ca:
                    ca.status = "failed"
                    await session.commit()

            logger.error(f"CompetitorAnalysis processing failed for document {competitor_analysis_id}: {str(e)}")
            raise

    except Exception as e:
        logger.error(f"Error in CompetitorAnalysis graph orchestrator for document {competitor_analysis_id}: {str(e)}")
        return f"Error: {str(e)}"
