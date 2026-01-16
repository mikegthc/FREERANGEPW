"""Brief analysis functions.

This module contains functions for analyzing content for briefs and the graph workflow entry point.
"""

import json
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

from langfuse import observe
from loguru import logger
from redis.asyncio import Redis
from sqlalchemy import select

from src.app.core.utils.common import get_nested
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.utils.redis_helpers import safe_hgetall, safe_hmset, update_task_status
from src.app.core.utils.task_helpers import execute_task_with_progress, update_brief_metadata
from src.app.core.worker.utils import get_tracked_pages
from src.app.models.seo import PageSnapshot
from src.app.models.serp import BriefCompetitor, CompetitorPage, CompetitorSnapshot

from .content_generation import generate_page_content
from .page_analysis import analyze_snapshot


@observe(name="process_unified_content_analysis_for_graph", as_type="span")
async def process_unified_content_analysis_for_graph(
    *args: dict[str, Any] | int, **kwargs: Redis | int | bool
) -> dict[str, Any]:
    """Process content analysis as part of the graph-based brief processing. Handles both tracked pages and
    competitor pages in a unified way.

    The function expects:
    - redis: Redis client instance
    - document_id: ID of the document to process
    - force: (Optional) If True, force reprocessing even if already completed

    These can be provided as positional arguments (redis, document_id, force),
    keyword arguments, or inside a context dictionary.

    Args:
        *args: Variable positional arguments
        **kwargs: Variable keyword arguments

    Returns:
        dict[str, Any]: Results of content analysis processing
    """
    try:
        # Log the invocation
        logger.info(f"Unified content analysis invoked with {len(args)} args and {len(kwargs)} kwargs")

        # Initialize variables
        redis = None
        document_id = None
        force = False

        # Simple extraction from kwargs first (most explicit)
        if "redis" in kwargs and isinstance(kwargs["redis"], Redis):
            redis = kwargs["redis"]
            logger.info("Found Redis in kwargs")

        if "document_id" in kwargs:
            document_id = kwargs["document_id"]
            logger.info(f"Found document_id in kwargs: {document_id}")

        if "force" in kwargs and isinstance(kwargs["force"], bool):
            force = kwargs["force"]
            logger.info(f"Found force in kwargs: {force}")

        # Handle standard positional args pattern (redis, document_id, force)
        if len(args) >= 2 and redis is None and document_id is None:
            if isinstance(args[0], Redis) and isinstance(args[1], int):
                redis = args[0]
                document_id = args[1]
                logger.info(f"Using standard positional args pattern (redis, document_id): {document_id}")

                # Check for force parameter
                if len(args) >= 3 and isinstance(args[2], bool):
                    force = args[2]
                    logger.info(f"Found force in positional args: {force}")

        # Check for context dict pattern
        for arg in args:
            if isinstance(arg, dict):
                # Try to find redis
                if redis is None and "redis" in arg:
                    redis = arg["redis"]
                    logger.info("Found Redis in context dict")

                # Try to find document_id
                if document_id is None and "document_id" in arg:
                    document_id = arg["document_id"]
                    logger.info(f"Found document_id in context dict: {document_id}")

                # Try to find force
                if "force" in arg:
                    force = arg["force"]
                    logger.info(f"Found force in context dict: {force}")

        # Check for int arg (assume it's document_id)
        if document_id is None:
            for arg in args:
                if isinstance(arg, int):
                    document_id = arg
                    logger.info(f"Found document_id as integer arg: {document_id}")
                    break

        # Validate we have the necessary parameters
        if document_id is None or not isinstance(document_id, int):
            raise ValueError("Missing or invalid document_id parameter")

        # Get Redis client if not provided
        if redis is None:
            logger.info("Redis client not provided, creating a new one")
            from src.app.core.redis_pool import get_redis_client_from_config

            redis = await get_redis_client_from_config()

        # Execute the content analysis task with progress tracking
        # Generic wrapper - determine document type and route accordingly
        from src.app.core.worker.tasks.document_tasks_generic import get_document_context
        from src.app.models.enums import DocumentType

        try:
            doc_context = await get_document_context(document_id)
            doc_type = doc_context["document_type"]
            logger.info(f"Processing content analysis for {doc_type.value} document {document_id}")
        except Exception as e:
            logger.error(f"Failed to get document context for {document_id}: {e}")
            return {"status": "error", "message": f"Document {document_id} not found or invalid"}

        if doc_type in (DocumentType.BRIEF, DocumentType.COMPETITOR_ANALYSIS):
            # For Brief documents, use the original implementation
            logger.info(f"Calling analyze_content_for_brief with document_id={document_id}, force={force}")
            return await execute_task_with_progress(
                redis=redis,
                task_key=f"task:document_{document_id}:content_analysis",
                task_name="content_analysis",
                document_id=document_id,
                task_function=analyze_content_for_brief,
                function_args=[
                    document_id,
                    redis,
                    force,
                ],  # Pass force parameter to the task function
                timeout=1800,  # 30 minutes timeout
                should_update_metadata=False,
            )

        elif doc_type in (DocumentType.KEYWORD_ANALYSIS):
            # For keyword analysis documents, content analysis is not applicable (no tracked/competitor pages to analyze)
            logger.info(f"Content analysis not applicable for {doc_type.value} {document_id}")
            return {"status": "skipped", "message": f"Content analysis not applicable for {doc_type.value}"}

        else:
            return {"status": "error", "message": f"Unsupported document type: {doc_type}"}

    except Exception as e:
        logger.error(f"Error in process_unified_content_analysis_for_graph: {str(e)}", exc_info=True)
        return {"status": "error", "message": str(e)}


async def analyze_content_for_brief(document_id: int, redis: Redis | None = None, force: bool = False) -> dict[str, Any]:
    """Analyze content for both tracked pages and competitor pages.

    Args:
        document_id: ID of the brief to analyze
        redis: Optional Redis client for status updates
        force: If True, force reprocessing even if already completed

    Returns:
        dict[str, Any]: Results of content analysis
    """
    logger.info(f"Analyzing content for brief {document_id}")

    # If redis client wasn't provided, get one
    if redis is None:
        logger.info("Redis client not provided, creating a new one")
        from src.app.core.redis_pool import get_redis_client_from_config

        try:
            redis = await get_redis_client_from_config()
        except Exception as e:
            logger.error(f"Failed to create Redis client: {str(e)}")
            # Continue without Redis - status updates will fail but content analysis can proceed
    assert redis is not None, "Redis client must be provided or created"

    try:
        # Get tracked pages
        tracked_pages = await get_tracked_pages(document_id)

        # Get competitor pages
        async with optimized_transaction_pattern() as session:
            # Using a short transaction for query only
            async with session.begin():
                # Get all competitor pages for the brief
                stmt_cp = (
                    select(CompetitorPage)
                    .join(BriefCompetitor, BriefCompetitor.competitor_page_id == CompetitorPage.id)
                    .where(BriefCompetitor.document_id == document_id, CompetitorPage.is_deleted == False)
                )
                result_cp = await session.execute(stmt_cp)
                competitor_pages = result_cp.scalars().all()

        logger.info(
            f"Found {len(tracked_pages)} tracked pages and {len(competitor_pages)} competitor pages for brief {document_id}"
        )

        # Calculate total pages for progress tracking
        total_pages = len(tracked_pages) + len(competitor_pages)
        processed_pages = 0

        # Update status for progress tracking
        status_key = f"task:document_{document_id}:content_analysis"
        await update_task_status(
            redis=redis,
            task_key=status_key,
            status="running",
            progress=0,
            task_name="content_analysis",
            metadata={"total_pages": total_pages, "processed_pages": 0, "started_at": datetime.now(UTC).isoformat()},
        )

        # Process all tracked pages
        tracked_results = {}
        for i, page in enumerate(tracked_pages):
            try:
                # Get latest snapshot
                async with optimized_transaction_pattern() as session:
                    async with session.begin():
                        stmt_ps = (
                            select(PageSnapshot)
                            .where(PageSnapshot.tracked_page_id == page.id, PageSnapshot.is_deleted == False)
                            .order_by(PageSnapshot.created_at.desc())
                            .limit(1)
                        )
                        result_ps = await session.execute(stmt_ps)
                        snapshot = result_ps.scalar_one_or_none()

                        if not snapshot or not snapshot.raw_html:
                            logger.warning(f"No valid snapshot found for tracked page {page.id}")
                            continue

                    # Create a minimal context for analyze_snapshot
                    ctx = {"redis": redis, "document_id": document_id}

                    # Use the unified analyze_snapshot function
                    result = await analyze_snapshot(ctx, snapshot.id)

                    # Extract title and analysis summary from snapshot content_analysis
                    if hasattr(snapshot, "content_analysis") and snapshot.content_analysis:
                        analysis_results = snapshot.content_analysis

                        # Add to results
                        tracked_results[page.id] = {
                            "url": page.main_url,
                            "snapshot_id": snapshot.id,
                            "title": get_nested(analysis_results, ["seo_metrics", "meta_tags", "title"], ""),
                            "analysis_summary": {
                                "word_count": get_nested(analysis_results, ["seo_metrics", "word_count"], 0),
                                "schemas_found": get_nested(analysis_results, ["structured_data", "schemas_found"], []),
                                "faqs_count": analysis_results.get("content_elements", {})
                                .get("faqs", {})
                                .get("count", 0),
                                "image_count": analysis_results.get("content_elements", {})
                                .get("images", {})
                                .get("count", 0),
                            },
                        }
                    else:
                        tracked_results[page.id] = {
                            "url": page.main_url,
                            "snapshot_id": snapshot.id,
                            "title": "",
                            "analysis_summary": {
                                "word_count": 0,
                                "schemas_found": [],
                                "faqs_count": 0,
                                "image_count": 0,
                            },
                        }

                    # Generate page content from markdown
                    await generate_page_content(snapshot.id)

                    # Update progress
                    processed_pages += 1
                    progress = int((processed_pages / total_pages) * 100) if total_pages > 0 else 0

                    # Update task status with progress
                    await update_task_status(
                        redis=redis,
                        task_key=status_key,
                        status="running",
                        progress=progress,
                        task_name="content_analysis",
                        metadata={
                            "total_pages": total_pages,
                            "processed_pages": processed_pages,
                            "current_page": f"tracked_page:{page.id}",
                            "page_url": page.main_url,
                        },
                    )

                    logger.info(
                        f"Successfully analyzed tracked page {page.id}: {page.main_url} ({processed_pages}/{total_pages})"
                    )
            except Exception as e:
                logger.error(f"Error analyzing tracked page {page.id}: {str(e)}")

        # Process competitor pages
        competitor_results = {}
        for c_page in competitor_pages:
            try:
                # Get latest snapshot
                async with optimized_transaction_pattern() as session:
                    async with session.begin():
                        stmt_cs = (
                            select(CompetitorSnapshot)
                            .where(
                                CompetitorSnapshot.competitor_page_id == c_page.id,
                                CompetitorSnapshot.is_deleted == False,
                            )
                            .order_by(CompetitorSnapshot.created_at.desc())
                            .limit(1)
                        )
                        result_cs = await session.execute(stmt_cs)
                        c_snapshot = result_cs.scalar_one_or_none()

                        if not c_snapshot or not c_snapshot.raw_html:
                            logger.warning(f"No valid snapshot found for competitor page {c_page.id}")
                            continue

                    # Create a minimal context for analyze_snapshot
                    ctx = {"redis": redis, "document_id": document_id}

                    # Use the unified analyze_snapshot function
                    result = await analyze_snapshot(ctx, c_snapshot.id)

                    # Extract data from snapshot content_analysis
                    if hasattr(c_snapshot, "content_analysis") and c_snapshot.content_analysis:
                        analysis_results = c_snapshot.content_analysis

                        competitor_results[c_page.id] = {
                            "url": c_page.url,
                            "snapshot_id": c_snapshot.id,
                            "domain": urlparse(c_page.url).netloc,
                            "title": get_nested(analysis_results, ["seo_metrics", "meta_tags", "title"], ""),
                            "analysis_summary": {
                                "word_count": get_nested(analysis_results, ["seo_metrics", "word_count"], 0),
                                "schemas_found": get_nested(analysis_results, ["structured_data", "schemas_found"], []),
                                "faqs_count": analysis_results.get("content_elements", {})
                                .get("faqs", {})
                                .get("count", 0),
                                "image_count": analysis_results.get("content_elements", {})
                                .get("images", {})
                                .get("count", 0),
                            },
                        }
                    else:
                        competitor_results[c_page.id] = {
                            "url": c_page.url,
                            "snapshot_id": c_snapshot.id,
                            "domain": urlparse(c_page.url).netloc,
                            "title": "",
                            "analysis_summary": {
                                "word_count": 0,
                                "schemas_found": [],
                                "faqs_count": 0,
                                "image_count": 0,
                            },
                        }

                    # Update progress
                    processed_pages += 1
                    progress = int((processed_pages / total_pages) * 100) if total_pages > 0 else 0

                    # Update task status with progress
                    await update_task_status(
                        redis=redis,
                        task_key=status_key,
                        status="running",
                        progress=progress,
                        task_name="content_analysis",
                        metadata={
                            "total_pages": total_pages,
                            "processed_pages": processed_pages,
                            "current_page": f"competitor_page:{c_page.id}",
                            "page_url": c_page.url,
                        },
                    )

                    logger.info(
                        f"Successfully analyzed competitor page {c_page.id}: {c_page.url} ({processed_pages}/{total_pages})"
                    )
            except Exception as e:
                logger.error(f"Error analyzing competitor page {c_page.id}: {str(e)}")

        # Update brief metadata with analysis results
        await update_brief_metadata(
            document_id=document_id,
            metadata={
                "content_analysis_results": {
                    "tracked_pages_analyzed": len(tracked_results),
                    "competitor_pages_analyzed": len(competitor_results),
                    "completed_at": datetime.now(UTC).isoformat(),
                },
                "tasks": {"content_analysis": {"completed": True, "completed_at": datetime.now(UTC).isoformat()}},
            },
        )

        # Final status update
        await update_task_status(
            redis=redis,
            task_key=status_key,
            status="completed",
            progress=100,
            task_name="content_analysis",
            metadata={
                "total_pages": total_pages,
                "processed_pages": processed_pages,
                "completed_at": datetime.now(UTC).isoformat(),
                "tracked_pages_analyzed": len(tracked_results),
                "competitor_pages_analyzed": len(competitor_results),
                "completed": True,  # Add this field for frontend compatibility
            },
        )

        # Also update the task chain key that the frontend is polling
        task_chain_key = f"document:{document_id}:task_chain"
        try:
            # Get existing tasks data
            task_data = await safe_hgetall(redis, task_chain_key, {})

            # Get tasks JSON if it exists
            tasks_str = task_data.get("tasks", "{}")
            tasks = {}

            try:
                if isinstance(tasks_str, bytes):
                    tasks_str = tasks_str.decode("utf-8")
                tasks = json.loads(tasks_str)
            except (json.JSONDecodeError, TypeError):
                tasks = {}

            # Update the content_analysis task
            now = datetime.now(UTC).isoformat()
            tasks["content_analysis"] = {
                "completed": True,
                "started_at": get_nested(tasks, ["content_analysis", "started_at"], now),
                "completed_at": now,
            }

            # Update the task chain
            await safe_hmset(
                redis=redis,
                key=task_chain_key,
                mapping={
                    "tasks": json.dumps(tasks),
                    "updated_at": now,
                    "progress": "100",  # Make sure progress is updated too
                },
                expire_seconds=86400,  # 24 hours TTL
            )

            logger.info(f"Updated task chain status for content_analysis in brief {document_id}")
        except Exception as e:
            logger.error(f"Error updating task chain status: {str(e)}")
            # Continue despite this error - the main task has completed successfully

        # Create a simplified version to avoid serialization issues
        simplified_results = {
            "status": "completed",
            "tracked_pages_analyzed": len(tracked_results),
            "competitor_pages_analyzed": len(competitor_results),
            "tracked_urls": [data.get("url", "") for data in tracked_results.values()],
            "competitor_urls": [data.get("url", "") for data in competitor_results.values()],
            "completion_time": datetime.now(UTC).isoformat(),
        }

        # Return minimal data to prevent serialization issues
        return simplified_results

    except Exception as e:
        logger.error(f"Error in content analysis for brief {document_id}: {str(e)}")

        # Update task status to failed
        try:
            status_key = f"task:document_{document_id}:content_analysis"
            await update_task_status(
                redis=redis, task_key=status_key, status="failed", task_name="content_analysis", error=str(e)
            )
        except Exception as status_error:
            logger.error(f"Failed to update error status: {str(status_error)}")

        raise
