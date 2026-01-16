"""Insights processing functions.

This module contains functions for processing various types of AI insights including tracked page, competitor, and
performance insights.
"""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from arq import ArqRedis
from langfuse import observe
from loguru import logger
from redis.asyncio import Redis

from src.app.core.utils.circuit_breaker import CircuitBreaker
from src.app.core.utils.db_optimization import TaskGraph, optimized_transaction_pattern
from src.app.core.utils.task_helpers import (
    execute_arq_job_with_progress,
    execute_batch_tasks_with_progress,
    execute_task_with_progress,
)
from src.app.core.worker.constants import WAIT_TIMEOUT
from src.app.core.worker.utils import get_deterministic_job_id
from src.app.models.serp import BriefCompetitor
from src.app.models.tracked_page import TrackedPage
from sqlalchemy import select

from .data_fetching import get_competitors, get_performance_metrics, get_tracked_pages
from .metadata import update_ai_insights_metadata


async def process_ai_insights_for_graph(
    ctx_or_redis: Mapping[str, Any] | Redis, document_id: int, force: bool = False
) -> dict[str, Any]:
    """Process all AI insights for a document using graph-based approach. Uses TaskGraph for better dependency
    management and concurrency control.

    Args:
        ctx_or_redis: Either a worker context dictionary or a Redis client
        document_id: ID of the document
        force: If True, force reprocessing even if already completed

    Returns:
        dict[str, Any]: Results for all AI insights
    """
    logger.info(f"Processing AI insights for document {document_id} with force={force}")

    # Extract Redis client from context if needed
    redis = ctx_or_redis
    if isinstance(ctx_or_redis, dict) and "redis" in ctx_or_redis:
        redis = ctx_or_redis["redis"]
    assert isinstance(redis, Redis), "Redis client not found in context"

    # Define the task key for consistent tracking
    task_key = f"task:document_{document_id}:ai_insights"

    # Use the standardized task execution pattern with progress tracking
    return await execute_task_with_progress(
        redis=redis,
        task_key=task_key,
        task_name="ai_insights",
        document_id=document_id,
        task_function=_process_ai_insights_core,
        function_args=[redis, document_id, force],  # Pass force parameter to core function
        timeout=900,  # 15 minutes timeout
        progress_update_interval=5,
        should_update_metadata=True,
    )


async def _process_ai_insights_core(
    ctx_or_redis: Mapping[str, Any] | Redis, document_id: int, force: bool = False
) -> dict[str, Any]:
    """Core implementation of AI insights processing wrapped by the progress tracker.

    Args:
        ctx_or_redis: Either a worker context dictionary or a Redis client
        document_id: ID of the document
        force: If True, force reprocessing even if already completed

    Returns:
        dict[str, Any]: Results for all AI insights
    """
    # Extract Redis client from context if needed
    redis = ctx_or_redis
    if isinstance(ctx_or_redis, dict) and "redis" in ctx_or_redis:
        redis = ctx_or_redis["redis"]
    assert isinstance(redis, Redis), "Redis client not found in context"

    # Create task graph with a clear, unique context ID
    task_graph = TaskGraph(f"ai_insights_{document_id}")

    # Add tasks to the graph
    task_graph.add_task("tracked_page_insights", process_tracked_page_insights_core, redis, document_id)
    task_graph.add_task("competitor_insights", process_competitor_insights_core, redis, document_id)
    task_graph.add_task("performance_insights", process_performance_insights_core, redis, document_id)
    task_graph.add_task("update_metadata", update_ai_insights_metadata, document_id)

    # Define dependencies
    task_graph.add_dependency("update_metadata", "tracked_page_insights")
    task_graph.add_dependency("update_metadata", "competitor_insights")
    task_graph.add_dependency("update_metadata", "performance_insights")

    try:
        # Execute the task graph with controlled concurrency
        results = await task_graph.execute(redis, max_concurrency=3)

        # Check for errors
        errors = []
        failed_tasks = 0
        for task_name, result in results.items():
            if isinstance(result, Exception):
                error_msg = f"Error in {task_name}: {str(result)}"
                errors.append({"task": task_name, "error": str(result), "timestamp": datetime.now(UTC).isoformat()})
                failed_tasks += 1
                logger.error(f"Task {task_name} failed: {error_msg}")

        # Determine status based on errors
        completed_tasks = len(results) - failed_tasks
        status = "completed"
        if errors:
            status = "completed_with_errors" if completed_tasks > 0 else "failed"

        # Construct return data with detailed results
        return {
            "tracked_page_insights": results.get("tracked_page_insights", {}),
            "competitor_insights": results.get("competitor_insights", {}),
            "performance_insights": results.get("performance_insights", {}),
            "status": status,
            "errors": errors,
            "completed_tasks": completed_tasks,
            "total_tasks": len(task_graph.tasks),
        }

    except Exception as e:
        logger.error(f"Error in AI insights processing: {str(e)}")
        return {"status": "failed", "message": f"Error processing AI insights: {str(e)}", "error": str(e)}


async def process_tracked_page_insights_core(redis: ArqRedis, document_id: int) -> dict[str, Any]:
    """Core implementation for processing tracked page insights.

    Args:
        redis: Redis client
        document_id: ID of the document

    Returns:
        dict[str, Any]: Results of tracked page insights
    """
    logger.info(f"Processing tracked page insights for document {document_id}")

    # Get tracked pages using optimized DB pattern and circuit breaker
    circuit_breaker = CircuitBreaker("db-tracked-page-insights")

    try:
        tracked_pages = await circuit_breaker.execute(get_tracked_pages, document_id)

        if not tracked_pages:
            logger.warning(f"No tracked pages found for document {document_id}")
            return {"status": "no_tracked_pages", "document_id": document_id}

        # Define how to process an individual tracked page
        async def process_page(tracked_page: TrackedPage) -> Any:
            # Generate deterministic job ID
            job_id = get_deterministic_job_id("tracked_page_insights", tracked_page.id)

            # Execute the ARQ job with progress tracking
            return await execute_arq_job_with_progress(
                redis=redis,
                document_id=document_id,
                task_name=f"tracked_page_insights_{tracked_page.id}",
                job_func_name="generate_tracked_page_ai_insights",
                job_args={"tracked_page_id": tracked_page.id},
                timeout=WAIT_TIMEOUT,
            )

        # Process all tracked pages using batch helper with concurrency control
        results = await execute_batch_tasks_with_progress(
            redis=redis,
            document_id=document_id,
            task_name="tracked_page_insights",
            items=tracked_pages,
            process_item_func=process_page,
            concurrency_limit=3,
            item_name="tracked page",
        )

        # Format the results by tracked page ID
        formatted_results = {}

        # Check if results is a dictionary with a 'results' key (from execute_batch_tasks_with_progress)
        if isinstance(results, Mapping) and "results" in results:
            # Get results from the nested dictionary
            formatted_results = results["results"]
        else:
            # Fallback to our original logic
            for i, tracked_page in enumerate(tracked_pages):
                try:
                    assert isinstance(results, Sequence), "If results is not a mapping, it should be a sequence"
                    if i < len(results):
                        formatted_results[f"page_{tracked_page.id}"] = results[i]
                except (IndexError, KeyError, TypeError) as e:
                    logger.warning(f"Issue accessing result for tracked page {tracked_page.id}: {str(e)}")
                    # Add empty result to avoid missing entries
                    formatted_results[f"page_{tracked_page.id}"] = {
                        "status": "error",
                        "message": f"Result not available: {str(e)}",
                        "tracked_page_id": tracked_page.id,
                    }

        return {"status": "success", "results": formatted_results}

    except Exception as e:
        error_type = type(e).__name__
        logger.error(f"Error in tracked page insights: {error_type}: {str(e)}")

        if "Circuit" in error_type or "Circuit" in str(e):
            return {"status": "error", "message": f"Database service unavailable: {str(e)}"}

        return {"status": "error", "message": str(e)}


@observe(name="process_competitor_insights_core", as_type="span")
async def process_competitor_insights_core(redis: ArqRedis, document_id: int) -> dict[str, Any]:
    """Core implementation for processing competitor insights.

    Args:
        redis: Redis client
        document_id: ID of the document

    Returns:
        dict[str, Any]: Results of competitor insights
    """
    logger.info(f"Processing competitor insights for document {document_id}")

    # Get competitors using optimized DB pattern and circuit breaker
    circuit_breaker = CircuitBreaker("db-competitor-insights")

    try:
        competitors = await circuit_breaker.execute(get_competitors, document_id)

        if not competitors:
            logger.warning(f"No competitors found for brief {document_id}")
            return {"status": "no_competitors", "document_id": document_id}

        # Define how to process an individual competitor
        @observe(name="process_competitor", as_type="span")
        async def process_competitor(competitor: BriefCompetitor) -> Any:
            # Generate deterministic job ID
            job_id = get_deterministic_job_id("competitor_insights", competitor.id)

            # Execute the ARQ job with progress tracking
            return await execute_arq_job_with_progress(
                redis=redis,
                document_id=document_id,
                task_name=f"competitor_insights_{competitor.id}",
                job_func_name="generate_competitor_ai_insights",
                job_args={"brief_competitor_id": competitor.id},
                timeout=WAIT_TIMEOUT,
            )

        # Process all competitors using batch helper with concurrency control
        results = await execute_batch_tasks_with_progress(
            redis=redis,
            document_id=document_id,
            task_name="competitor_insights",
            items=competitors,
            process_item_func=process_competitor,
            concurrency_limit=3,
            item_name="competitor",
        )

        # Format the results by competitor ID
        formatted_results = {}

        # Check if results is a dictionary with a 'results' key (from execute_batch_tasks_with_progress)
        if isinstance(results, Mapping) and "results" in results:
            # Get results from the nested dictionary
            formatted_results = results["results"]
        else:
            # Fallback to our original logic
            for i, competitor in enumerate(competitors):
                try:
                    assert isinstance(results, Sequence), "If results is not a dict, it should be a sequence"
                    if i < len(results):
                        formatted_results[f"competitor_{competitor.id}"] = results[i]
                except (IndexError, KeyError, TypeError) as e:
                    logger.warning(f"Issue accessing result for competitor {competitor.id}: {str(e)}")
                    # Add empty result to avoid missing entries
                    formatted_results[f"competitor_{competitor.id}"] = {
                        "status": "error",
                        "message": f"Result not available: {str(e)}",
                        "competitor_id": competitor.id,
                    }

        return {"status": "success", "results": formatted_results}

    except Exception as e:
        error_type = type(e).__name__
        logger.error(f"Error in competitor insights: {error_type}: {str(e)}")

        if "Circuit" in error_type or "Circuit" in str(e):
            return {"status": "error", "message": f"Database service unavailable: {str(e)}"}

        return {"status": "error", "message": str(e)}


async def process_performance_insights_core(redis: ArqRedis, document_id: int) -> dict[str, Any]:
    """Core implementation for processing performance insights.

    Args:
        redis: Redis client
        document_id: ID of the brief

    Returns:
        dict[str, Any]: Results of performance insights
    """
    logger.info(f"Processing performance insights for brief {document_id}")

    # Get performance metrics using optimized DB pattern and circuit breaker
    circuit_breaker = CircuitBreaker("db-performance-insights")

    try:
        metrics = await circuit_breaker.execute(get_performance_metrics, document_id)

        if not metrics:
            logger.warning(f"No performance metrics found for brief {document_id}")
            return {"status": "no_metrics", "document_id": document_id}

        # Generate deterministic job ID
        job_id = get_deterministic_job_id("performance_insights", metrics.id)

        # Execute the ARQ job with progress tracking
        result = await execute_arq_job_with_progress(
            redis=redis,
            document_id=document_id,
            task_name=f"performance_insights_{metrics.id}",
            job_func_name="generate_performance_metrics_insights",
            job_args={"metrics_id": metrics.id},
            timeout=WAIT_TIMEOUT,
        )

        return {"status": "success", "result": result if result else {"status": "completed", "metrics_id": metrics.id}}

    except Exception as e:
        error_type = type(e).__name__
        logger.error(f"Error in performance insights: {error_type}: {str(e)}")

        if "Circuit" in error_type or "Circuit" in str(e):
            return {"status": "error", "message": f"Database service unavailable: {str(e)}"}

        return {"status": "error", "message": str(e)}
