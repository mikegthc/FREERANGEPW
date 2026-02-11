"""Graph workflow orchestration.

This module contains functions for graph-based workflow orchestration including keyword placement processing and AI
insights coordination.
"""

from collections.abc import Mapping
from typing import Any

from langfuse import observe
from loguru import logger
from redis.asyncio import Redis

from src.app.core.utils.db_optimization import TaskGraph
from src.app.core.utils.task_helpers import execute_task_with_progress
from src.app.core.worker.utils import get_task_status_safely

from .placement_storage import check_existing_placements, create_placements, get_keyword_suggestions


@observe(
    name="process_keyword_placement_for_graph",
    as_type="span",
    capture_input=False,
    capture_output=False
)
async def process_keyword_placement_for_graph(
    ctx_or_redis: Mapping[str, Any] | Redis | None,
    document_id: int,
    force: bool = False,
    only_missing: bool = False,
) -> dict[str, Any]:
    """Process keyword placements for a brief using graph-based approach. This function is used by the graph
    orchestrator for integrated brief processing.

    Args:
        ctx_or_redis: Either a worker context dictionary or a Redis client
        document_id: ID of the brief
        force: Whether to force reprocessing of placements

    Returns:
        dict[str, Any]: Results of the keyword placement process
    """
    logger.info(f"Processing keyword placements for brief {document_id} (force={force})")

    # Extract Redis client from context if needed
    redis = ctx_or_redis
    if isinstance(ctx_or_redis, Mapping) and "redis" in ctx_or_redis:
        redis = ctx_or_redis["redis"]

    assert isinstance(redis, Redis), "Redis client not found in context"
    # Define the task key for consistent tracking
    task_key = f"task:document_{document_id}:keyword_placement"

    # Use the standardized task execution pattern with progress tracking
    return await execute_task_with_progress(
        redis=redis,
        task_key=task_key,
        task_name="keyword_placement",
        document_id=document_id,
        task_function=_process_keyword_placement_core,
        function_args=[redis, document_id, force, only_missing],
        timeout=600,  # 10 minutes timeout
        progress_update_interval=5,
        should_update_metadata=True,
        completion_metadata={"force_reprocessing": force},
    )


async def _process_keyword_placement_core(
    redis: Redis, document_id: int, force: bool = False, only_missing: bool = False
) -> dict[str, Any]:
    """Core implementation of keyword placement processing wrapped by the progress tracker.

    Args:
        redis: Redis client
        document_id: ID of the brief
        force: Whether to force reprocessing of placements

    Returns:
        dict[str, Any]: Results of the keyword placement process
    """
    # Skip dependency check if force=True (for explicit recalculation API calls)
    if not force:
        # Check prerequisite task completion (keyword_extraction) first
        extraction_key = f"task:document_{document_id}:keyword_extraction"
        extraction_status: dict[str, Any] = await get_task_status_safely(redis, extraction_key, {})

        if not extraction_status or extraction_status.get("status") != "completed":
            error_msg = f"Keyword extraction not completed for brief {document_id}, status: {extraction_status}"
            logger.warning(error_msg)

            return {
                "status": "dependency_not_met",
                "message": "Keyword extraction must be completed first",
                "document_id": document_id,
            }
    else:
        logger.info(f"Force flag enabled, skipping prerequisite check for brief {document_id}")

    # Create task graph for keyword placement with a unique context ID
    task_graph = TaskGraph(f"keyword_placement_{document_id}")

    # Add tasks to the graph with clear naming
    task_graph.add_task("check_existing_placements", check_existing_placements, document_id, force)
    task_graph.add_task(
        "get_keyword_suggestions",
        get_keyword_suggestions,
        document_id,
        only_missing,
        redis,
    )

    # Define a wrapper function to use the results from get_keyword_suggestions
    async def create_placements_with_suggestions() -> int:
        # This will only be called after get_keyword_suggestions completes
        # task_graph.results will contain the results of completed tasks
        suggestions = task_graph.results.get("get_keyword_suggestions")
        return await create_placements(
            document_id, suggestions, force=force, only_missing=only_missing
        )

    task_graph.add_task("create_placements", create_placements_with_suggestions)

    # Define dependencies
    task_graph.add_dependency("get_keyword_suggestions", "check_existing_placements")
    task_graph.add_dependency("create_placements", "get_keyword_suggestions")

    try:
        # Execute the task graph with controlled concurrency
        results = await task_graph.execute(redis, max_concurrency=2)

        # Process results
        if "check_existing_placements" in results and results["check_existing_placements"] is False:
            # Skip processing - placements already exist and force is False
            return {
                "status": "skipped",
                "message": f"Placements already exist for brief {document_id}",
                "placements_created": 0,
            }

        # Check for errors in any task
        errors = []
        for task_name, result in results.items():
            if isinstance(result, Exception):
                errors.append({"task": task_name, "error": str(result)})

        # Get final result from create_placements task
        placements_created = 0
        if "create_placements" in results and not isinstance(results["create_placements"], Exception):
            placements_created = results["create_placements"]

        # Determine final status
        status = "failed" if errors else "completed"

        return {
            "status": status,
            "message": f"Created {placements_created} placements for brief {document_id}",
            "placements_created": placements_created,
            "tasks_completed": len([t for t in results if not isinstance(results[t], Exception)]),
            "total_tasks": len(task_graph.tasks),
            "errors": errors,
        }

    except Exception as e:
        logger.error(f"Error in keyword placement processing: {str(e)}")
        return {
            "status": "failed",
            "message": f"Error processing keyword placements: {str(e)}",
            "placements_created": 0,
            "error": str(e),
        }


async def analyze_and_create_keyword_placements_core(
    ctx_or_redis: Mapping[str, Any] | Redis, document_id: int, force: bool = False
) -> dict[str, Any]:
    """Core implementation for keyword placement analysis. This function is used by both the direct ARQ task and
    wrapper functions.

    Args:
        ctx_or_redis: Either a worker context dictionary or a Redis client
        document_id: ID of the brief
        force: Whether to force reprocessing of placements

    Returns:
        dict[str, Any]: Results of the analysis and placement creation
    """
    logger.info(f"Running core keyword placement analysis for brief {document_id} (force={force})")

    # Extract Redis client from context if needed
    redis = ctx_or_redis
    if isinstance(ctx_or_redis, dict) and "redis" in ctx_or_redis:
        redis = ctx_or_redis["redis"]
    assert isinstance(redis, Redis), "Redis client not found in context"

    # Define the task key for consistent tracking
    task_key = f"task:document_{document_id}:keyword_placement_core"

    # Use the standardized task execution pattern
    return await execute_task_with_progress(
        redis=redis,
        task_key=task_key,
        task_name="keyword_placement_core",
        document_id=document_id,
        task_function=_run_keyword_placement_graph,
        function_args=[redis, document_id, force],
        timeout=600,  # 10 minutes timeout
        progress_update_interval=5,
        should_update_metadata=False,
    )


async def _run_keyword_placement_graph(
    ctx_or_redis: Mapping[str, Any] | Redis, document_id: int, force: bool = False
) -> dict[str, Any]:
    """Run the keyword placement task graph.

    Args:
        ctx_or_redis: Either a worker context dictionary or a Redis client
        document_id: ID of the brief
        force: Whether to force reprocessing of placements

    Returns:
        dict[str, Any]: Results of the analysis and placement creation
    """
    # Extract Redis client from context if needed
    redis = ctx_or_redis
    if isinstance(ctx_or_redis, dict) and "redis" in ctx_or_redis:
        redis = ctx_or_redis["redis"]
    assert isinstance(redis, Redis), "Redis client not found in context"

    # Skip dependency check if force=True (for explicit recalculation API calls)
    if not force:
        # Check prerequisite task completion (keyword_extraction)
        extraction_key = f"task:document_{document_id}:keyword_extraction"
        extraction_status: dict[str, Any] = await get_task_status_safely(redis, extraction_key, {})

        if not extraction_status or extraction_status.get("status") != "completed":
            error_msg = f"Keyword extraction not completed for brief {document_id}, status: {extraction_status}"
            logger.warning(error_msg)

            return {
                "status": "dependency_not_met",
                "message": "Keyword extraction must be completed first",
                "document_id": document_id,
            }
    else:
        logger.info(
            f"Force flag enabled, skipping prerequisite check in _run_keyword_placement_graph for brief {document_id}"
        )

    # Create a dedicated task graph for this operation
    task_graph = TaskGraph(f"keyword_placement_core_{document_id}")

    # Add tasks to the graph
    task_graph.add_task("check_existing_placements", check_existing_placements, document_id, force)
    task_graph.add_task("get_keyword_suggestions", get_keyword_suggestions, document_id, redis)

    # Define a wrapper function to use the results from get_keyword_suggestions
    async def create_placements_with_suggestions() -> int:
        # This will only be called after get_keyword_suggestions completes
        # task_graph.results will contain the results of completed tasks
        suggestions = task_graph.results.get("get_keyword_suggestions")
        return await create_placements(document_id, suggestions)

    task_graph.add_task("create_placements", create_placements_with_suggestions)

    # Define dependencies
    task_graph.add_dependency("get_keyword_suggestions", "check_existing_placements")
    task_graph.add_dependency("create_placements", "get_keyword_suggestions")

    try:
        # Execute the task graph with controlled concurrency
        results = await task_graph.execute(redis, max_concurrency=2)

        # Process results
        if "check_existing_placements" not in results or results["check_existing_placements"] is False:
            # Skip processing - placements already exist and force is False
            logger.info(f"Skipping keyword placement for brief {document_id} - placements already exist and force=False")
            return {
                "status": "skipped",
                "message": f"Placements already exist for brief {document_id}",
                "placements_created": 0,
            }

        # Check for failed tasks
        errors = []
        for task_name, result in results.items():
            if isinstance(result, Exception):
                errors.append({"task": task_name, "error": str(result)})
                logger.error(f"Task {task_name} failed: {str(result)}")

        # Get final result from create_placements task
        placements_created = 0
        if "create_placements" in results and not isinstance(results["create_placements"], Exception):
            placements_created = results["create_placements"]

        # Determine status based on errors
        status = "failed" if errors else "completed"

        # Return detailed results
        return {
            "status": status,
            "message": f"Created {placements_created} placements for brief {document_id}",
            "placements_created": placements_created,
            "tasks_completed": len([t for t in results if not isinstance(results[t], Exception)]),
            "total_tasks": len(task_graph.tasks),
            "errors": errors if errors else None,
        }

    except Exception as e:
        logger.error(f"Error in core keyword placement analysis: {str(e)}")
        return {
            "status": "failed",
            "message": f"Error in keyword placement analysis: {str(e)}",
            "placements_created": 0,
            "error": str(e),
        }
