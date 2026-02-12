"""Utility functions for worker tasks."""

import asyncio
import contextlib
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime, timedelta
from logging import Logger
from typing import Any, TypedDict, TypeVar, cast
from urllib.parse import urlparse

from arq.connections import ArqRedis
from arq.jobs import Job
from loguru import logger
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.exceptions.generation_exceptions import GenerationFailedError
from src.app.core.redis_pool import get_arq_redis
from src.app.core.utils.redis_helpers import check_key_type, get_arq_job_status, safe_hmset
from src.app.core.worker.constants import WAIT_TIMEOUT, queue_name
from src.app.core.worker.db import get_db_session
from src.app.models.serp import CompetitorSnapshot
from src.app.models.tracked_page import TrackedPage
from src.app.utils import get_observation_meta

T = TypeVar("T")
R = TypeVar("R")


def get_deterministic_job_id(job_type: str, entity_id: int, additional_context: str = "") -> str:
    """Generate a deterministic job ID that will be the same regardless of when it's created. This ensures jobs are
    only enqueued once until they complete.

    Args:
        job_type: Type of job (e.g., 'analyze_content', 'extract_headings')
        entity_id: ID of the entity being processed (e.g., snapshot_id)
        additional_context: Optional string to further specify the job context

    Returns:
        A consistent job ID string
    """
    if additional_context:
        return f"{job_type}_{entity_id}_{additional_context}"
    return f"{job_type}_{entity_id}"


# consider removing
def get_job_timeouts(job_type: str) -> tuple[float, float]:
    """Get appropriate timeouts for different job types.

    Args:
        job_type: Type of job (e.g., 'extract_keywords', 'analyze_content')

    Returns:
        Tuple of (job_timeout, http_timeout) in seconds
    """
    # Default timeouts
    default_job_timeout = 600.0  # 10 minutes
    default_http_timeout = 30.0  # 30 seconds

    # Job-specific timeouts
    timeouts = {
        # AI-intensive tasks need longer timeouts
        "extract_keywords": (1200.0, 180.0),  # 20 min job, 3 min http
        "process_keyword_placement_for_graph": (1200.0, 180.0),  # 20 min job, 3 min http
        "analyze_competitor_content": (900.0, 120.0),  # 15 min job, 2 min http
        "process_brief": (3600.0, 60.0),  # 1 hour job, 1 min http
        # Network-intensive tasks
        "competitor_page_scrape": (600.0, 60.0),  # 10 min job, 1 min http
        "tracked_page_scrape": (600.0, 60.0),  # 10 min job, 1 min http
        "serp_api_search": (600.0, 60.0),  # 10 min job, 1 min http
        # Quick tasks
        "extract_headings_from_snapshot": (300.0, 30.0),  # 5 min job, 30 sec http
        "analyze_page_snapshot": (600.0, 60.0),  # 10 min job, 1 min http
        "attach_missing_sections": (300.0, 30.0),  # 5 min job, 30 sec http
        "fetch_page_performance": (600.0, 60.0),  # 10 min job, 1 min http
    }

    return timeouts.get(job_type, (default_job_timeout, default_http_timeout))


async def get_tracked_pages(document_id: int) -> Sequence[TrackedPage]:
    """Get all active tracked pages for a document.

    Args:
        document_id: ID of the document to get tracked pages for

    Returns:
        list of TrackedPage objects
    """
    logger.info(f"Fetching tracked pages for document {document_id}")

    async with get_db_session() as session:
        stmt = (
            select(TrackedPage)
            .where(TrackedPage.document_id == document_id, TrackedPage.is_deleted == False)
            .order_by(TrackedPage.created_at.desc())
        )
        result = await session.execute(stmt)
        tracked_pages: Sequence[TrackedPage] = result.scalars().all()

        logger.info(
            f"Found {len(tracked_pages)} tracked pages for document {document_id}"
        )
        return tracked_pages


# consider removing
def extract_domain(url: str) -> str:
    """Simple helper to extract a domain from a URL.

    Args:
        url: URL to extract domain from

    Returns:
        Domain name
    """
    parsed_uri = urlparse(url)
    return parsed_uri.netloc


async def check_snapshot_age(
    competitor_page_id: int, session: AsyncSession, logger_instance: Any
) -> tuple[bool, CompetitorSnapshot | None]:
    """Check if a competitor page has a recent snapshot (less than 3 months old).

    Args:
        competitor_page_id: ID of the competitor page
        session: Database session
        logger_instance: Logger instance

    Returns:
        Tuple of (should_skip: bool, existing_snapshot: Optional[CompetitorSnapshot])
        should_skip is True if there's a recent snapshot (< 3 months old)
    """
    # Check if we already have a successful snapshot
    stmt = (
        select(CompetitorSnapshot)
        .where(
            CompetitorSnapshot.competitor_page_id == competitor_page_id,
            CompetitorSnapshot.is_deleted == False,
            CompetitorSnapshot.status == "completed",
        )
        .order_by(CompetitorSnapshot.created_at.desc())
        .limit(1)
    )

    result = await session.execute(stmt)
    existing_snapshot = result.scalar_one_or_none()

    if existing_snapshot:
        # Check if the snapshot is recent (less than 3 months old)
        three_months_ago = datetime.now(UTC) - timedelta(days=90)
        if existing_snapshot.created_at > three_months_ago:
            logger_instance.info(f"Recent snapshot found for competitor page {competitor_page_id}, skipping scrape")
            return True, existing_snapshot
        else:
            logger_instance.info(
                f"Snapshot for competitor page {competitor_page_id} is older than 3 months, proceeding with scrape"
            )
    else:
        logger_instance.info(
            f"No existing snapshot found for competitor page {competitor_page_id}, proceeding with scrape"
        )

    return False, existing_snapshot


async def batch_process_with_semaphore(
    items: Sequence[T],
    process_func: Callable[[T], Awaitable[R]],
    batch_size: int = 10,
    max_concurrency: int = 5,
    delay_between_batches: float = 0.5,
) -> list[R]:
    """Process a list of items in batches with concurrency control.

    Args:
        items: List of items to process
        process_func: Async function that processes a single item
        batch_size: Number of items per batch
        max_concurrency: Maximum concurrent processes per batch
        delay_between_batches: Delay between processing batches

    Returns:
        List of results from processing all items
    """
    all_results = []

    # Process in batches
    for i in range(0, len(items), batch_size):
        batch = items[i : i + batch_size]
        batch_results = []

        # Create semaphore to limit concurrency within batch
        semaphore = asyncio.Semaphore(max_concurrency)

        # Define wrapper function that uses semaphore
        async def process_with_semaphore(item: T) -> R | None:
            async with semaphore:
                try:
                    return await process_func(item)
                except Exception as e:
                    logger.error(f"Error processing item: {e}")
                    return None

        # Process batch concurrently
        tasks = [process_with_semaphore(item) for item in batch]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Filter and add results
        for result in results:
            if isinstance(result, BaseException):
                logger.error(f"Exception in batch processing: {str(result)}")
            elif result is not None:
                batch_results.append(result)

        all_results.extend(batch_results)

        # Add delay between batches
        if i + batch_size < len(items):
            await asyncio.sleep(delay_between_batches)

    return all_results


async def batch_insert_keywords(
    db: AsyncSession,
    keywords: list[str],
    document_id: int,
    language: str,
    source: str = "extraction",
    ai_suggested: bool = False,
) -> list[int]:
    """Insert multiple keywords with a single operation.

    Args:
        db: Database session
        keywords: List of keyword strings
        document_id: Document ID to associate keywords with
        language: Language code for keywords
        source: Source of the keywords (e.g., "extraction", "user", "competitor")
        ai_suggested: Whether the keywords were suggested by AI

    Returns:
        List of created keyword IDs
    """
    if not keywords:
        return []

    # Remove duplicate keywords
    unique_keywords = list(dict.fromkeys(keywords))
    logger.info(f"Processing {len(unique_keywords)} unique keywords out of {len(keywords)} total")

    # Create unique keyword entries first
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    from src.app.models.seo import BriefKeyword, Keyword

    # Check if session is already in a transaction
    transaction_in_progress = db.in_transaction()

    try:
        # Step 1: Create or find keywords
        now = datetime.now(UTC)

        # Prepare values for bulk insert
        keyword_values = [
            {"keyword_text": kw, "language": language, "created_at": now, "updated_at": now, "is_deleted": False}
            for kw in unique_keywords
        ]

        # Simplified transaction handling - always use the current transaction or start a new one
        async with db.begin() if not transaction_in_progress else contextlib.nullcontext():
            # Bulk insert keywords with on conflict do nothing
            keyword_stmt = pg_insert(Keyword).values(keyword_values)
            keyword_stmt = keyword_stmt.on_conflict_do_nothing(constraint="uq_keyword_text_language")
            await db.execute(keyword_stmt)

            # Get IDs of all keywords (both new and existing)
            query = select(
                Keyword.id,
                Keyword.keyword_text,
                Keyword.volume,
                Keyword.kd,
                Keyword.intent,
            ).where(
                Keyword.keyword_text.in_(unique_keywords), Keyword.language == language
            )
            result = await db.execute(query)
            keyword_map = {
                k_txt: (k_id, k_vol, kd, k_int)
                for (k_id, k_txt, k_vol, kd, k_int) in result
            }

        # If no keywords were found/created, return empty list
        if not keyword_map:
            logger.warning("No keywords found or created")
            return []

        # Step 2: Create brief-keyword associations
        keyword_ids = [k_id for k_id, _, _, _ in keyword_map.values()]

        # Create brief-keyword associations in bulk
        brief_keyword_values = [
            {
                "document_id": document_id,
                "keyword_id": keyword_map[kw][0],
                "volume": keyword_map[kw][1],
                "kd": keyword_map[kw][2],
                "intent": keyword_map[kw][3],
                "created_at": now,
                "updated_at": now,
                "is_deleted": False,
                "is_primary": False,
                "suggested": False,
                "ai_suggested": ai_suggested,  # Use the parameter value instead of hardcoding True
                "source": source,  # Use the parameter value
            }
            for kw in unique_keywords
            if kw in keyword_map
        ]

        # Second transaction for brief-keyword associations
        if brief_keyword_values:
            async with db.begin() if not transaction_in_progress else contextlib.nullcontext():
                # Process in smaller batches to avoid PostgreSQL limitations
                batch_size = 50
                for i in range(0, len(brief_keyword_values), batch_size):
                    batch = brief_keyword_values[i : i + batch_size]
                    brief_keyword_stmt = pg_insert(BriefKeyword).values(batch)
                    brief_keyword_stmt = brief_keyword_stmt.on_conflict_do_update(
                        constraint="uq_document_keyword",
                        set_={"updated_at": now, "ai_suggested": ai_suggested, "source": source},
                    )
                    await db.execute(brief_keyword_stmt)

        # Return the keyword IDs
        return keyword_ids
    except Exception as e:
        logger.error(f"Error in keyword insertion: {str(e)}")
        if not transaction_in_progress:
            # Only raise if we started the transaction
            raise
        # If we're using an existing transaction, let the caller handle errors
        return []


async def wait_for_job_with_timeout(job: Job, timeout: float = WAIT_TIMEOUT, default_value: Any = None) -> Any:
    """Wait for a job result with a timeout.

    Args:
        job: The ARQ job to wait for
        timeout: Maximum seconds to wait (defaults to WAIT_TIMEOUT)
        default_value: Value to return if timeout occurs

    Returns:
        The job result if successful, or default_value if timeout occurs
    """
    try:
        return await asyncio.wait_for(job.result(), timeout=timeout)
    except TimeoutError:
        logger.warning(f"Timeout waiting for job {job.job_id} after {timeout}s")
        return default_value
    except GenerationFailedError as gen_err:
        logger.error(f"Generation failed for job {job.job_id}: {str(gen_err)}")
        raise gen_err
    except Exception as e:
        logger.error(f"Error getting job result for {job.job_id}: {str(e)}")
        return default_value


async def get_task_status_safely(redis: Redis, task_key: str, default: T | None = None) -> T | dict[str, Any]:
    """Safely get task status from Redis using our helper functions with type checking.

    Args:
        redis: Redis client
        task_key: Key for the task status hash
        default: Default value to return if key doesn't exist or has wrong type

    Returns:
        Task status dictionary or default value
    """
    try:
        # Use check_key_type to verify the key type and get the value
        is_hash, hash_data = await check_key_type(
            redis=redis,
            key=task_key,
            expected_type="hash",
            delete_if_wrong_type=False,
            return_default_if_wrong_type=True,
            default_value=default if default is not None else {},
        )

        # Return the hash data if valid, otherwise return the default
        return hash_data if is_hash else (default if default is not None else {})
    except Exception as e:
        logger.error(f"Error getting task status for {task_key}: {str(e)}")
        return default if default is not None else {}


async def get_batch_job_results(
    jobs: Sequence[Job], batch_size: int = 10, timeout_per_batch: int = 300, default_value: Any = None
) -> list[Any]:
    """Get results from multiple jobs with batching, timeouts, and error handling.

    Args:
        jobs: List of ARQ job objects
        batch_size: Number of jobs to process in each batch
        timeout_per_batch: Timeout in seconds for each batch
        default_value: Default value to return for failed or timed out jobs

    Returns:
        List of job results or default values for failed jobs
    """
    if not jobs:
        return []

    all_results = []
    for i in range(0, len(jobs), batch_size):
        batch = jobs[i : i + batch_size]

        try:
            # Calculate appropriate timeout based on remaining batches
            remaining_batches = (len(jobs) - i) / batch_size
            batch_timeout = min(timeout_per_batch, timeout_per_batch / max(remaining_batches, 1))

            # Prepare individual job result tasks with timeouts
            batch_tasks = [
                wait_for_job_with_timeout(job, timeout=batch_timeout, default_value=default_value) for job in batch
            ]

            # Wait for all jobs in this batch
            batch_results = await asyncio.gather(*batch_tasks, return_exceptions=True)

            # Process results, replacing exceptions with default values
            processed_results = []
            for result in batch_results:
                if isinstance(result, Exception):
                    logger.error(f"Error in batch job result: {str(result)}")
                    processed_results.append(default_value)
                else:
                    processed_results.append(result)

            all_results.extend(processed_results)

            # Add small delay between batches to avoid overwhelming the system
            if i + batch_size < len(jobs):
                await asyncio.sleep(0.5)

        except Exception as e:
            logger.error(f"Error processing batch of jobs: {str(e)}")
            # For batch failures, add default values for all jobs in the batch
            all_results.extend([default_value] * len(batch))

    return all_results


async def get_job_status_safely(job_id: str, redis: Redis | ArqRedis, default_status: str = "unknown") -> str:
    """Get ARQ job status safely handling different key types in Redis.

    Args:
        job_id: The job ID (with or without 'arq:job:' prefix)
        redis: Redis client
        default_status: Default status to return if job status cannot be determined

    Returns:
        str: Job status ('pending', 'queued', 'in_progress', 'complete', 'failed', etc.)
    """
    # Remove prefix if included
    if job_id.startswith("arq:job:"):
        job_id = job_id[8:]

    # Get job status using our helper that handles different key types
    job_info = await get_arq_job_status(redis, job_id, {"status": default_status})

    # Get the status from the info
    status: str = job_info.get("status", default_status)

    # Special handling for binary data
    if status in ["serialized", "binary"]:
        # For serialized/binary data, check if the job is still in the queue
        try:
            # Check if job is in the queue
            is_queued = await redis.zscore("arq:queue", job_id)
            if is_queued is not None:
                return "queued"

            # Check if job has a result
            result_exists = await redis.exists(f"arq:result:{job_id}")
            if result_exists:
                return "complete"

            # Otherwise, we assume it's in progress
            return "in_progress"
        except Exception:
            # If any error, return the original serialized/binary status
            return status

    # Return the status
    return status


class Diagnostics(TypedDict):
    key: str
    exists: bool
    type: str | None
    ttl: int | None
    size: int | None
    sample_data: dict | list | str | None
    issues: list[str]


# consider removing, no usage other than tests
async def diagnose_redis_key(redis: Redis, key: str, logger_instance: Logger | None = None) -> Diagnostics:
    """Diagnose issues with a Redis key and log detailed information.

    Args:
        redis: Redis client
        key: The Redis key to diagnose
        logger_instance: Optional logger instance (defaults to the module logger)

    Returns:
        dict: Diagnostic information about the key
    """
    log = logger_instance or logger
    diagnostics: Diagnostics = {
        "key": key,
        "exists": False,
        "type": None,
        "ttl": None,
        "size": None,
        "sample_data": None,
        "issues": [],
    }

    try:
        # Check if key exists
        exists = await redis.exists(key)
        diagnostics["exists"] = bool(exists)

        if not exists:
            diagnostics["issues"].append("Key does not exist")
            log.warning(f"Redis key '{key}' does not exist")
            return diagnostics

        # Get key type
        key_type = await redis.type(key)
        diagnostics["type"] = key_type.decode("utf-8") if isinstance(key_type, bytes) else key_type

        # Get TTL
        ttl = await redis.ttl(key)
        diagnostics["ttl"] = ttl
        if ttl == -1:
            diagnostics["issues"].append("Key has no expiration")
            log.warning(f"Redis key '{key}' has no expiration")
        elif ttl < 60:
            diagnostics["issues"].append(f"Key expires soon (in {ttl}s)")
            log.warning(f"Redis key '{key}' expires soon (in {ttl}s)")

        # Get size and sample data based on type
        if diagnostics["type"] == "hash":
            # For hash, get all fields and values
            data = await cast(Awaitable[dict], redis.hgetall(key))
            diagnostics["size"] = len(data) if data else 0
            # Convert bytes to strings for better readability
            sample_data = {}
            for k, v in data.items():
                k_str = k.decode("utf-8") if isinstance(k, bytes) else str(k)
                try:
                    # Try to decode as UTF-8, otherwise use str() representation
                    v_str = v.decode("utf-8") if isinstance(v, bytes) else str(v)
                except UnicodeDecodeError:
                    v_str = f"[Binary data ({len(v)} bytes)]"
                sample_data[k_str] = v_str
            diagnostics["sample_data"] = sample_data

        elif diagnostics["type"] == "string":
            # For string, get length and value
            size = await redis.strlen(key)
            diagnostics["size"] = size
            if size <= 1000:  # Only get sample if not too large
                value = await redis.get(key)

                # Check if it's binary data (like pickled objects)
                if isinstance(value, bytes) and (value.startswith(b"\x80\x04") or value.startswith(b"\x80\x03")):
                    # This is likely pickle data
                    diagnostics["sample_data"] = f"[Binary/Pickle data ({len(value)} bytes)]"
                else:
                    try:
                        # Try to decode as UTF-8
                        diagnostics["sample_data"] = value.decode("utf-8") if isinstance(value, bytes) else str(value)
                    except UnicodeDecodeError:
                        # If decoding fails, include information about the binary data
                        diagnostics["sample_data"] = f"[Binary data ({len(value)} bytes): {str(value)[:50]}...]"

        elif diagnostics["type"] == "list":
            # For list, get length and first few elements
            size = await cast(Awaitable[int], redis.llen(key))
            diagnostics["size"] = size
            if size > 0:
                elements = await cast(Awaitable[list], redis.lrange(key, 0, min(5, size - 1)))
                try:
                    diagnostics["sample_data"] = [
                        e.decode("utf-8") if isinstance(e, bytes) else str(e) for e in elements
                    ]
                except UnicodeDecodeError:
                    # If decoding fails, include information about binary elements
                    diagnostics["sample_data"] = [
                        f"[Binary data ({len(e)} bytes)]" if isinstance(e, bytes) else str(e) for e in elements
                    ]

        elif diagnostics["type"] == "set":
            # For set, get size and some members
            size = await cast(Awaitable[int], redis.scard(key))
            diagnostics["size"] = size
            if size > 0:
                members = await cast(Awaitable[set], redis.smembers(key))
                try:
                    diagnostics["sample_data"] = [
                        m.decode("utf-8") if isinstance(m, bytes) else str(m) for m in list(members)[:5]
                    ]
                except UnicodeDecodeError:
                    # If decoding fails, include information about binary members
                    diagnostics["sample_data"] = [
                        f"[Binary data ({len(m)} bytes)]" if isinstance(m, bytes) else str(m) for m in list(members)[:5]
                    ]

        # Log comprehensive diagnostic information
        log.info(
            f"Redis key '{key}' diagnostics: type={diagnostics['type']}, ttl={diagnostics['ttl']}s, size={diagnostics['size']}"
        )
        if diagnostics["issues"]:
            log.warning(f"Redis key '{key}' issues: {', '.join(diagnostics['issues'])}")

        return diagnostics

    except Exception as e:
        error_msg = f"Error diagnosing Redis key '{key}': {str(e)}"
        log.error(error_msg)
        diagnostics["issues"].append(error_msg)
        return diagnostics


# consider removing, no other use than tests
async def queue_task(task_name: str, task_args: list[Any], priority: int = 1, job_id: str | None = None) -> str:
    """Queue a task in the ARQ worker system.

    Args:
        task_name: Name of the task function to execute
        task_args: List of arguments to pass to the task
        priority: Task priority (1 is highest)
        job_id: Optional custom job ID

    Returns:
        Job ID string
    """
    logger.info(f"Queueing task {task_name} with args {task_args}")

    try:
        # Get ARQ Redis client
        redis = await get_arq_redis(None)

        # Generate job ID if not provided
        if not job_id:
            job_id = get_deterministic_job_id(task_name, task_args[0] if task_args else 0)

        # Enqueue the job
        job = await enqueue_job_with_observability_meta(
            redis,
            task_name,
            *task_args,
            _queue_name=queue_name,
            _job_id=job_id,
        )

        if job and job.job_id:
            logger.info(f"Successfully queued task {task_name} with job ID: {job.job_id}")
            return str(job.job_id)
        else:
            raise RuntimeError(f"Failed to enqueue task {task_name} - got None result")

    except Exception as e:
        logger.error(f"Error queueing task {task_name}: {str(e)}")
        raise


async def process_analysis_document(
    document_id: int,
    document_type: str,
    task_name: str,
    force: bool,
    get_document_func: Callable[[AsyncSession, int], Awaitable[Any]],
    db: AsyncSession,
) -> dict[str, str]:
    """Generic function to start processing an analysis document.

    Args:
        document_id: ID of the document to process
        document_type: Type of document (e.g., "CompetitorAnalysis", "KeywordAnalysis")
        task_name: Name of the task to queue (e.g., "process_competitor_analysis_with_graph")
        force: Whether to force reprocessing
        get_document_func: Function to get the document from database
        db: Database session

    Returns:
        dict with message and job_id

    Raises:
        HTTPException: If document not found or processing fails
    """
    from fastapi import HTTPException, status

    # Verify the document exists
    document = await get_document_func(db, document_id)
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{document_type} not found"
        )

    try:
        # Queue the processing task
        job_id = await queue_task(
            task_name=task_name,
            task_args=[document_id, force],
            priority=1,
        )

        return {
            "message": f"{document_type} {document_id} processing started",
            "job_id": str(job_id),
        }

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error starting {document_type} processing: {str(e)}"
        )


async def get_analysis_processing_status(
    document_id: int,
    document_type: str,
    context_prefix: str,
    get_document_func: Callable[[AsyncSession, int], Awaitable[Any]],
    request: Any,  # FastAPI Request object
    db: AsyncSession,
) -> dict[str, object]:
    """Generic function to get processing status for an analysis document.

    Args:
        document_id: ID of the document
        document_type: Type of document (e.g., "competitor_analysis", "keyword_analysis")
        context_prefix: Redis key prefix for the document type (e.g., "competitor_analysis", "keyword_analysis")
        get_document_func: Function to get the document from database
        request: FastAPI request object (for Redis access)
        db: Database session

    Returns:
        dict with status information

    Raises:
        HTTPException: If document not found or Redis error
    """
    from fastapi import HTTPException, status

    # Validate document
    document = await get_document_func(db, document_id)
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{document_type.replace('_', ' ').title()} not found"
        )

    redis = request.app.state.arq_redis
    context_id = f"{context_prefix}_{document_id}"
    graph_key = f"task_graph:{context_id}"

    try:
        # Read graph metadata
        graph_data = await redis.hgetall(graph_key)
        graph_data = {
            (k.decode() if isinstance(k, bytes) else k): (v.decode() if isinstance(v, bytes) else v)
            for k, v in graph_data.items()
        }

        # Read task statuses
        task_pattern = f"task:{context_id}:*"
        task_keys = await redis.keys(task_pattern)
        tasks: dict[str, dict[str, object]] = {}
        for key in task_keys:
            k = key.decode() if isinstance(key, bytes) else key
            name = k.split(":")[-1]
            data = await redis.hgetall(key)
            data = {
                (dk.decode() if isinstance(dk, bytes) else dk): (dv.decode() if isinstance(dv, bytes) else dv)
                for dk, dv in data.items()
            }
            tasks[name] = data

        # Compute progress
        completed = sum(1 for t in tasks.values() if t.get("status") == "completed")
        total = max(len(tasks), int(graph_data.get("task_count", 0)) or 0)
        progress = int(completed / total * 100) if total else 0

        return {
            "document_id": document_id,
            "document_type": document_type,
            "status": graph_data.get("status", "unknown"),
            "progress": progress,
            "tasks": tasks,
            "start_time": graph_data.get("start_time"),
            "end_time": graph_data.get("end_time"),
        }
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to read processing status: {str(e)}"
        )


async def is_valid_key_type(redis: Redis, key: str, expected_type: str) -> bool:
    """Check if a Redis key exists and has the expected type.

    Args:
        redis: Redis client
        key: Redis key to check
        expected_type: Expected Redis data type ('hash', 'string', 'list', etc.)

    Returns:
        bool: True if key exists and has expected type, False otherwise
    """
    try:
        key_match, _value = await check_key_type(redis, key, expected_type)
        return key_match
    except Exception as e:
        logger.error(f"Error checking key type for {key}: {e}")
        return False

# consider removing, no other use than tests
async def ensure_valid_hash_key(
    redis: Redis,
    status_key: str,
    initial_data: dict[str, Any],
    logger_instance: Any = None
) -> None:
    """Ensure a Redis key is a valid hash, recreating it if necessary.

    Args:
        redis: Redis client
        status_key: Redis key to validate/recreate
        initial_data: Initial data to set if key needs to be recreated
        logger_instance: Logger to use for warnings (optional)
    """
    log = logger_instance or logger

    is_valid = await is_valid_key_type(redis, status_key, "hash")
    if not is_valid:
        log.warning(f"Status key {status_key} is not a hash or doesn't exist, recreating")

        # Delete if exists (regardless of type)
        if await redis.exists(status_key):
            await redis.delete(status_key)
            await asyncio.sleep(0.1)  # Small delay to ensure deletion completes

        # Recreate with proper hash type
        await safe_hmset(redis, status_key, initial_data)

# TODO: consider removing - not currently used
async def create_task_monitor(
    redis: Redis,
    status_key: str,
    document_id: int,
    document_type: str,
    total_tasks: int,
    core_tasks: list[str],
    logger_instance: Any = None
) -> Callable[[], Awaitable[None]]:
    """Create a generic task monitor function for graph orchestrators.

    Args:
        redis: Redis client
        status_key: Redis key for status tracking
        document_id: ID of the document being processed
        document_type: Type of document ('brief', 'keyword_analysis', etc.)
        total_tasks: Total number of tasks in the workflow
        core_tasks: List of core task names
        logger_instance: Logger to use (optional)

    Returns:
        Callable: Async function that monitors task progress
    """
    log = logger_instance or logger

    async def task_monitor() -> None:
        completed_tasks = 0
        last_stored_progress = 0
        last_stored_task = "initialization"

        while True:
            try:
                # Ensure the status key is valid
                await ensure_valid_hash_key(
                    redis,
                    status_key,
                    {
                        "status": "processing",
                        "started_at": datetime.now(UTC).isoformat(),
                        "total_tasks": total_tasks,
                        "completed_tasks": completed_tasks,
                        "current_task": last_stored_task,
                        "progress": last_stored_progress,
                        "document_id": document_id,
                        "document_type": document_type
                    },
                    log
                )

                # Check task statuses
                current_task = last_stored_task
                progress = last_stored_progress

                # Count completed tasks
                completed_count = 0
                for task_name in core_tasks:
                    task_key = f"task:{document_type}_{document_id}:{task_name}"
                    task_status = await cast(
                        Awaitable[str | None], redis.hget(task_key, "status")
                    )

                    if task_status == "completed":
                        completed_count += 1
                    elif task_status in ["running", "in_progress"]:
                        current_task = task_name

                # Update progress if changed
                new_progress = int((completed_count / total_tasks) * 100) if total_tasks > 0 else 0

                if (completed_count != completed_tasks or
                    new_progress != last_stored_progress or
                    current_task != last_stored_task):

                    completed_tasks = completed_count
                    last_stored_progress = new_progress
                    last_stored_task = current_task

                    await safe_hmset(
                        redis,
                        status_key,
                        {
                            "completed_tasks": completed_tasks,
                            "progress": new_progress,
                            "current_task": current_task,
                            "updated_at": datetime.now(UTC).isoformat(),
                        }
                    )

                # Check if all tasks are completed
                if completed_tasks >= total_tasks:
                    await safe_hmset(
                        redis,
                        status_key,
                        {
                            "status": "completed",
                            "completed_at": datetime.now(UTC).isoformat(),
                            "progress": 100
                        }
                    )
                    break

                await asyncio.sleep(2)  # Check every 2 seconds

            except Exception as e:
                log.error(f"Error in task monitor: {str(e)}")
                await asyncio.sleep(5)  # Wait longer on error

    return task_monitor


async def enqueue_job_with_observability_meta(
    arq_redis: ArqRedis,
    function: str,
    *task_args: Any,
    _job_id: str | None = None,
    _queue_name: str | None = None,
    _defer_until: datetime | None = None,
    _defer_by: int | float | timedelta | None = None,
    _expires: int | float | timedelta | None = None,
    _job_try: int | None = None,
    **kwargs: Any,
) -> Job | None:
    """Enqueue a task graph in the ARQ worker system with observability metadata."""
    observability_meta = await get_observation_meta()
    kwargs.update(observability_meta)
    job = await arq_redis.enqueue_job(
        function,
        *task_args,
        _job_id=_job_id,
        _queue_name=_queue_name,
        _defer_until=_defer_until,
        _defer_by=_defer_by,
        _expires=_expires,
        _job_try=_job_try,
        **kwargs,
    )
    return job
