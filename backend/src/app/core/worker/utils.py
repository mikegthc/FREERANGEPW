"""Utility functions for worker tasks."""
from typing import Optional, Dict, Any, Tuple, List
from src.app.models.seo import TrackedPage
from src.app.models.serp import CompetitorSnapshot
from src.app.core.worker.db import get_db_session
from loguru import logger
from sqlalchemy import or_, select
from urllib.parse import urlparse
from datetime import datetime, UTC, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
import asyncio
from src.app.core.worker.constants import WAIT_TIMEOUT
from src.app.core.utils.redis_helpers import update_task_status, safe_hgetall, check_key_type, get_arq_job_status

def get_deterministic_job_id(job_type: str, entity_id: int, additional_context: str = "") -> str:
    """
    Generate a deterministic job ID that will be the same regardless of when it's created.
    This ensures jobs are only enqueued once until they complete.
    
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

def get_job_timeouts(job_type: str) -> Tuple[float, float]:
    """
    Get appropriate timeouts for different job types.
    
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
        'extract_keywords': (1200.0, 180.0),  # 20 min job, 3 min http
        'analyze_and_create_keyword_placements': (1200.0, 180.0),  # 20 min job, 3 min http
        'analyze_competitor_content': (900.0, 120.0),  # 15 min job, 2 min http
        'process_brief': (3600.0, 60.0),  # 1 hour job, 1 min http
        
        # Network-intensive tasks
        'competitor_page_scrape': (600.0, 60.0),  # 10 min job, 1 min http
        'tracked_page_scrape': (600.0, 60.0),  # 10 min job, 1 min http
        'serp_api_search': (600.0, 60.0),  # 10 min job, 1 min http
        
        # Quick tasks
        'extract_headings_from_snapshot': (300.0, 30.0),  # 5 min job, 30 sec http
        'analyze_page_snapshot': (600.0, 60.0),  # 10 min job, 1 min http
        'attach_missing_sections': (300.0, 30.0),  # 5 min job, 30 sec http
        'fetch_page_performance': (600.0, 60.0),  # 10 min job, 1 min http
    }
    
    return timeouts.get(job_type, (default_job_timeout, default_http_timeout)) 

async def get_tracked_pages(brief_id: int) -> List[TrackedPage]:
    """
    Get all active tracked pages for a brief.
    
    Args:
        brief_id: ID of the brief to get tracked pages for
        
    Returns:
        List of TrackedPage objects
    """
    logger.info(f"Fetching tracked pages for brief {brief_id}")
    
    async with get_db_session() as session:
        stmt = (
            select(TrackedPage)
            .where(
                TrackedPage.brief_id == brief_id,
                TrackedPage.is_deleted == False
            )
            .order_by(TrackedPage.created_at.desc())
        )
        result = await session.execute(stmt)
        tracked_pages = result.scalars().all()
        
        logger.info(f"Found {len(tracked_pages)} tracked pages for brief {brief_id}")
        return tracked_pages

def extract_domain(url: str) -> str:
    """
    Simple helper to extract a domain from a URL.
    
    Args:
        url: URL to extract domain from
        
    Returns:
        Domain name
    """
    parsed_uri = urlparse(url)
    return parsed_uri.netloc

async def check_snapshot_age(
    competitor_page_id: int,
    session: AsyncSession,
    logger_instance: Any
) -> tuple[bool, Optional[CompetitorSnapshot]]:
    """
    Check if a competitor page has a recent snapshot (less than 3 months old).
    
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
            CompetitorSnapshot.status == "completed"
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
            logger_instance.info(f"Snapshot for competitor page {competitor_page_id} is older than 3 months, proceeding with scrape")
    else:
        logger_instance.info(f"No existing snapshot found for competitor page {competitor_page_id}, proceeding with scrape")
    
    return False, existing_snapshot

async def batch_process_with_semaphore(
    items, 
    process_func, 
    batch_size=10, 
    max_concurrency=5, 
    delay_between_batches=0.5
):
    """
    Process a list of items in batches with concurrency control.
    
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
        batch = items[i:i + batch_size]
        batch_results = []
        
        # Create semaphore to limit concurrency within batch
        semaphore = asyncio.Semaphore(max_concurrency)
        
        # Define wrapper function that uses semaphore
        async def process_with_semaphore(item):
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
            if isinstance(result, Exception):
                logger.error(f"Exception in batch processing: {str(result)}")
            elif result is not None:
                batch_results.append(result)
        
        all_results.extend(batch_results)
        
        # Add delay between batches
        if i + batch_size < len(items):
            await asyncio.sleep(delay_between_batches)
    
    return all_results

async def batch_insert_keywords(db: AsyncSession, keywords: List[str], brief_id: int, language: str):
    """
    Insert multiple keywords with a single operation.
    
    Args:
        db: Database session
        keywords: List of keyword strings
        brief_id: Brief ID to associate keywords with
        language: Language code for keywords
        
    Returns:
        List of created keyword IDs
    """
    if not keywords:
        return []
    
    # Remove duplicate keywords to avoid the "ON CONFLICT DO UPDATE command cannot affect row a second time" error
    unique_keywords = list(dict.fromkeys(keywords))
    logger.info(f"Processing {len(unique_keywords)} unique keywords out of {len(keywords)} total")
    
    # Create unique keyword entries first
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from src.app.models.seo import Keyword, BriefKeyword
    
    # Step 1: Create or find keywords
    keyword_map = {}
    now = datetime.now(UTC)
    
    # Prepare values for bulk insert
    keyword_values = [
        {"keyword_text": kw, "language": language, "created_at": now, "updated_at": now, "is_deleted": False}
        for kw in unique_keywords
    ]
    
    # Check if session is already in a transaction
    transaction_in_progress = db.in_transaction()
    
    try:
        if not transaction_in_progress:
            # Start a new transaction if none exists
            async with db.begin():
                # Bulk insert keywords with on conflict do nothing
                keyword_stmt = pg_insert(Keyword).values(keyword_values)
                keyword_stmt = keyword_stmt.on_conflict_do_nothing(
                    constraint='uq_keyword_text_language'
                )
                await db.execute(keyword_stmt)
                
                # Get IDs of all keywords (both new and existing)
                query = select(Keyword.id, Keyword.keyword_text).where(
                    Keyword.keyword_text.in_(unique_keywords),
                    Keyword.language == language
                )
                result = await db.execute(query)
                keyword_map = {row[1]: row[0] for row in result}
        else:
            # Execute within existing transaction
            # Bulk insert keywords with on conflict do nothing
            keyword_stmt = pg_insert(Keyword).values(keyword_values)
            keyword_stmt = keyword_stmt.on_conflict_do_nothing(
                constraint='uq_keyword_text_language'
            )
            await db.execute(keyword_stmt)
            
            # Get IDs of all keywords (both new and existing)
            query = select(Keyword.id, Keyword.keyword_text).where(
                Keyword.keyword_text.in_(unique_keywords),
                Keyword.language == language
            )
            result = await db.execute(query)
            keyword_map = {row[1]: row[0] for row in result}
    except Exception as e:
        logger.error(f"Error in keyword insertion: {str(e)}")
        if not transaction_in_progress:
            # Only raise if we started the transaction
            raise
        # If we're using an existing transaction, let the caller handle errors
        return []
    
    # If no keywords were found/created, return empty list
    if not keyword_map:
        logger.warning("No keywords found or created")
        return []
    
    # Step 2: Create brief-keyword associations
    keyword_ids = []
    
    # Now create brief-keyword associations in bulk
    brief_keyword_values = [
        {
            "brief_id": brief_id,
            "keyword_id": keyword_map[kw],
            "created_at": now,
            "updated_at": now,
            "is_deleted": False,
            "is_primary": False,
            "suggested": False,
            "ai_suggested": True,
            "source": "extraction",  # Adding source field
        }
        for kw in unique_keywords if kw in keyword_map
    ]
    
    # Second transaction - for brief-keyword associations
    if brief_keyword_values:
        try:
            if not transaction_in_progress:
                # Start a new transaction if none exists
                async with db.begin():
                    # Process in smaller batches to avoid PostgreSQL limitations
                    # PostgreSQL has a limit on the number of parameters in a single query
                    batch_size = 50  # Adjust based on your needs
                    for i in range(0, len(brief_keyword_values), batch_size):
                        batch = brief_keyword_values[i:i + batch_size]
                        brief_keyword_stmt = pg_insert(BriefKeyword).values(batch)
                        brief_keyword_stmt = brief_keyword_stmt.on_conflict_do_update(
                            constraint="uq_brief_keyword",
                            set_={"updated_at": now}
                        )
                        await db.execute(brief_keyword_stmt)
            else:
                # Execute within existing transaction
                batch_size = 50
                for i in range(0, len(brief_keyword_values), batch_size):
                    batch = brief_keyword_values[i:i + batch_size]
                    brief_keyword_stmt = pg_insert(BriefKeyword).values(batch)
                    brief_keyword_stmt = brief_keyword_stmt.on_conflict_do_update(
                        constraint="uq_brief_keyword",
                        set_={"updated_at": now}
                    )
                    await db.execute(brief_keyword_stmt)
            
            # Store successful IDs
            keyword_ids = [keyword_map[kw] for kw in unique_keywords if kw in keyword_map]
        except Exception as e:
            logger.error(f"Error in brief-keyword association: {str(e)}")
            if not transaction_in_progress:
                # Only raise if we started the transaction
                raise
            # Return the keyword IDs we created even if associations failed
            keyword_ids = list(keyword_map.values())
    else:
        keyword_ids = list(keyword_map.values())
    
    # Return the keyword IDs
    return keyword_ids

async def wait_for_job_with_timeout(job, timeout=WAIT_TIMEOUT, default_value=None):
    """
    Wait for a job result with a timeout.
    
    Args:
        job: The ARQ job to wait for
        timeout: Maximum seconds to wait (defaults to WAIT_TIMEOUT)
        default_value: Value to return if timeout occurs
        
    Returns:
        The job result if successful, or default_value if timeout occurs
    """
    try:
        return await asyncio.wait_for(job.result(), timeout=timeout)
    except asyncio.TimeoutError:
        logger.warning(f"Timeout waiting for job {job.job_id} after {timeout}s")
        return default_value
    except Exception as e:
        logger.error(f"Error getting job result for {job.job_id}: {str(e)}")
        return default_value

async def get_task_status_safely(redis, task_key, default=None):
    """
    Safely get task status from Redis using our helper functions with type checking.
    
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
            default_value=default if default is not None else {}
        )
        
        # Return the hash data if valid, otherwise return the default
        return hash_data if is_hash else (default if default is not None else {})
    except Exception as e:
        logger.error(f"Error getting task status for {task_key}: {str(e)}")
        return default if default is not None else {}

async def get_batch_job_results(jobs, batch_size=10, timeout_per_batch=300, default_value=None):
    """
    Get results from multiple jobs with batching, timeouts, and error handling.
    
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
        batch = jobs[i:i + batch_size]
        
        try:
            # Calculate appropriate timeout based on remaining batches
            remaining_batches = (len(jobs) - i) / batch_size
            batch_timeout = min(timeout_per_batch, timeout_per_batch / max(remaining_batches, 1))
            
            # Prepare individual job result tasks with timeouts
            batch_tasks = [
                wait_for_job_with_timeout(job, timeout=batch_timeout, default_value=default_value) 
                for job in batch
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

async def get_job_status_safely(job_id: str, redis, default_status: str = "unknown") -> str:
    """
    Get ARQ job status safely handling different key types in Redis.
    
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
    status = job_info.get("status", default_status)
    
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

async def diagnose_redis_key(redis, key, logger_instance=None):
    """
    Diagnose issues with a Redis key and log detailed information.
    
    Args:
        redis: Redis client
        key: The Redis key to diagnose
        logger_instance: Optional logger instance (defaults to the module logger)
    
    Returns:
        dict: Diagnostic information about the key
    """
    log = logger_instance or logger
    diagnostics = {
        "key": key,
        "exists": False,
        "type": None,
        "ttl": None,
        "size": None,
        "sample_data": None,
        "issues": []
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
        diagnostics["type"] = key_type.decode('utf-8') if isinstance(key_type, bytes) else key_type
        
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
            data = await redis.hgetall(key)
            diagnostics["size"] = len(data) if data else 0
            # Convert bytes to strings for better readability
            sample_data = {}
            for k, v in data.items():
                k_str = k.decode('utf-8') if isinstance(k, bytes) else str(k)
                try:
                    # Try to decode as UTF-8, otherwise use str() representation
                    v_str = v.decode('utf-8') if isinstance(v, bytes) else str(v)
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
                if isinstance(value, bytes) and (value.startswith(b'\x80\x04') or value.startswith(b'\x80\x03')):
                    # This is likely pickle data
                    diagnostics["sample_data"] = f"[Binary/Pickle data ({len(value)} bytes)]"
                else:
                    try:
                        # Try to decode as UTF-8
                        diagnostics["sample_data"] = value.decode('utf-8') if isinstance(value, bytes) else str(value)
                    except UnicodeDecodeError:
                        # If decoding fails, include information about the binary data
                        diagnostics["sample_data"] = f"[Binary data ({len(value)} bytes): {str(value)[:50]}...]"
            
        elif diagnostics["type"] == "list":
            # For list, get length and first few elements
            size = await redis.llen(key)
            diagnostics["size"] = size
            if size > 0:
                elements = await redis.lrange(key, 0, min(5, size-1))
                try:
                    diagnostics["sample_data"] = [e.decode('utf-8') if isinstance(e, bytes) else str(e) for e in elements]
                except UnicodeDecodeError:
                    # If decoding fails, include information about binary elements
                    diagnostics["sample_data"] = [f"[Binary data ({len(e)} bytes)]" if isinstance(e, bytes) else str(e) for e in elements]
                
        elif diagnostics["type"] == "set":
            # For set, get size and some members
            size = await redis.scard(key)
            diagnostics["size"] = size
            if size > 0:
                members = await redis.smembers(key)
                try:
                    diagnostics["sample_data"] = [m.decode('utf-8') if isinstance(m, bytes) else str(m) for m in list(members)[:5]]
                except UnicodeDecodeError:
                    # If decoding fails, include information about binary members
                    diagnostics["sample_data"] = [f"[Binary data ({len(m)} bytes)]" if isinstance(m, bytes) else str(m) for m in list(members)[:5]]
            
        # Log comprehensive diagnostic information
        log.info(f"Redis key '{key}' diagnostics: type={diagnostics['type']}, ttl={diagnostics['ttl']}s, size={diagnostics['size']}")
        if diagnostics["issues"]:
            log.warning(f"Redis key '{key}' issues: {', '.join(diagnostics['issues'])}")
            
        return diagnostics
            
    except Exception as e:
        error_msg = f"Error diagnosing Redis key '{key}': {str(e)}"
        log.error(error_msg)
        diagnostics["issues"].append(error_msg)
        return diagnostics