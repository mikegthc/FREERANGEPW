"""
Module: keyword_tasks.py
Contains functions:
  - extract_keywords_from_snapshot
  - extract_keywords
  - calculate_competitor_usage_and_gap
  - get_related_keywords_semrush
  - get_google_autocomplete_suggestions
  - generate_keywords_from_seed
  - get_keyword_intents
  - get_keyword_embeddings
  - score_keywords
  - get_keyword_data_from_semrush
  - process_keyword_extraction_for_graph
  - process_keyword_placement_for_graph
Moved from keyword_extraction.py.
"""

import asyncio
import re
from datetime import UTC, datetime
from typing import Any, List, Optional, Dict
import numpy as np
from arq.worker import Retry, Worker
from loguru import logger
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from redis.asyncio import Redis
from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.core.worker.db import get_db_session
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.utils.circuit_breaker import CircuitBreaker
from src.app.models.seo import Brief, BriefKeyword, Keyword, PageSnapshot, TrackedPage, BriefSection, Placement
from src.app.models.serp import (
    BriefCompetitor,
    CompetitorPage,
    CompetitorSnapshot,
    CompetitorSnapshotKeyword,
)
from src.app.services.ai_service import (
    AIService,
    KeywordEmbeddingRequest,
    KeywordExtractionRequest,
    KeywordGenerationRequest,
    KeywordIntentRequest,
)
from src.app.services.semrush_service import (
    SemrushKeywordDataRequest,
    SemrushKeywordRequest,
    SemrushService,
)
from src.app.services.serp_service import SerpApiKeywordRequest
from src.app.core.worker.utils import (
    get_tracked_pages, 
    get_deterministic_job_id, 
    batch_insert_keywords, 
    batch_process_with_semaphore, 
    wait_for_job_with_timeout
)
from src.app.core.worker.constants import (
    MAX_RETRIES,
    RETRY_DELAY,
    HTTP_TIMEOUT,
    DB_TRANSACTION_TIMEOUT,
    JOB_TIMEOUT,
    WAIT_TIMEOUT,
    queue_name,
    MAX_KEYWORDS
)
from src.app.core.utils.db_optimization import optimized_transaction_pattern
import json

async def extract_keywords_from_snapshot(ctx: Worker, snapshot_id: int, brief_id: int, source: str = 'tracked_page'):
    """Extract keywords from a snapshot with optimized DB handling."""
    log = logger.bind(snapshot_id=snapshot_id, brief_id=brief_id, source=source)
    log.info("Starting keyword extraction")

    try:
        # Use optimized transaction pattern instead of simple session
        async with optimized_transaction_pattern() as session:
            # Step 1: Query data with a short transaction
            snapshot = None
            brief = None
            has_existing_keywords = False
            
            async with session.begin():
                # Get the snapshot based on source
                if source == 'competitor':
                    snapshot = await session.get(CompetitorSnapshot, snapshot_id)
                    if not snapshot:
                        raise ValueError(f"CompetitorSnapshot with id {snapshot_id} not found")
                else:
                    snapshot = await session.get(PageSnapshot, snapshot_id)
                    if not snapshot:
                        raise ValueError(f"PageSnapshot with id {snapshot_id} not found")
                
                # Check if keywords have already been extracted
                if (snapshot.page_metadata and snapshot.page_metadata.get("keyword_extraction_timestamp")):
                    # Check for existing keyword associations
                    if source == 'competitor':
                        stmt = select(CompetitorSnapshotKeyword).where(
                            CompetitorSnapshotKeyword.competitor_snapshot_id == snapshot_id
                        ).limit(1)
                    else:
                        stmt = select(BriefKeyword).where(
                            BriefKeyword.brief_id == brief_id,
                        ).limit(1)

                    result = await session.execute(stmt)
                    has_existing_keywords = result.scalar_one_or_none() is not None
                
                # Get the brief
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief with id {brief_id} not found")
                # Commit happens here, releasing locks
            
            # Early return if already processed (outside the transaction)
            if has_existing_keywords:
                log.info(f"Keywords already extracted for snapshot {snapshot_id}")
                return f"Keywords already extracted for snapshot {snapshot_id}"
            
            if not snapshot.markdown_content:
                logger.warning(f"No markdown content found for snapshot {snapshot_id}")
                return "No markdown content found"
            
            # Step 2: Process data without holding locks
            # Initialize AI service with circuit breaker
            ai_service = AIService()  # Already uses circuit breaker internally
            
            # Check content size for potential timeout issues
            content_size = len(snapshot.markdown_content)
            if content_size > 100000:  # 100KB of text is quite large
                log.warning(f"Very large content detected: {content_size} characters. This may cause timeouts.")
            
            # Extract keywords with full error handling and timeout
            request = KeywordExtractionRequest(
                content=snapshot.markdown_content,
                language=brief.language.value,
                max_keywords=MAX_KEYWORDS,
                focus_keyword=brief.focus_keyword,
                prompt=f"""Extract relevant keywords from the content that are related to '{brief.focus_keyword}'. 
                Return ONLY the keywords themselves, one per line. 
                DO NOT include any explanatory text, introductions, or conclusions.
                DO NOT include phrases like 'here are some keywords' or 'based on the content'.
                DO NOT include any formatting or punctuation.
                Each line should contain exactly one keyword or key phrase.
                Example format:
                keyword one
                keyword two
                keyword three"""
            )
            
            # Make the API call with circuit breaker (internal to AIService)
            try:
                response = await ai_service.extract_keywords(request)
            except Retry as retry_error:
                # If we get a retry exception, log appropriately but re-raise to let ARQ handle it
                log.warning(f"Timeout or rate limit encountered during keyword extraction. Retrying with {retry_error.defer}s delay.")
                raise  # Re-raise to let ARQ handle the retry
            except Exception as e:
                # For other exceptions, we'll handle them directly
                error_message = str(e) if str(e) else "Unknown AI API error"
                log.error(f"Error extracting keywords: {error_message}")
                raise Exception(f"AI service error: {error_message}")
            
            # Check if the response contains an error
            if response.error:
                error_message = response.error if response.error and response.error.strip() else "Unknown AI API error"
                log.error(f"Error extracting keywords: {error_message}")
                raise Exception(f"AI service error: {error_message}")
            
            # Validate we have at least some keywords
            if not response.keywords or len(response.keywords) < 2:  # Require at least 2 keywords
                log.warning(f"AI returned too few keywords: {len(response.keywords) if response.keywords else 0}")
                if len(response.keywords or []) == 0:
                    # If we got no keywords, raise an exception to retry
                    raise Retry(defer=RETRY_DELAY * 2)
            
            # Filter branded keywords
            filtered_keywords = []
            for kw in response.keywords:
                is_branded = False
                for branded_kw in settings.BRAND_NAMES:
                    if branded_kw.lower() in kw.lower():
                        is_branded = True
                        break
                if not is_branded:
                    filtered_keywords.append(kw)
            
            # Log how many keywords we filtered out
            branded_count = len(response.keywords) - len(filtered_keywords)
            if branded_count > 0:
                log.info(f"Filtered out {branded_count} branded keywords")
            
            # Step 3: Update database in a new transaction
            async with session.begin():
                # Update snapshot metadata with extraction timestamp
                refreshed_snapshot = None
                if source == 'competitor':
                    refreshed_snapshot = await session.get(CompetitorSnapshot, snapshot_id)
                else:
                    refreshed_snapshot = await session.get(PageSnapshot, snapshot_id)
                
                if refreshed_snapshot:
                    refreshed_snapshot.page_metadata = {
                        **(refreshed_snapshot.page_metadata or {}),
                        "keyword_extraction_timestamp": datetime.now(UTC).isoformat()
                    }
            
            # Step 4: Store keywords using batch insert in a separate session
            processed_keywords = 0
            async with get_db_session() as keyword_session:
                try:
                    # Use the batch insert function for better performance
                    keyword_ids = await batch_insert_keywords(
                        db=keyword_session,
                        keywords=filtered_keywords,
                        brief_id=brief_id,
                        language=brief.language.value.lower()
                    )
                    
                    # If this is a competitor snapshot, create the competitor-keyword associations
                    if source == 'competitor':
                        # Create competitor snapshot keyword associations in bulk
                        now = datetime.now(UTC)
                        competitor_keyword_values = [
                            {
                                "competitor_snapshot_id": snapshot.id,
                                "keyword_id": keyword_id,
                                "created_at": now,
                                "updated_at": now,
                                "coverage_score": 0.0,
                                "is_deleted": False
                            }
                            for keyword_id in keyword_ids
                        ]
                        
                        if competitor_keyword_values:
                            competitor_keyword_stmt = pg_insert(CompetitorSnapshotKeyword).values(competitor_keyword_values)
                            competitor_keyword_stmt = competitor_keyword_stmt.on_conflict_do_nothing(
                                constraint='uq_competitor_snapshot_keyword'
                            )
                            await keyword_session.execute(competitor_keyword_stmt)
                            await keyword_session.commit()
                    
                    log.info(f"Successfully inserted {len(keyword_ids)} keywords from {source} snapshot {snapshot_id}")
                    processed_keywords = len(keyword_ids)
                except Exception as e:
                    log.error(f"Error in batch keyword insertion: {str(e)}")
                    # Fall back to original individual insertion logic with proper error handling
                    processed_keywords = 0
                    for keyword_text in filtered_keywords:
                        try:
                            # Use PostgreSQL-specific insert with ON CONFLICT
                            stmt = (
                                pg_insert(Keyword)
                                .values(
                                    keyword_text=keyword_text,
                                    language=brief.language.value.lower(),
                                    created_at=datetime.now(UTC),
                                    is_deleted=False
                                )
                                .on_conflict_do_nothing(
                                    constraint='uq_keyword_text_language'
                                )
                                .returning(Keyword.id)
                            )
                            result = await keyword_session.execute(stmt)
                            keyword_id = result.scalar_one_or_none()

                            # If keyword_id is None, it means the keyword already exists, so get its ID
                            if keyword_id is None:
                                stmt = select(Keyword.id).where(
                                    Keyword.keyword_text == keyword_text,
                                    Keyword.language == brief.language.value.lower()
                                    )
                                result = await keyword_session.execute(stmt)
                                keyword_id = result.scalar_one()

                            # Create snapshot-keyword link if not exists
                            if source == 'competitor':
                                # Use the model directly with the correct constraint name
                                snapshot_keyword_stmt = (
                                    pg_insert(CompetitorSnapshotKeyword)
                                    .values(
                                        competitor_snapshot_id=snapshot.id,
                                        keyword_id=keyword_id,
                                        created_at=datetime.now(UTC),
                                        updated_at=datetime.now(UTC),
                                        coverage_score=0.0,
                                        is_deleted=False
                                    )
                                    .on_conflict_do_nothing(
                                        constraint='uq_competitor_snapshot_keyword'
                                    )
                                )
                                await keyword_session.execute(snapshot_keyword_stmt)

                            # Create brief-keyword link if not exists
                            stmt = (
                                pg_insert(BriefKeyword)
                                .values(
                                    brief_id=brief_id,
                                    keyword_id=keyword_id,
                                    source=source,
                                    importance=0.0,
                                    is_primary=False,
                                    created_at=datetime.now(UTC),
                                    updated_at=datetime.now(UTC)
                                )
                                .on_conflict_do_nothing(
                                    constraint='uq_brief_keyword'
                                )
                            )
                            await keyword_session.execute(stmt)
                            
                            # Commit changes for this keyword
                            await keyword_session.commit()
                            processed_keywords += 1

                        except Exception as e:
                            await keyword_session.rollback()
                            # No need to rollback explicitly - it will be handled by the context manager
                            logger.error(f"Error processing keyword '{keyword_text}': {str(e)}")
            
            return f"Successfully extracted {processed_keywords} keywords from {source} snapshot {snapshot_id}"

    except Retry as retry_error:
        # This is a special case for retryable errors - we need to let ARQ handle it
        logger.warning(f"Retryable error with {retry_error.defer}s delay for snapshot_id {snapshot_id}")
        raise  # Re-raise Retry exception to let ARQ handle it properly
    except Exception as e:
        logger.error(f"Error in keyword extraction: {str(e)} - for snapshot_id {snapshot_id}")
        # If it's a Retry, let ARQ handle it, otherwise wrap in a more informative exception
        raise Exception(f"Failed to extract keywords: {str(e)}")

async def extract_keywords(ctx: Worker, brief_id: int):
    """
    Extract keywords for a brief with optimized batching and concurrency.
    """
    logger.info(f"Extracting keywords for brief: {brief_id}")
    redis = ctx['redis']

    try:
        # Step 1: Get the brief and check for primary keyword
        brief = None
        focus_keyword = None
        
        async with optimized_transaction_pattern() as session:
            # Step 1a: Query data with a short transaction
            async with session.begin():
                # Get brief data
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief {brief_id} not found")
                if not brief.focus_keyword:
                    raise ValueError(f"No focus keyword found for brief {brief_id}")
                
                # Check for primary keyword
                stmt = select(BriefKeyword).where(
                    BriefKeyword.brief_id == brief_id,
                    BriefKeyword.is_primary.is_(True)
                )
                result = await session.execute(stmt)
                focus_keyword = result.scalar_one_or_none()
                # Commit happens automatically when block ends
        
        # Handle focus keyword if needed in a separate transaction
        if not focus_keyword and brief:
            async with optimized_transaction_pattern() as session:
                logger.info("Focus keyword not added to the keyword tables, adding")
                # Step 1b: Query existing keyword
                db_keyword = None
                async with session.begin():
                    stmt = select(Keyword).where(
                        Keyword.keyword_text == brief.focus_keyword,
                        Keyword.language == brief.language.value.lower(),
                    )
                    result = await session.execute(stmt)
                    db_keyword = result.scalar_one_or_none()
                
                # Step 1c: Create keyword if needed
                if not db_keyword:
                    async with session.begin():
                        db_keyword = Keyword(
                            keyword_text=brief.focus_keyword,
                            language=brief.language.value.lower(),
                        )
                        session.add(db_keyword)
                        await session.commit()  # Explicitly commit
                
                # Step 1d: Check existing brief keyword
                async with session.begin():
                    stmt = select(BriefKeyword).where(
                        BriefKeyword.brief_id == brief_id,
                        BriefKeyword.keyword_id == db_keyword.id,
                    )
                    result = await session.execute(stmt)
                    focus_keyword = result.scalar_one_or_none()
                
                # Step 1e: Update or create brief keyword
                async with session.begin():
                    if focus_keyword:
                        focus_keyword.is_primary = True
                        session.add(focus_keyword)
                    else:
                        focus_keyword = BriefKeyword(
                            brief_id=brief_id,
                            keyword_id=db_keyword.id,
                            is_primary=True,
                        )
                        session.add(focus_keyword)
                    # Commit happens automatically when block ends
        
        # Step 2: Get tracked pages and competitors in a separate transaction
        tracked_pages = []
        competitors = []
        
        async with optimized_transaction_pattern() as session:
            # Get tracked pages
            tracked_pages = await get_tracked_pages(brief_id)
            
            # Get competitors
            async with session.begin():
                stmt = (
                    select(CompetitorPage)
                    .join(BriefCompetitor)
                    .where(BriefCompetitor.brief_id == brief_id)
                )
                result = await session.execute(stmt)
                competitors = result.scalars().all()
            
            logger.info(f"Found {len(competitors)} competitors and {len(tracked_pages)} tracked pages to extract keywords from for brief {brief_id}")
        
        # Step 3: Submit extraction jobs
        # IMPROVEMENT 2: Create job submission batches with optimization parameters
        max_concurrent_jobs = 10  # Adjust based on your system capacity
        job_submission_timeout = 300  # 5 minutes total for all job submissions
        
        # IMPROVEMENT 3: Function to batch submit keyword extraction jobs
        async def batch_submit_extraction_jobs(
            items, 
            job_type, 
            batch_size=5, 
            source='tracked_page'
        ):
            """Submit jobs in batches and collect job handles"""
            all_jobs = []
            
            # Process items in batches to avoid flooding the queue
            for i in range(0, len(items), batch_size):
                batch = items[i:i + batch_size]
                batch_jobs = []
                
                # Create semaphore to limit concurrent job submission
                semaphore = asyncio.Semaphore(max_concurrent_jobs)
                
                # Define job submission with retry and error handling
                async def submit_job_with_retry(item):
                    async with semaphore:  # Limit concurrent submissions
                        retry_count = 0
                        max_retries = MAX_RETRIES
                        job = None
                        
                        # Use a new session for each job submission
                        async with optimized_transaction_pattern() as job_session:
                            while retry_count < max_retries and job is None:
                                try:
                                    # Get appropriate snapshot based on item type
                                    snapshot = None
                                    async with job_session.begin():
                                        if job_type == 'tracked_page':
                                            result = await job_session.execute(
                                                select(PageSnapshot)
                                                .where(PageSnapshot.tracked_page_id == item.id)
                                                .order_by(PageSnapshot.scraped_at.desc())
                                                .limit(1)
                                            )
                                            snapshot = result.scalar_one_or_none()
                                        else:  # competitor
                                            # Check if competitor is blacklisted
                                            is_black_listed = False
                                            for domain_name in settings.DOMAIN_BLACKLIST:
                                                if domain_name in item.url:
                                                    is_black_listed = True
                                                    break
                                            if is_black_listed:
                                                logger.info(f"Competitor page {item.url} is black listed, skipping keyword extraction")
                                                return None
                                                
                                            result = await job_session.execute(
                                                select(CompetitorSnapshot)
                                                .where(CompetitorSnapshot.competitor_page_id == item.id)
                                                .order_by(CompetitorSnapshot.scraped_at.desc())
                                                .limit(1)
                                            )
                                            snapshot = result.scalar_one_or_none()
                                    
                                    if not snapshot:
                                        logger.warning(f"No snapshot found for {job_type} {item.id}, skipping")
                                        return None
                                    
                                    # Generate deterministic job ID
                                    job_id = get_deterministic_job_id(
                                        "extract_keywords_from_snapshot_", 
                                        snapshot.id, 
                                        f"brief_{brief_id}"
                                    )
                                    
                                    # Enqueue job
                                    job = await redis.enqueue_job(
                                        'extract_keywords_from_snapshot',
                                        snapshot.id,
                                        brief_id,
                                        source=source if job_type == 'tracked_page' else 'competitor',
                                        _queue_name=queue_name,
                                        _job_id=job_id
                                    )
                                    
                                    if job is None:
                                        logger.info(f"Job already queued for {job_type} {item.id}")
                                        # Create a pseudo-job reference for tracking
                                        return {"already_queued": True, "item_id": item.id}
                                    
                                    logger.info(f"Successfully queued extraction job for {job_type} {item.id}")
                                    return job
                                    
                                except Exception as e:
                                    retry_count += 1
                                    wait_time = min(2 ** retry_count, 30)  # Exponential backoff, max 30 sec
                                    logger.error(f"Error enqueueing job (attempt {retry_count}/{max_retries}): {str(e)}")
                                    await asyncio.sleep(wait_time)
                            
                            if job is None:
                                logger.error(f"Failed to enqueue job for {job_type} {item.id} after {max_retries} attempts")
                                return None
                
                # Submit jobs for this batch concurrently
                tasks = [submit_job_with_retry(item) for item in batch]
                batch_results = await asyncio.gather(*tasks, return_exceptions=True)
                
                # Filter out None results and exceptions
                for result in batch_results:
                    if isinstance(result, Exception):
                        logger.error(f"Exception in job submission: {str(result)}")
                    elif result is not None:
                        batch_jobs.append(result)
                
                all_jobs.extend(batch_jobs)
                # Small delay between batches to avoid rate limits
                await asyncio.sleep(0.5)
            
            return all_jobs

        # IMPROVEMENT 4: Submit jobs in parallel for different sources
        submit_tasks = []
        
        # Queue tracked page extraction
        if tracked_pages:
            submit_tasks.append(batch_submit_extraction_jobs(
                tracked_pages, 'tracked_page', batch_size=5, source='tracked_page'
            ))
        
        # Queue competitor extraction
        if competitors:
            submit_tasks.append(batch_submit_extraction_jobs(
                competitors, 'competitor', batch_size=5, source='competitor'
            ))
            
        # Queue SEMrush related keywords
        semrush_job = await redis.enqueue_job(
            "get_related_keywords_semrush",
            brief_id,
            _queue_name=queue_name,
            _job_id=f"related_keywords_semrush_{brief_id}"
        )
        
        # Wait for all job submissions with timeout
        try:
            submission_results = await asyncio.wait_for(
                asyncio.gather(*submit_tasks, return_exceptions=True),
                timeout=job_submission_timeout
            )
            
            # Flatten job lists and filter out None values
            extraction_jobs = []
            for result in submission_results:
                if isinstance(result, list):
                    extraction_jobs.extend([job for job in result if job is not None])
                elif isinstance(result, Exception):
                    logger.error(f"Exception in batch submission: {str(result)}")
            
            if semrush_job:
                extraction_jobs.append(semrush_job)
                logger.info(f"Queued job for getting related keywords from semrush: {brief_id}")
            else:
                logger.error("Failed to queue job for getting related keywords")
            
            logger.info(f"Successfully queued {len(extraction_jobs)} extraction jobs")
        except asyncio.TimeoutError:
            logger.error(f"Timed out submitting extraction jobs after {job_submission_timeout} seconds")
            extraction_jobs = []
        
        # Step 4: Process job results
        # IMPROVEMENT 5: Wait for results in batches with proper error handling
        batch_size = 10  # Process results in batches of 10
        results_timeout = 600  # 10 minutes total to wait for all results
        
        # Only process actual ARQ jobs (not pseudo-job references)
        actual_jobs = [job for job in extraction_jobs if not isinstance(job, dict)]
        
        try:
            completed = 0
            failed = 0
            
            # Process in batches to avoid memory issues with many concurrent awaits
            for i in range(0, len(actual_jobs), batch_size):
                batch = actual_jobs[i:i + batch_size]
                
                # Calculate remaining time for this batch
                remaining_batches = (len(actual_jobs) - i) / batch_size
                batch_timeout = results_timeout / max(remaining_batches, 1)
                
                try:
                    batch_results = await asyncio.wait_for(
                        asyncio.gather(*[job.result() for job in batch], return_exceptions=True),
                        timeout=batch_timeout
                    )
                    
                    # Process batch results
                    for result in batch_results:
                        if isinstance(result, Exception):
                            logger.error(f"Job failed with error: {str(result)}")
                            failed += 1
                        else:
                            completed += 1
                            logger.info(f"Job completed: {result}")
                    
                except asyncio.TimeoutError:
                    logger.error(f"Batch {i // batch_size + 1} timed out after {batch_timeout} seconds")
                    failed += len(batch)
            
            # Log completion status
            if failed > 0:
                logger.warning(f"Completed {completed} jobs with {failed} failures")
            else:
                logger.info(f"Successfully completed all {completed} extraction jobs")
            
            # Summary object for metadata
            result = {
                "completed": completed,
                "failed": failed,
                "total": len(actual_jobs)
            }
            
        except Exception as e:
            logger.error(f"Error waiting for extraction jobs: {str(e)}")
            result = {
                "error": str(e),
                "status": "failed"
            }
        
        # Step 5: Process additional tasks
        # Initialize gap calculation job to None
        gap_job = None
        
        # Try to enqueue gap calculation
        try:
            # Enqueue competitor usage and gap calculation
            gap_job = await redis.enqueue_job(
                "calculate_competitor_usage_and_gap",
                brief_id,
                _queue_name=queue_name,
                _job_id=f"gap_calculation_{brief_id}"
            )
        except Exception as e:
            logger.error(f"Failed to enqueue gap calculation: {str(e)}")
        
        # Wait for gap calculation to complete (required for scoring)
        if gap_job:
            try:
                await gap_job.result(timeout=180)
                logger.info("Competitor usage and gap calculation completed")
            except Exception as e:
                logger.error(f"Failed to calculate competitor usage and gap: {str(e)}")
        
        # Step 6: Score keywords
        score_job = await redis.enqueue_job(
            "score_keywords",
            brief_id,
            _queue_name=queue_name,
            _job_id=f"score_keywords_{brief_id}"
        )
        
        if score_job:
            try:
                await score_job.result(timeout=180)
                logger.info("Keyword scoring completed")
            except Exception as e:
                logger.error(f"Failed to score keywords: {str(e)}")
        else:
            logger.error("Failed to queue job for scoring keywords")
        
        # Step 7: Update brief metadata in a final transaction
        async with optimized_transaction_pattern() as session:
            # Step 7a: Fetch the latest brief data
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief {brief_id} not found")
            
            # Step 7b: Prepare metadata - Safely handle brief.brief_metadata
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
                "keyword_extraction_completed_at": datetime.now(UTC).isoformat(),
                "keyword_extraction_results": result if isinstance(result, dict) else {"status": "error", "message": str(result)}
            }
            
            # Step 7c: Update with a new transaction
            async with session.begin():
                # Refresh the brief in case it was modified
                brief = await session.get(Brief, brief_id)
                if brief:
                    brief.brief_metadata = metadata
        
        return f"✅ Successfully extracted keywords"
        
    except Exception as e:
        logger.error(f"Error in keyword extraction for brief {brief_id}: {str(e)}")
        if isinstance(e, Retry):
            raise
        raise Exception(f"Failed to extract keywords: {str(e)}")

async def calculate_competitor_usage_and_gap(ctx: Worker, brief_id: int):
    """Calculate competitor usage and gap with optimized DB access."""
    logger.info(f"Calculating competitor usage and gap for brief {brief_id}")
    
    try:
        # Use optimized transaction pattern to reduce lock time
        async with optimized_transaction_pattern() as session:
            # Step 1: Query data with a short transaction
            keywords = []
            competitors = []
            tracked_snapshot = None
            
            async with session.begin():
                # Get keywords
                stmt = (
                    select(BriefKeyword, Keyword.keyword_text)
                    .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                    .where(BriefKeyword.brief_id == brief_id)
                )
                result = await session.execute(stmt)
                keywords = result.all()
                
                # Get competitor IDs
                stmt = (
                    select(CompetitorPage.id)
                    .join(BriefCompetitor)
                    .where(BriefCompetitor.brief_id == brief_id)
                )
                result = await session.execute(stmt)
                competitor_ids = result.scalars().all()
                
                # Get competitor snapshots
                stmt = (
                    select(CompetitorSnapshot)
                    .where(CompetitorSnapshot.competitor_page_id.in_(competitor_ids))
                    .distinct(CompetitorSnapshot.competitor_page_id)
                    .order_by(CompetitorSnapshot.competitor_page_id, CompetitorSnapshot.scraped_at.desc())
                )
                result = await session.execute(stmt)
                competitors = result.scalars().all()
                
                # Get tracked page snapshot - FIXED: Get only the most recent snapshot
                stmt = (
                    select(PageSnapshot)
                    .join(TrackedPage, PageSnapshot.tracked_page_id == TrackedPage.id)
                    .where(TrackedPage.brief_id == brief_id)
                    .order_by(PageSnapshot.scraped_at.desc())
                    .limit(1)
                )
                result = await session.execute(stmt)
                tracked_snapshot = result.scalar_one_or_none()
                # Commit happens here, releasing locks
            
            # Step 2: Validate data outside of transaction
            if not keywords:
                logger.info(f"No keywords found for brief {brief_id}")
                raise ValueError(f"No keywords found for brief {brief_id}")
                
            if not competitors:
                logger.info(f"No competitors found for brief {brief_id}")
                raise ValueError(f"No competitors found for brief {brief_id}")
                
            if not tracked_snapshot:
                logger.info(f"No tracked page snapshot found for brief {brief_id}")
                raise ValueError(f"No tracked page snapshot found for brief {brief_id}")
            
            # Step 3: Process data without holding locks
            # Pre-compile regex patterns for better performance
            regex_patterns = {
                keyword_text: re.compile(rf'\b{re.escape(keyword_text)}\b', re.IGNORECASE)
                for _, keyword_text in keywords
            }
            
            # Initialize progress tracking
            total_keywords = len(keywords)
            processed_keywords = 0
            
            # Prepare the updates for bulk processing
            updates = []
            batch_size = 50  # Process in batches of 50
            
            # Process keywords in batches
            for i in range(0, len(keywords), batch_size):
                batch = keywords[i:i + batch_size]
                batch_updates = []
                
                for brief_keyword, keyword_text in batch:
                    try:
                        # Count occurrences in competitor content using pre-compiled pattern
                        pattern = regex_patterns[keyword_text]
                        values = []
                        for competitor in competitors:
                            count = len(pattern.findall(competitor.markdown_content)) if competitor.markdown_content else 0
                            values.append(count)
                        
                        # Count occurrences in tracked page content
                        domestic_count = len(pattern.findall(tracked_snapshot.markdown_content)) if tracked_snapshot.markdown_content else 0
                        
                        # Add to batch updates
                        batch_updates.append({
                            "brief_keyword_id": brief_keyword.id,
                            "competitor_usage": {
                                "competitor_usage": values,
                                "domestic_usage": domestic_count
                            }
                        })
                        
                        processed_keywords += 1
                        if processed_keywords % 10 == 0:  # Log progress every 10 keywords
                            logger.info(f"Processed {processed_keywords}/{total_keywords} keywords")
                            
                    except Exception as e:
                        logger.error(f"Error processing keyword {keyword_text}: {str(e)}")
                        # Continue with next keyword instead of failing entire batch
                        continue
                
                # Step 4: Apply batch updates with a new transaction
                try:
                    async with session.begin():
                        for update in batch_updates:
                            brief_keyword = await session.get(BriefKeyword, update["brief_keyword_id"])
                            if brief_keyword:
                                brief_keyword.competitor_usage = update["competitor_usage"]
                    updates.extend(batch_updates)
                except SQLAlchemyError as e:
                    logger.error(f"Database error processing batch: {str(e)}")
                    # Retry logic for database errors
                    retry_count = 0
                    max_retries = 3
                    while retry_count < max_retries:
                        try:
                            await asyncio.sleep(1 * (retry_count + 1))  # Exponential backoff
                            async with session.begin():
                                for update in batch_updates:
                                    brief_keyword = await session.get(BriefKeyword, update["brief_keyword_id"])
                                    if brief_keyword:
                                        brief_keyword.competitor_usage = update["competitor_usage"]
                            updates.extend(batch_updates)
                            break
                        except SQLAlchemyError as retry_e:
                            retry_count += 1
                            if retry_count == max_retries:
                                logger.error(f"Failed to process batch after {max_retries} retries: {str(retry_e)}")
                                # Continue with next batch instead of failing entire process
                                break
                            logger.warning(f"Retry {retry_count} for batch processing: {str(retry_e)}")
            
            # Step 5: Update brief metadata with completion status
            try:
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if brief:
                        brief.brief_metadata = {
                            **(brief.brief_metadata or {}),
                            "competitor_usage_completed_at": datetime.now(UTC).isoformat(),
                            "competitor_usage_status": "completed",
                            "competitor_usage_stats": {
                                "total_keywords": total_keywords,
                                "processed_keywords": processed_keywords,
                                "successful_updates": len(updates)
                            }
                        }
            except SQLAlchemyError as e:
                logger.error(f"Error updating brief metadata: {str(e)}")
                # Don't raise here as the main task was completed
            
            logger.info(f"Completed processing {processed_keywords}/{total_keywords} keywords with {len(updates)} successful updates")
            return "✅ Successfully calculated competitor usage and gap"
            
    except Exception as e:
        logger.exception(f"Error calculating competitor usage and gap for brief {brief_id}: {e}")
        # Determine if we should retry based on the error type
        if isinstance(e, (SQLAlchemyError, ConnectionError)) or "deadlock" in str(e).lower():
            raise Retry(defer=RETRY_DELAY)
        raise

async def get_related_keywords_semrush(ctx: Worker, brief_id: int):
    """Get related keywords from Semrush with circuit breaker and optimized DB access."""
    logger.info(f"Getting semrush related keywords for brief {brief_id}")
    
    # Get Redis client from worker context
    redis = ctx['redis']
    # Create a dedicated task key for this operation
    semrush_task_key = f"task:brief_{brief_id}:semrush_keywords"
    
    try:
        # Delete any existing key to avoid type conflicts
        if await redis.exists(semrush_task_key):
            key_type = await redis.type(semrush_task_key)
            if key_type.decode('utf-8') != 'hash':
                logger.warning(f"Existing semrush task key has wrong type: {key_type}, recreating")
                await redis.delete(semrush_task_key)
        
        # Initialize the task in Redis
        await redis.hmset(semrush_task_key, {
            "name": "semrush_keywords",
            "brief_id": str(brief_id),
            "status": "running",
            "progress": "10",
            "start_time": str(datetime.now(UTC).timestamp())
        })
        await redis.expire(semrush_task_key, 3600)  # 1 hour TTL
        
        # Define a dedicated progress update function
        async def update_semrush_progress(progress_value):
            """Update progress for Semrush task with error handling."""
            try:
                # Verify key is the right type before updating
                key_type = await redis.type(semrush_task_key)
                if key_type.decode('utf-8') != 'hash':
                    logger.warning(f"Semrush task key has wrong type: {key_type}, recreating")
                    await redis.delete(semrush_task_key)
                    await redis.hmset(semrush_task_key, {
                        "name": "semrush_keywords",
                        "brief_id": str(brief_id),
                        "status": "running",
                        "progress": str(progress_value)
                    })
                else:
                    await redis.hset(semrush_task_key, "progress", str(progress_value))
            except Exception as e:
                logger.error(f"Error updating Semrush progress: {str(e)}")
        
        # Step 1: Get brief with minimal transaction
        async with get_db_session() as session:
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief {brief_id} not found")
                
                # Update brief metadata to indicate processing started
                brief.brief_metadata = {
                    **(brief.brief_metadata or {}),
                    "semrush_keywords_started_at": datetime.now(UTC).isoformat(),
                    "semrush_keywords_status": "processing"
                }
        
        await update_semrush_progress(20)
        
        # Step 2: Initialize services without holding transaction
        semrush_service = ctx.get('semrush_service')
        if not semrush_service:
            # Create circuit breaker if not in context
            if 'semrush_circuit' not in ctx:
                ctx['semrush_circuit'] = CircuitBreaker(
                    name="semrush-api",
                    failure_threshold=5,
                    recovery_timeout=30,
                    timeout=HTTP_TIMEOUT
                )
                logger.info("Created new circuit breaker for Semrush service")
            
            # Create service with circuit breaker
            semrush_service = SemrushService(worker_ctx=ctx)
            ctx['semrush_service'] = semrush_service
            logger.info("Created new Semrush service instance with circuit breaker")
        
        await update_semrush_progress(30)
        
        # Step 3: Make API call with circuit breaker protection
        request = SemrushKeywordRequest(
            keyword=brief.focus_keyword,
            database=brief.country.value.lower(),
            keyword_count=settings.SEMRUSH_RELATED_KEYWORD_COUNT
        )
        
        logger.info(f"Requesting Semrush keywords for brief {brief_id} with query: {brief.focus_keyword}")
        related_keywords = await semrush_service.get_related_keywords(request)
        
        if related_keywords.error:
            logger.error(f"Error getting semrush related keywords: {related_keywords.error}")
            await redis.hset(semrush_task_key, "status", "error")
            await redis.hset(semrush_task_key, "error", str(related_keywords.error))
            raise Exception(f"Semrush API error: {related_keywords.error}")
        
        await update_semrush_progress(50)
        
        # Step 4: Filter and process keywords
        filtered_keywords = []
        for kw in related_keywords.data:
            if not any(brand.lower() in kw["keyword"].lower() for brand in settings.BRAND_NAMES):
                filtered_keywords.append(kw)
        
        logger.info(f"Found {len(filtered_keywords)} non-branded keywords")
        await update_semrush_progress(60)
        
        # Step 5: Process keywords in batches
        batch_size = 50
        total_keywords = len(filtered_keywords)
        processed_count = 0
        successful_count = 0
        error_count = 0
        
        for i in range(0, total_keywords, batch_size):
            batch = filtered_keywords[i:i + batch_size]
            retry_count = 0
            max_retries = 3
            
            # Update progress proportionally based on batch progress
            progress_value = 60 + int((i / total_keywords) * 30)
            await update_semrush_progress(min(progress_value, 89))
            
            while retry_count <= max_retries:
                try:
                    async with get_db_session() as session:
                        async with session.begin():
                            # Process batch
                            for keyword_data in batch:
                                keyword_text = keyword_data["keyword"].lower().strip()
                                
                                # Check if keyword exists - FIXED: Use keyword_text instead of text
                                stmt = select(Keyword).where(Keyword.keyword_text == keyword_text)
                                result = await session.execute(stmt)
                                keyword = result.scalar_one_or_none()
                                
                                if not keyword:
                                    # Create new keyword
                                    keyword = Keyword(
                                        keyword_text=keyword_text,
                                        language=brief.language.value.lower(),
                                        volume=keyword_data.get("volume", 0),
                                        kd=keyword_data.get("kd", 0),
                                        created_at=datetime.now(UTC),
                                        updated_at=datetime.now(UTC)
                                    )
                                    session.add(keyword)
                                    await session.flush()  # Get ID without committing
                                
                                # Create brief keyword association
                                brief_keyword = BriefKeyword(
                                    brief_id=brief_id,
                                    keyword_id=keyword.id,
                                    source="semrush",  # This is now a valid field after our model update
                                    is_primary=False,
                                    suggested=False,
                                    created_at=datetime.now(UTC),
                                    updated_at=datetime.now(UTC)
                                )
                                session.add(brief_keyword)
                            
                            successful_count += len(batch)
                            break  # Exit retry loop on success
                            
                except Exception as e:
                    retry_count += 1
                    error_count += len(batch)
                    logger.error(f"Error processing keyword batch: {str(e)}, retry {retry_count}/{max_retries}")
                    if retry_count > max_retries:
                        logger.error(f"Max retries reached, skipping batch")
                        break
                    await asyncio.sleep(1)  # Small delay before retry
            
            processed_count += len(batch)
            if i + batch_size < total_keywords:
                await asyncio.sleep(0.5)
        
        # Mark as completed with 100% progress
        await update_semrush_progress(100)
        await redis.hset(semrush_task_key, "status", "completed")
        await redis.hset(semrush_task_key, "end_time", str(datetime.now(UTC).timestamp()))
        
        # Step 6: Update brief metadata with completion status
        try:
            async with get_db_session() as session:
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if brief:
                        brief.brief_metadata = {
                            **(brief.brief_metadata or {}),
                            "semrush_keywords_completed_at": datetime.now(UTC).isoformat(),
                            "semrush_keywords_status": "completed",
                            "semrush_keywords_stats": {
                                "total_processed": processed_count,
                                "successful": successful_count,
                                "errors": error_count
                            }
                        }
        except SQLAlchemyError as e:
            logger.error(f"Error updating brief metadata: {str(e)}")
            # Don't raise here as the main task was completed
        
        logger.info(f"Completed processing {successful_count}/{total_keywords} keywords for brief {brief_id}")
        return f"✅ Successfully processed {successful_count} Semrush keywords for brief {brief_id}"
        
    except Exception as e:
        error_msg = f"Error processing Semrush keywords for brief {brief_id}: {str(e)}"
        logger.error(error_msg)
        
        # Update Redis task status to error
        try:
            await redis.hset(semrush_task_key, "status", "error")
            await redis.hset(semrush_task_key, "error", str(e))
        except Exception as redis_error:
            logger.error(f"Failed to update Redis task status: {str(redis_error)}")
        
        # Update brief metadata with error status
        try:
            async with get_db_session() as session:
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if brief:
                        brief.brief_metadata = {
                            **(brief.brief_metadata or {}),
                            "semrush_keywords_completed_at": datetime.now(UTC).isoformat(),
                            "semrush_keywords_status": "error",
                            "semrush_keywords_error": str(e)
                        }
        except Exception as metadata_error:
            logger.error(f"Failed to update brief metadata with error: {str(metadata_error)}")
        
        # Determine if we should retry based on the error type
        error_str = str(e).lower()
        if isinstance(e, SQLAlchemyError) or "deadlock" in error_str:
            raise Retry(defer=RETRY_DELAY)
        if "timeout" in error_str or "rate limit" in error_str:
            raise Retry(defer=RETRY_DELAY * 2)  # Longer delay for timeouts
        raise

async def get_google_autocomplete_suggestions(ctx: Worker, brief_id: int):
    # Original get_google_autocomplete_suggestions from keyword_extraction.py (Line 212)
    logger.info(f"Getting autocomplete suggestions for: {brief_id}")
    try:
        async with get_db_session() as session:
            brief = await session.get(Brief, brief_id)
            if not brief:
                raise ValueError(f"Brief with id {brief_id} not found")
            service = ctx.get('serp_service')
            if not service:
                raise ValueError("SERP service not configured")
            # async with session.begin():
            request = SerpApiKeywordRequest(
                query=brief.focus_keyword,
                gl=brief.country.value,
                hl=brief.language.value,
                google_domain="google.com",
            )
            response = await service.get_autocomplete_suggestions(request)
            if response.error:
                logger.error(f"Error getting autocomplete suggestions: {response.error}")
                raise Exception(f"SERP API error: {response.error}")

            keyword_ids = []
            for keyword_data in response.keywords:
                keyword_text = keyword_data.strip().lower()

                try:
                    stmt = (
                        pg_insert(Keyword)
                        .values(
                            keyword_text=keyword_text,
                            language=brief.language.value.lower(),
                            volume=None,
                            kd=None,
                            score=None,
                            competitor_usage=None,
                            created_at=datetime.now(UTC),
                            updated_at=datetime.now(UTC)
                        )
                        .on_conflict_do_nothing(
                            constraint='uq_keyword_text_language'
                        )
                        .returning(Keyword.id)
                    )
                    result = await session.execute(stmt)
                    keyword_id = result.scalar_one_or_none()
                    # If keyword_id is None, it means the keyword already exists, so get its ID
                    if keyword_id is None:
                        stmt = select(Keyword.id).where(Keyword.keyword_text == keyword_text)
                        result = await session.execute(stmt)
                        keyword_id = result.scalar_one()
                    logger.debug(f"Created new keyword: {keyword_text}")
                except Exception as e:
                    logger.error(f"Error creating keyword {keyword_text}: {e}")
                    raise
                
                stmt = (
                    pg_insert(BriefKeyword)
                    .values(
                        brief_id=brief_id,
                        keyword_id=keyword_id,
                        created_at=datetime.now(UTC),
                        updated_at=datetime.now(UTC)
                    )
                    .on_conflict_do_nothing(
                        constraint='uq_brief_keyword'
                    )
                )
                await session.execute(stmt)
                logger.debug(f"Created new brief-keyword link for: {keyword_text}")
                keyword_ids.append(keyword_id)

            await session.commit()
            logger.info(f"Successfully fetched {len(keyword_ids)} keywords google autocomplete for brief {brief_id}")
            return keyword_ids
    except Exception as e:
        logger.error(f"Error getting autocomplete suggestions: {str(e)}")
        raise

async def generate_keywords_from_seed(ctx: Worker, brief_id: int, seed_keyword_id: int):
    # Original generate_keywords_from_seed from keyword_extraction.py (Line 298)

    logger.info(f"Generating keywords from seed: {seed_keyword_id}")
    try:
        async with get_db_session() as session:
            brief = await session.get(Brief, brief_id)
            if not brief:
                raise ValueError(f"Brief not found: {brief_id}")
            language = brief.language.value.lower()
            seed_keyword = await session.get(Keyword, seed_keyword_id)
            if not seed_keyword:
                raise ValueError(f"Seed keyword not found: {seed_keyword_id}")
            result = await session.execute(
                select(BriefKeyword.intent)
                .where(
                    BriefKeyword.brief_id == brief_id,
                    BriefKeyword.is_primary.is_(True)
                )
            )
            intent = result.scalar_one_or_none()
            if not intent:
                intent = "1"
                logger.warning("Intent not found for focus keyword")
            service = ctx.get('ai_service')
            if not service:
                raise ValueError("AI service not configured")

            response = await service.generate_keywords_from_seed(KeywordGenerationRequest(
                seed_keyword=seed_keyword.keyword_text,
                language=language,
                keyword_intent=intent
            ))
            if response.error:
                logger.error(f"Error generating keywords from seed: {response.error}")
                raise Retry(defer=RETRY_DELAY)
            for keyword_data in response.keywords:
                keyword_text = keyword_data["keyword"].strip().lower()
                stmt = (
                    pg_insert(Keyword)
                    .values(
                        keyword_text=keyword_text,
                        language=brief.language.value.lower(),
                        volume=None,
                        kd=None,
                        score=None,
                        competitor_usage=None,
                        created_at=datetime.now(UTC),
                        updated_at=datetime.now(UTC)
                    )
                    .on_conflict_do_nothing(
                        constraint='uq_keyword_text_language'
                    )
                    .returning(Keyword.id)
                )
                result = await session.execute(stmt)
                keyword_id = result.scalar_one_or_none()
                # If keyword_id is None, it means the keyword already exists, so get its ID
                if keyword_id is None:
                    stmt = select(Keyword.id).where(Keyword.keyword_text == keyword_text)
                    result = await session.execute(stmt)
                    keyword_id = result.scalar_one()
                if not keyword_id:
                    logger.warning(f"Failed to create keyword: {keyword_text}")
                    continue
                logger.debug(f"Created new keyword: {keyword_text}")
                stmt = (
                    pg_insert(BriefKeyword)
                    .values(
                        brief_id=brief_id,
                        keyword_id=keyword_id,
                        created_at=datetime.now(UTC),
                        updated_at=datetime.now(UTC)
                    )
                    .on_conflict_do_nothing(
                        constraint='uq_brief_keyword'
                    )
                )
                await session.execute(stmt)
                logger.debug(f"Created new brief-keyword link for: {keyword_text}")
            return f"Successfully generated {len(response.keywords)} keywords from seed: {seed_keyword_id}"
    except Exception as e:
        logger.error(f"Error generating keywords from seed: {str(e)}")
        raise

async def get_keyword_intents(ctx: Worker, brief_id: int, keyword_ids: list[int] = None):
    # Original get_keyword_intents from keyword_extraction.py (Line 1029)
    if not keyword_ids:
        logger.info(f"No keywords given for intention extraction, skipping")
        return f"Skipped intention extraction for brief {brief_id}"
    logger.debug(f"Getting keyword intents for brief {brief_id} and {len(keyword_ids)} keywords")
    try:
        async with get_db_session() as session:
            # get brief
            stmt = select(Brief).where(Brief.id == brief_id)
            result = await session.execute(stmt)
            brief = result.scalar_one_or_none()
            if not brief:
                raise ValueError(f"Brief {brief_id} not found")
            language = brief.language.value
            # get keywords from db
            stmt = select(Keyword).filter(Keyword.id.in_(keyword_ids))
            result = await session.execute(stmt)
            keywords = result.scalars().all()
            if not keywords:
                logger.info(f"No keywords found for brief {brief_id} and keywords {keyword_ids}")
                raise ValueError(f"No keywords found for brief {brief_id} and keywords {keyword_ids}")

            request = KeywordIntentRequest(
                keywords=[keyword.keyword_text for keyword in keywords],
                language=language
            )
            ai_service = ctx.get('ai_service')
            if not ai_service:
                raise ValueError("AI service not configured")
            response = await ai_service.get_keyword_intents(request)
            if not response:
                logger.info(f"No keyword intent found for brief {brief_id} and keywords {keyword_ids}")
                raise ValueError(f"No keyword intent found for brief {brief_id} and keywords {keyword_ids}")
            if response.error:
                logger.error(f"Error getting keyword intent for brief {brief_id}: {response.error}")
                raise Exception(f"AI API error: {response.error}")
            # store keyword data in db
            for keyword_id, intents in zip(keyword_ids, response.intents):
                stmt = (
                    select(BriefKeyword)
                    .where(
                        BriefKeyword.brief_id == brief_id,
                        BriefKeyword.keyword_id == keyword_id,
                    )
                )
                result = await session.execute(stmt)
                db_keyword = result.scalar_one_or_none()
                if not db_keyword:
                    raise ValueError(f"Keyword {keyword_id} not found")
                db_keyword.intent = intents
            await session.commit()
            logger.info(f"Stored keyword intents for brief {brief_id}")
            return f"Stored keyword intents for brief {brief_id}"
    except SQLAlchemyError as e:
        logger.error(f"Error getting keyword intents for brief {brief_id}: {str(e)}")
        raise
    except Exception as e:
        logger.error(f"Error getting keyword intents for brief {brief_id}: {str(e)}")
        raise

async def get_keyword_embeddings(ctx: Worker, brief_id: int, keyword_ids: list[int] = None):
    # Original get_keyword_embeddings from keyword_extraction.py (Line 962)

    logger.info(f"Getting keyword embeddings for brief {brief_id} and keywords {keyword_ids}")
    try:
        async with get_db_session() as session:
            # get brief
            stmt = select(Brief).where(Brief.id == brief_id)
            result = await session.execute(stmt)
            brief = result.scalar_one_or_none()
            if not brief:
                raise ValueError(f"Brief {brief_id} not found")
            focus_keyword = brief.focus_keyword
            # get keywords from db
            stmt = select(Keyword).filter(Keyword.id.in_(keyword_ids))
            result = await session.execute(stmt)
            keywords = result.scalars().all()
            if not keywords:
                logger.info(f"No keywords found for brief {brief_id} and keywords {keyword_ids}")
                raise ValueError(f"No keywords found for brief {brief_id} and keywords {keyword_ids}")

            request = KeywordEmbeddingRequest(
                keywords=[keyword.keyword_text for keyword in keywords],
                focus_keyword=focus_keyword
            )
            ai_service = ctx.get('ai_service')
            if not ai_service:
                raise ValueError("AI service not configured")
            response = await ai_service.get_keyword_embeddings(request)
            if not response:
                logger.info(f"No keyword data found for brief {brief_id} and keywords {keyword_ids}")
                raise ValueError(f"No keyword data found for brief {brief_id} and keywords {keyword_ids}")
            if response.error:
                logger.error(f"Error getting keyword data for brief {brief_id}: {response.error}")
                raise Exception(f"AI API error: {response.error}")
            # store keyword data in db
            for keyword_id, similarity_score in zip(keyword_ids, response.similarity_scores):
                stmt = (
                    select(BriefKeyword)
                    .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                    .where(
                        BriefKeyword.brief_id == brief_id,
                        Keyword.id == keyword_id,
                    )
                )
                result = await session.execute(stmt)
                db_keyword = result.scalar_one_or_none()
                if not db_keyword:
                    raise ValueError(f"Keyword {keyword_id} not found")
                db_keyword.cosine_similarity = similarity_score
            await session.commit()
            logger.info(f"Stored keyword data for brief {brief_id}")
            return f"Stored keyword data for brief {brief_id}"
    except SQLAlchemyError as e:
        logger.error(f"Error getting keyword data for brief {brief_id}: {str(e)}")
        raise
    except Exception as e:
        logger.error(f"Error getting keyword data for brief {brief_id}: {str(e)}")
        raise

async def score_keywords(ctx: Worker, brief_id: int):
    # Original score_keywords from keyword_extraction.py (Line 1097)

    logger.info(f"Scoring keywords for brief {brief_id}")
    try:
        async with get_db_session() as session:
            # get brief
            stmt = select(Brief).where(Brief.id == brief_id)
            result = await session.execute(stmt)
            brief = result.scalar_one_or_none()
            if not brief:
                raise ValueError(f"Brief {brief_id} not found")
            stmt = select(BriefKeyword).where(BriefKeyword.brief_id == brief_id, BriefKeyword.is_primary.is_(True))
            result = await session.execute(stmt)
            primary_keyword = result.scalar_one_or_none()
            if not primary_keyword:
                raise ValueError(f"No primary keyword found for brief {brief_id}")
                primary_intent = None
            else:
                primary_intent = primary_keyword.intent

            # get keywords
            stmt = select(BriefKeyword).where(BriefKeyword.brief_id == brief_id)
            result = await session.execute(stmt)
            keywords = result.scalars().all()
            if not keywords:
                logger.info(f"No keywords found for brief {brief_id}")
                raise ValueError(f"No keywords found for brief {brief_id}")
            for keyword in keywords:
                if primary_intent and keyword.intent:
                    intent_score = 1 if any(intent in keyword.intent for intent in primary_intent) else 0
                else:
                    intent_score = 0
                volume_score = keyword.volume if keyword.volume else 0
                volume_score = np.log10(volume_score + 1)/6
                # cosine_similarity_score = max(keyword.cosine_similarity - 0.4, 0)/0.6
                if keyword.competitor_usage and "competitor_usage" in keyword.competitor_usage and "domestic_usage" in keyword.competitor_usage:
                    gap = any(keyword.competitor_usage["competitor_usage"]) and keyword.competitor_usage["domestic_usage"] == 0
                else:
                    gap = 0
                score = np.dot([intent_score, volume_score, gap],
                                settings.KEYWORD_SCORING_WEIGHTS)
                keyword.score = score
            await session.commit()

            # mark top 100 keywords as suggested
            stmt = select(BriefKeyword).where(BriefKeyword.brief_id == brief_id).order_by(BriefKeyword.score.desc()).limit(100)
            result = await session.execute(stmt)
            keywords = result.scalars().all()
            if not keywords:
                logger.error(f"No keywords found for brief {brief_id}")
                raise ValueError(f"No keywords found for brief {brief_id}")
            for keyword in keywords:
                keyword.suggested = True
                keyword.ai_suggested = True
                session.add(keyword)
            await session.commit()
            logger.info(f"Scored keywords for brief {brief_id}")
            return f"Scored keywords for brief {brief_id}"
    except SQLAlchemyError as e:
        logger.error(f"Error scoring keywords for brief {brief_id}: {str(e)}")
        raise
    except Exception as e:
        logger.error(f"Error scoring keywords for brief {brief_id}: {str(e)}")
        raise

async def get_keyword_data_from_semrush(ctx: Worker, brief_id: int, keyword_ids: list[int] = None):
    # Original get_keyword_data_from_semrush from keyword_extraction.py (Line 879)

    logger.debug(f"Getting keyword data for brief {brief_id} and {len(keyword_ids)} keywords")
    try:
        async with get_db_session() as session:
            brief = await session.get(Brief, brief_id)
            if not brief:
                logger.info(f"No brief found for ID {brief_id}")
                raise ValueError(f"No brief found for ID {brief_id}")

            # get keywords from db
            stmt = select(Keyword).filter(Keyword.id.in_(keyword_ids))
            result = await session.execute(stmt)
            keywords = result.scalars().all()
            if not keywords:
                logger.info(f"No keywords found for brief {brief_id} and keywords {keyword_ids}")
                raise ValueError(f"No keywords found for brief {brief_id} and keywords {keyword_ids}")
            request = SemrushKeywordDataRequest(
                keywords=[keyword.keyword_text for keyword in keywords],
                database=brief.country.value.lower()
            )
            semrush_service = ctx.get('semrush_service')
            if not semrush_service:
                raise ValueError("Semrush service not configured")
            
            try:
                # Try to get real data from Semrush API
                response = await semrush_service.get_keyword_data(request)
            except Exception as api_error:
                logger.error(f"Error from Semrush API: {str(api_error)}")
                raise ValueError(f"Failed to get keyword data from Semrush API: {str(api_error)}")
            
            if not response:
                logger.info(f"No keyword data found for brief {brief_id} and keywords {keyword_ids}")
                raise ValueError(f"No keyword data found for brief {brief_id} and keywords {keyword_ids}")
            if response.error:
                logger.error(f"Error getting keyword data for brief {brief_id}: {response.error}")
                raise ValueError(f"Error getting keyword data from Semrush API: {response.error}")
            
            # store keyword data in db
            for keyword in response.data:
                keyword_text = keyword["keyword"]
                stmt = (
                    select(Keyword)
                    .join(BriefKeyword, Keyword.id == BriefKeyword.keyword_id)
                    .where(
                        BriefKeyword.brief_id == brief_id,
                        Keyword.keyword_text == keyword_text,
                    )
                )
                result = await session.execute(stmt)
                db_keyword = result.scalar_one_or_none()
                if not db_keyword:
                    raise ValueError(f"Keyword {keyword_text} not found")
                db_keyword.volume = keyword["volume"]
                db_keyword.kd = keyword["kd"]

                stmt = (
                    select(BriefKeyword)
                    .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                    .where(
                        BriefKeyword.brief_id == brief_id,
                        Keyword.keyword_text == keyword_text,
                    )
                )
                result = await session.execute(stmt)
                db_brief_keyword = result.scalar_one_or_none()
                if not db_brief_keyword:
                    raise ValueError(f"Keyword {keyword_text} not found")
                db_brief_keyword.volume = keyword["volume"]
                db_brief_keyword.kd = keyword["kd"]
                db_brief_keyword.intent = keyword["intents"]
            await session.commit()
            logger.info(f"Stored keyword data for brief {brief_id}")
            return f"Stored keyword data for brief {brief_id}"
    except SQLAlchemyError as e:
        logger.error(f"Error getting keyword data for brief {brief_id}: {str(e)}")
        raise
    except Exception as e:
        logger.error(f"Error getting keyword data for brief {brief_id}: {str(e)}")
        raise
    return "ok"

async def process_keyword_extraction_for_graph(redis: Redis, brief_id: int) -> Dict[str, Any]:
    """
    Process keyword extraction for a brief using graph-based approach with progress tracking.
    """
    logger.info(f"Processing keyword extraction for brief {brief_id}")
    
    # Initialize progress tracking for the task
    graph_key = f"task_graph:brief_{brief_id}"
    task_key = f"task:brief_{brief_id}:keyword_extraction"
    
    # Clear any existing keys to prevent type conflicts
    try:
        # Check if key exists before deleting
        exists = await redis.exists(task_key)
        if exists:
            logger.info(f"Deleting existing task key: {task_key}")
            await redis.delete(task_key)
            # Small delay to ensure deletion propagates in Redis
            await asyncio.sleep(0.1)
    except Exception as e:
        logger.error(f"Error clearing task key: {str(e)}")
    
    # Set initial status in Redis
    try:
        initial_status = {
            "name": "keyword_extraction",
            "status": "running",
            "start_time": str(datetime.now(UTC).timestamp()),
            "progress": "0"  # Store as string to avoid type conflicts
        }
        
        # Use hmset for better compatibility
        await redis.hmset(task_key, initial_status)
        await redis.expire(task_key, 86400)  # 24 hours TTL
        
        # Verify key was created correctly
        key_type = await redis.type(task_key)
        if key_type.decode('utf-8') != 'hash':
            logger.error(f"Failed to create task key as hash, got: {key_type}. Trying alternate method.")
            # Try alternate method: delete and create with hset
            await redis.delete(task_key)
            await asyncio.sleep(0.1)  # Small delay
            for k, v in initial_status.items():
                await redis.hset(task_key, k, v)
            await redis.expire(task_key, 86400)
    except Exception as e:
        logger.error(f"Error updating task status in Redis: {str(e)}")
    
    try:
        # Generate a deterministic job ID
        job_id = get_deterministic_job_id("full_keyword_extraction", brief_id)
        
        # Update progress to 10% with proper error handling
        try:
            # Check if key exists and has the right type
            key_type = await redis.type(task_key)
            if key_type.decode('utf-8') != 'hash':
                logger.warning(f"Task key {task_key} has wrong type: {key_type}, recreating")
                await redis.delete(task_key)
                await asyncio.sleep(0.1)  # Small delay
                await redis.hmset(task_key, {
                    "name": "keyword_extraction",
                    "status": "running",
                    "start_time": str(datetime.now(UTC).timestamp()),
                    "progress": "10"
                })
            else:
                await redis.hset(task_key, "progress", "10")
        except Exception as e:
            logger.error(f"Error updating progress: {str(e)}")
        
        # Enqueue job with proper error handling
        job = await redis.enqueue_job(
            "extract_keywords",
            brief_id,
            _queue_name=queue_name,
            _job_id=job_id
        )
        
        if job is None:
            logger.info(f"Keyword extraction job for brief {brief_id} already in queue or running")
            # Check key type before update
            key_type = await redis.type(task_key)
            if key_type.decode('utf-8') != 'hash':
                logger.warning(f"Task key {task_key} has wrong type: {key_type}, recreating for status update")
                await redis.delete(task_key)
                await asyncio.sleep(0.1)  # Small delay
                await redis.hmset(task_key, {
                    "name": "keyword_extraction",
                    "status": "job_already_in_queue",
                    "start_time": str(datetime.now(UTC).timestamp())
                })
            else:
                await redis.hset(task_key, "status", "job_already_in_queue")
            return {"status": "job_already_in_queue", "brief_id": brief_id}
        
        # Update progress to 20%
        # Verify key still has the right type
        key_type = await redis.type(task_key)
        if key_type.decode('utf-8') != 'hash':
            logger.warning(f"Task key {task_key} has wrong type: {key_type}, recreating for progress update")
            await redis.delete(task_key)
            await asyncio.sleep(0.1)  # Small delay
            await redis.hmset(task_key, {
                "name": "keyword_extraction",
                "status": "running",
                "start_time": str(datetime.now(UTC).timestamp()),
                "progress": "20"
            })
        else:
            await redis.hset(task_key, "progress", "20")
        
        # Wait for job with timeout and progress updates
        try:
            # Set up periodic progress updates with better error handling
            async def update_progress():
                """Update progress in Redis with proper type handling."""
                progress = 20
                while progress < 90:
                    await asyncio.sleep(5)  # Check every 5 seconds
                    try:
                        # First check if key exists
                        exists = await redis.exists(task_key)
                        if not exists:
                            logger.info(f"Task key {task_key} doesn't exist, creating")
                            await redis.hmset(task_key, {
                                "name": "keyword_extraction",
                                "status": "running",
                                "start_time": str(datetime.now(UTC).timestamp()),
                                "progress": str(progress)
                            })
                            await redis.expire(task_key, 3600)  # Set 1 hour expiry
                            continue
                            
                        # Check key type
                        key_type = await redis.type(task_key)
                        if key_type.decode('utf-8') != 'hash':
                            logger.warning(f"Task key {task_key} has wrong type: {key_type}, recreating")
                            # Delete the key first to avoid type conflicts
                            await redis.delete(task_key)
                            # Wait a moment to ensure deletion propagates
                            await asyncio.sleep(0.5)
                            # Create a new hash
                            await redis.hmset(task_key, {
                                "name": "keyword_extraction",
                                "status": "running",
                                "start_time": str(datetime.now(UTC).timestamp()),
                                "progress": str(progress)
                            })
                            await redis.expire(task_key, 3600)  # Set 1 hour expiry
                            continue
                            
                        # Get job status from ARQ
                        job_key = f"arq:job:{job_id}"
                        job_exists = await redis.exists(job_key)
                        if job_exists:
                            job_info = await redis.hgetall(job_key)
                            if job_info:
                                status = job_info.get(b'status', b'').decode('utf-8')
                                if status == 'complete':
                                    # Safely update progress to 90%
                                    key_type = await redis.type(task_key)
                                    if key_type.decode('utf-8') == 'hash':
                                        await redis.hset(task_key, "progress", "90")
                                    return
                                elif status == 'failed':
                                    # Safely update status to failed
                                    key_type = await redis.type(task_key)
                                    if key_type.decode('utf-8') == 'hash':
                                        await redis.hset(task_key, "status", "failed")
                                    return
                        
                        # Only increment progress if key is still valid
                        try:
                            exists = await redis.exists(task_key)
                            if not exists:
                                logger.warning(f"Task key {task_key} no longer exists, skipping progress update")
                                continue
                                
                            key_type = await redis.type(task_key)
                            key_type_str = key_type.decode('utf-8') if isinstance(key_type, bytes) else str(key_type)
                            
                            if key_type_str != 'hash':
                                logger.warning(f"Task key {task_key} has wrong type: {key_type_str}, deleting and recreating")
                                await redis.delete(task_key)
                                await asyncio.sleep(0.5)
                                await redis.hmset(task_key, {
                                    "name": "keyword_extraction",
                                    "status": "running",
                                    "start_time": str(datetime.now(UTC).timestamp()),
                                    "progress": str(progress)
                                })
                                await redis.expire(task_key, 3600)
                                continue
                                
                            # Increment progress only if key is hash type
                            progress += 2
                            progress = min(progress, 89)  # Cap at 89% until complete
                            await redis.hset(task_key, "progress", str(progress))
                        except Exception as type_check_err:
                            logger.error(f"Error checking key type or updating progress: {str(type_check_err)}")
                            await asyncio.sleep(5)  # Wait before retrying
                    except Exception as e:
                        logger.error(f"Error updating progress: {str(e)}")
                        # Try to clean up on error
                        try:
                            exists = await redis.exists(task_key)
                            if exists:
                                key_type = await redis.type(task_key)
                                if key_type.decode('utf-8') != 'hash':
                                    await redis.delete(task_key)
                                    logger.info(f"Deleted problematic key {task_key} after error")
                        except Exception as cleanup_err:
                            logger.error(f"Error during cleanup: {str(cleanup_err)}")
                        # Don't try to recover immediately to avoid spamming logs
                        await asyncio.sleep(10)
            
            # Start progress updater in background
            progress_task = asyncio.create_task(update_progress())
            
            # Wait for job with timeout
            result = await wait_for_job_with_timeout(job, WAIT_TIMEOUT, 
                                                  {"status": "timeout", "brief_id": brief_id})
            
            # Cancel progress task
            progress_task.cancel()
            try:
                await progress_task
            except asyncio.CancelledError:
                pass
            
            # Update progress to 100% for completed job with robust error handling
            try:
                exists = await redis.exists(task_key)
                if not exists:
                    logger.warning(f"Task key {task_key} doesn't exist for final update, creating")
                    await redis.hmset(task_key, {
                        "name": "keyword_extraction",
                        "status": "completed",
                        "progress": "100",
                        "end_time": str(datetime.now(UTC).timestamp())
                    })
                else:
                    key_type = await redis.type(task_key)
                    if key_type.decode('utf-8') != 'hash':
                        logger.warning(f"Task key {task_key} has wrong type: {key_type}, recreating for final update")
                        await redis.delete(task_key)
                        await asyncio.sleep(0.2)  # Longer delay for final update
                        await redis.hmset(task_key, {
                            "name": "keyword_extraction",
                            "status": "completed",
                            "progress": "100",
                            "end_time": str(datetime.now(UTC).timestamp())
                        })
                    else:
                        # Key exists and is the right type
                        await redis.hset(task_key, "progress", "100")
                        await redis.hset(task_key, "status", "completed")
                        await redis.hset(task_key, "end_time", str(datetime.now(UTC).timestamp()))
            except Exception as e:
                logger.error(f"Error updating final progress: {str(e)}")
            
        except asyncio.TimeoutError:
            logger.warning(f"Timeout waiting for keyword extraction job {job_id}")
            # Handle the same key type checking for timeout status
            exists = await redis.exists(task_key)
            if exists:
                key_type = await redis.type(task_key)
                if key_type.decode('utf-8') == 'hash':
                    await redis.hset(task_key, "status", "timeout")
                else:
                    await redis.delete(task_key)
                    await redis.hmset(task_key, {
                        "name": "keyword_extraction",
                        "status": "timeout",
                        "end_time": str(datetime.now(UTC).timestamp())
                    })
            return {"status": "timeout", "brief_id": brief_id}
        
        # Process and store results using optimized DB pattern
        if result and isinstance(result, dict) and "status" not in result:
            try:
                # Update brief metadata to indicate keyword extraction is complete
                async with optimized_transaction_pattern() as session:
                    # Step 1: Query data with a short transaction
                    async with session.begin():
                        brief = await session.get(Brief, brief_id)
                        if not brief:
                            logger.error(f"Brief {brief_id} not found")
                            return {"status": "error", "message": f"Brief {brief_id} not found"}
                    
                    # Step 2: Prepare metadata - Safely handle brief.brief_metadata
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
                        "keyword_extraction_completed_at": datetime.now(UTC).isoformat(),
                        "keyword_extraction_results": result if isinstance(result, dict) else {"status": "completed", "message": str(result)}
                    }
                    
                    # Step 3: Update with a new transaction
                    async with session.begin():
                        # Refresh the brief in case it was modified
                        brief = await session.get(Brief, brief_id)
                        if brief:
                            brief.brief_metadata = metadata
            except Exception as e:
                logger.error(f"Error updating brief metadata for keyword extraction: {str(e)}")
        
        return result
        
    except Exception as e:
        logger.error(f"Error in keyword extraction for brief {brief_id}: {str(e)}")
        # Update failure status in Redis
        await redis.hset(
            task_key,
            mapping={
                "status": "failed",
                "error": str(e),
                "end_time": str(datetime.now(UTC).timestamp())
            }
        )
        return {"status": "error", "message": str(e), "brief_id": brief_id}

async def process_keyword_placement_for_graph(redis: Redis, brief_id: int) -> Dict[str, Any]:
    """
    Process keyword placement task with proper dependencies for the graph-based orchestrator.
    
    Args:
        redis: Redis client
        brief_id: ID of the brief to process
        
    Returns:
        Dict[str, Any]: Results of keyword placement processing
    """
    logger.info(f"Processing keyword placement for brief {brief_id}")
    
    # Clear any existing keys to prevent type conflicts
    task_key = f"task:brief_{brief_id}:keyword_placement"
    try:
        # Check if key exists before deleting to avoid creating a "none" type key
        exists = await redis.exists(task_key)
        if exists:
            logger.info(f"Deleting existing task key: {task_key}")
            await redis.delete(task_key)
            # Small delay to ensure deletion propagates in Redis
            await asyncio.sleep(0.1)
    except Exception as e:
        logger.error(f"Error clearing task key: {str(e)}")
    
    # Initialize task status in Redis with robust error handling
    try:
        initial_status = {
            "name": "keyword_placement",
            "status": "running",
            "start_time": str(datetime.now(UTC).timestamp()),
            "progress": "0"  # Use string for consistent type
        }
        
        # Use hmset for better compatibility
        await redis.hmset(task_key, initial_status)
        await redis.expire(task_key, 86400)  # 24 hours TTL
        
        # Verify key was created correctly
        key_type = await redis.type(task_key)
        if key_type.decode('utf-8') != 'hash':
            logger.error(f"Failed to create task key as hash, got: {key_type}. Trying alternate method.")
            # Try alternate method: delete and create with hset
            await redis.delete(task_key)
            await asyncio.sleep(0.1)  # Small delay
            for k, v in initial_status.items():
                await redis.hset(task_key, k, v)
            await redis.expire(task_key, 86400)
    except Exception as e:
        logger.error(f"Error initializing task status: {str(e)}")
    
    try:
        # 1. Check for prerequisite completion - keyword extraction
        # This is implicitly handled by the TaskGraph dependencies,
        # but we can add an explicit check here
        
        extraction_key = f"task:brief_{brief_id}:keyword_extraction"
        try:
            exists = await redis.exists(extraction_key)
            if exists:
                key_type = await redis.type(extraction_key)
                if key_type.decode('utf-8') == 'hash':
                    extraction_status = await redis.hget(extraction_key, "status")
                    
                    if not extraction_status or extraction_status.decode('utf-8') != "completed":
                        logger.warning(f"Keyword extraction not completed for brief {brief_id}")
                        # Safely update our task status
                        key_type = await redis.type(task_key)
                        if key_type.decode('utf-8') == 'hash':
                            await redis.hset(task_key, "status", "dependency_not_met")
                        else:
                            await redis.delete(task_key)
                            await redis.hmset(task_key, {
                                "name": "keyword_placement",
                                "status": "dependency_not_met",
                                "start_time": str(datetime.now(UTC).timestamp())
                            })
                        return {
                            "status": "dependency_not_met", 
                            "message": "Keyword extraction must be completed first",
                            "brief_id": brief_id
                        }
                else:
                    logger.warning(f"Keyword extraction task has wrong type: {key_type}")
            else:
                logger.warning("Keyword extraction task doesn't exist")
        except Exception as e:
            logger.error(f"Error checking dependency status: {str(e)}")
        
        # Update progress to 10% with proper error handling
        key_type = await redis.type(task_key)
        if key_type.decode('utf-8') != 'hash':
            logger.warning(f"Task key {task_key} has wrong type: {key_type}, recreating for progress update")
            await redis.delete(task_key)
            await asyncio.sleep(0.1)
            await redis.hmset(task_key, {
                "name": "keyword_placement",
                "status": "running",
                "start_time": str(datetime.now(UTC).timestamp()),
                "progress": "10"
            })
        else:
            await redis.hset(task_key, "progress", "10")
        
        # 2. Create a mock context with redis for the analyze_and_create_keyword_placements function
        from src.app.core.worker.tasks.insights_tasks import analyze_and_create_keyword_placements
        ctx = {"redis": redis}
        
        # Update progress to 20%
        key_type = await redis.type(task_key)
        if key_type.decode('utf-8') != 'hash':
            logger.warning(f"Task key {task_key} has wrong type: {key_type}, recreating for progress update")
            await redis.delete(task_key)
            await asyncio.sleep(0.1)
            await redis.hmset(task_key, {
                "name": "keyword_placement",
                "status": "running", 
                "start_time": str(datetime.now(UTC).timestamp()),
                "progress": "20"
            })
        else:
            await redis.hset(task_key, "progress", "20")
        
        # Generate a deterministic job ID for progress tracking
        job_id = get_deterministic_job_id("keyword_placement", brief_id)
        
        # 3. Force recalculation since this is part of the graph execution
        try:
            # Create progress tracking coroutine with proper error handling
            async def update_progress():
                """Update progress in Redis with proper type handling."""
                progress = 20
                while progress < 90:
                    await asyncio.sleep(5)  # Check every 5 seconds
                    try:
                        # Check if key exists
                        exists = await redis.exists(task_key)
                        if not exists:
                            logger.info(f"Task key {task_key} doesn't exist, creating")
                            await redis.hmset(task_key, {
                                "name": "keyword_placement",
                                "status": "running",
                                "start_time": str(datetime.now(UTC).timestamp()),
                                "progress": str(progress)
                            })
                            await redis.expire(task_key, 3600)  # Set 1 hour expiry
                            continue
                            
                        # Check key type
                        key_type = await redis.type(task_key)
                        if key_type.decode('utf-8') != 'hash':
                            logger.warning(f"Task key {task_key} has wrong type: {key_type}, recreating")
                            await redis.delete(task_key)
                            await asyncio.sleep(0.5)
                            await redis.hmset(task_key, {
                                "name": "keyword_placement",
                                "status": "running",
                                "start_time": str(datetime.now(UTC).timestamp()),
                                "progress": str(progress)
                            })
                            await redis.expire(task_key, 3600)  # Set 1 hour expiry
                            continue
                            
                        # Update progress only if key exists and has right type
                        try:
                            key_type = await redis.type(task_key)
                            key_type_str = key_type.decode('utf-8') if isinstance(key_type, bytes) else str(key_type)
                            
                            if key_type_str != 'hash':
                                logger.warning(f"Task key {task_key} has wrong type: {key_type_str}, recreating for progress update")
                                await redis.delete(task_key)
                                await asyncio.sleep(0.5)
                                await redis.hmset(task_key, {
                                    "name": "keyword_placement",
                                    "status": "running",
                                    "start_time": str(datetime.now(UTC).timestamp()),
                                    "progress": str(progress)
                                })
                                await redis.expire(task_key, 3600)  # Set 1 hour expiry
                                continue
                            
                            # Only update if key is hash type
                            progress += 2
                            progress = min(progress, 89)  # Cap at 89% until complete
                            await redis.hset(task_key, "progress", str(progress))
                        except Exception as type_check_err:
                            logger.error(f"Error checking key type or updating progress: {str(type_check_err)}")
                            await asyncio.sleep(5)  # Wait before retrying
                    except Exception as e:
                        logger.error(f"Error updating progress: {str(e)}")
                        # Don't try to recover immediately to avoid spamming logs
                        await asyncio.sleep(5)
            
            # Start progress tracking
            progress_task = asyncio.create_task(update_progress())
            
            # Execute the placement analysis with timeout
            result = await asyncio.wait_for(
                analyze_and_create_keyword_placements(ctx, brief_id, force=True),
                timeout=WAIT_TIMEOUT
            )
            
            # Stop progress tracking
            progress_task.cancel()
            try:
                await progress_task
            except asyncio.CancelledError:
                pass
            
            # Update final status with robust error handling
            try:
                exists = await redis.exists(task_key)
                if not exists:
                    logger.warning(f"Task key {task_key} doesn't exist for final update, creating")
                    await redis.hmset(task_key, {
                        "name": "keyword_placement",
                        "status": "completed",
                        "progress": "100",
                        "end_time": str(datetime.now(UTC).timestamp()),
                        "result": result if isinstance(result, str) else str(result)
                    })
                else:
                    key_type = await redis.type(task_key)
                    if key_type.decode('utf-8') != 'hash':
                        logger.warning(f"Task key {task_key} has wrong type: {key_type}, recreating for final update")
                        await redis.delete(task_key)
                        await asyncio.sleep(0.2)  # Longer delay for final update
                        await redis.hmset(task_key, {
                            "name": "keyword_placement",
                            "status": "completed",
                            "progress": "100", 
                            "end_time": str(datetime.now(UTC).timestamp()),
                            "result": result if isinstance(result, str) else str(result)
                        })
                    else:
                        # Key exists and is the right type
                        await redis.hmset(
                            task_key,
                            {
                                "status": "completed",
                                "end_time": str(datetime.now(UTC).timestamp()),
                                "progress": "100",
                                "result": result if isinstance(result, str) else str(result)
                            }
                        )
            except Exception as e:
                logger.error(f"Error updating final status: {str(e)}")
            
            # Parse success/failure from result message
            status = "completed"
            message = str(result)
            if "error" in message.lower() or "failed" in message.lower():
                status = "completed_with_warnings"
            
            # Update brief metadata with placement results
            async with optimized_transaction_pattern() as session:
                # Query in a short transaction
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if not brief:
                        logger.error(f"Brief {brief_id} not found")
                        return {"status": "error", "message": f"Brief {brief_id} not found"}
                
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
                
                metadata = {
                    **existing_metadata,
                    "keyword_placement_completed_at": datetime.now(UTC).isoformat(),
                    "keyword_placement_status": status,
                    "keyword_placement_message": message
                }
                
                # Update with a new transaction
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if brief:
                        brief.brief_metadata = metadata
            
            return {"status": status, "message": message, "brief_id": brief_id}
            
        except asyncio.TimeoutError:
            logger.warning(f"Timeout executing keyword placement for brief {brief_id}")
            # Handle timeout with robust key handling
            exists = await redis.exists(task_key)
            if exists:
                key_type = await redis.type(task_key)
                if key_type.decode('utf-8') == 'hash':
                    await redis.hset(task_key, "status", "timeout")
                else:
                    await redis.delete(task_key)
                    await redis.hmset(task_key, {
                        "name": "keyword_placement",
                        "status": "timeout",
                        "end_time": str(datetime.now(UTC).timestamp())
                    })
            return {"status": "timeout", "message": f"Keyword placement timed out after {WAIT_TIMEOUT}s", "brief_id": brief_id}
        
    except Exception as e:
        logger.error(f"Error processing keyword placement for brief {brief_id}: {str(e)}")
        # Update failure status in Redis with robust error handling
        try:
            exists = await redis.exists(task_key)
            if exists:
                key_type = await redis.type(task_key)
                if key_type.decode('utf-8') == 'hash':
                    await redis.hmset(
                        task_key,
                        mapping={
                            "status": "failed",
                            "error": str(e),
                            "end_time": str(datetime.now(UTC).timestamp())
                        }
                    )
                else:
                    await redis.delete(task_key)
                    await redis.hmset(task_key, {
                        "name": "keyword_placement",
                        "status": "failed",
                        "error": str(e),
                        "end_time": str(datetime.now(UTC).timestamp())
                    })
            else:
                await redis.hmset(task_key, {
                    "name": "keyword_placement",
                    "status": "failed",
                    "error": str(e),
                    "end_time": str(datetime.now(UTC).timestamp())
                })
        except Exception as redis_error:
            logger.error(f"Error updating Redis failure status: {str(redis_error)}")
        
        return {"status": "error", "message": str(e), "brief_id": brief_id}

