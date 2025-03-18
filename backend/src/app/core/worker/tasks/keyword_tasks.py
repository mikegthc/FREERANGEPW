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
from src.app.core.worker.utils import get_tracked_pages, get_deterministic_job_id, batch_insert_keywords, batch_process_with_semaphore, wait_for_job_with_timeout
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
    # Original extract_keywords_from_snapshot from keyword_extraction.py (Line 47)
    log = logger.bind(snapshot_id=snapshot_id, brief_id=brief_id, source=source)
    log.info("Starting keyword extraction")

    try:
        async with get_db_session() as session:
            # Get the snapshot based on source
            if source == 'competitor':
                snapshot = await session.get(CompetitorSnapshot, snapshot_id)
                if not snapshot:
                    raise ValueError(f"CompetitorSnapshot with id {snapshot_id} not found")
            else:
                snapshot = await session.get(PageSnapshot, snapshot_id)
                if not snapshot:
                    raise ValueError(f"PageSnapshot with id {snapshot_id} not found")
            if not snapshot.markdown_content:
                logger.warning(f"No markdown content found for snapshot {snapshot_id}")
                return "No markdown content found"
            # Check if keywords have already been extracted
            if (
                snapshot.page_metadata
                and snapshot.page_metadata.get("keyword_extraction_timestamp")
            ):
                # Check if we have keyword associations
                if source == 'competitor':
                    stmt = select(CompetitorSnapshotKeyword).where(
                        CompetitorSnapshotKeyword.competitor_snapshot_id == snapshot_id
                    ).limit(1)
                else:
                    stmt = select(BriefKeyword).where(
                        BriefKeyword.brief_id == brief_id,
                    ).limit(1)

                result = await session.execute(stmt)
                has_keywords = result.scalar_one_or_none() is not None

                if has_keywords:
                    log.info(f"Keywords already extracted for snapshot {snapshot_id} at \
                        {snapshot.page_metadata['keyword_extraction_timestamp']}")
                    return f"Keywords already extracted for snapshot {snapshot_id}"

            # Get the brief
            brief = await session.get(Brief, brief_id)
            if not brief:
                raise ValueError(f"Brief with id {brief_id} not found")

            # Initialize AI service
            ai_service = AIService()

            # Prepare request
            request = KeywordExtractionRequest(
                content=snapshot.markdown_content,
                language=brief.language.value,
                max_keywords=MAX_KEYWORDS,
                focus_keyword=brief.focus_keyword
            )

            # Extract keywords
            response = await ai_service.extract_keywords(request)

            if response.error:
                log.error(f"Error extracting keywords: {response.error}")
                
                # Improved error handling for empty error messages
                error_message = response.error if response.error and response.error.strip() else "Unknown OpenAI API error (no error message)"
                
                # If we have an empty error message, it might be a temporary OpenAI issue
                if not response.error or not response.error.strip():
                    log.warning("Empty error message from OpenAI, likely a temporary service issue")
                    # Attempt to retry with a delay (if we have retry attempts left)
                    # This will be caught by the outer exception handler which will raise a Retry
                    # if this function is being called by a retry-aware worker
                    raise Exception(f"Temporary AI service error: Empty error message returned")
                
                raise Exception(f"AI service error: {error_message}")

            # Update snapshot metadata with extraction timestamp
            snapshot.page_metadata = {
                **(snapshot.page_metadata or {}),
                "keyword_extraction_timestamp": datetime.now(UTC).isoformat()
            }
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
            # Store keywords using batch insert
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
                            # Use the model directly with the correct constraint name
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
                    # Fall back to original individual insertion logic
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

            # Update the snapshot metadata
            await session.commit()
            return f"Successfully extracted {processed_keywords} keywords from {source} snapshot {snapshot_id}"

    except Exception as e:
        logger.error(f"Error in keyword extraction: {str(e)} - for snapshot_id {snapshot_id}")
        if isinstance(e, Retry):
            raise
        raise Exception(f"Failed to extract keywords: {str(e)}")

async def extract_keywords(ctx: Worker, brief_id: int):
    """
    Extract keywords for a brief with optimized batching and concurrency.
    """
    logger.info(f"Extracting keywords for brief: {brief_id}")
    redis = ctx['redis']

    try:
        async with get_db_session() as session:
            # Step 0: Create primary keyword - Same as original
            brief = await session.get(Brief, brief_id)
            if not brief:
                raise ValueError(f"Brief {brief_id} not found")
            if not brief.focus_keyword:
                raise ValueError(f"No focus keyword found for brief {brief_id}")

            # Handle focus keyword logic - same as original
            stmt = select(BriefKeyword).where(
                BriefKeyword.brief_id == brief_id,
                BriefKeyword.is_primary.is_(True)
            )
            result = await session.execute(stmt)
            focus_keyword = result.scalar_one_or_none()
            if not focus_keyword:
                logger.info("Focus keyword not added to the keyword tables, adding")
                stmt = select(Keyword).where(
                    Keyword.keyword_text == brief.focus_keyword,
                    Keyword.language == brief.language.value.lower(),
                )
                result = await session.execute(stmt)
                db_keyword = result.scalar_one_or_none()
                if not db_keyword:
                    db_keyword = Keyword(
                        keyword_text=brief.focus_keyword,
                        language=brief.language.value.lower(),
                    )
                    session.add(db_keyword)
                    await session.commit()

                # check if briefkeyword exists but without primary flag:
                stmt = select(BriefKeyword).where(
                    BriefKeyword.brief_id == brief_id,
                    BriefKeyword.keyword_id == db_keyword.id,
                )
                result = await session.execute(stmt)
                focus_keyword = result.scalar_one_or_none()
                if focus_keyword:
                    focus_keyword.is_primary = True
                    session.add(focus_keyword)
                    await session.commit()
                else:
                    focus_keyword = BriefKeyword(
                        brief_id=brief_id,
                        keyword_id=db_keyword.id,
                        is_primary=True,
                    )
                    session.add(focus_keyword)
                    await session.commit()
            
            # IMPROVEMENT 1: Get all tracked pages and competitors first
            tracked_pages = await get_tracked_pages(brief_id)
            
            stmt = (
                select(CompetitorPage)
                .join(BriefCompetitor)
                .where(BriefCompetitor.brief_id == brief_id)
            )
            result = await session.execute(stmt)
            competitors = result.scalars().all()
            logger.info(f"Found {len(competitors)} competitors and {len(tracked_pages)} tracked pages to extract keywords from for brief {brief_id}")
            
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
                            
                            while retry_count < max_retries and job is None:
                                try:
                                    # Get appropriate snapshot based on item type
                                    snapshot = None
                                    if job_type == 'tracked_page':
                                        result = await session.execute(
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
                                            
                                        result = await session.execute(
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
                                        f"brief_{brief.id}"
                                    )
                                    
                                    # Enqueue job
                                    job = await redis.enqueue_job(
                                        'extract_keywords_from_snapshot',
                                        snapshot.id,
                                        brief.id,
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
                                logger.debug(f"Job completed successfully: {result}")
                    
                    except asyncio.TimeoutError:
                        logger.warning(f"Timed out waiting for batch results after {batch_timeout} seconds")
                        # Continue with next batch
                    
                    # Small delay between batches
                    await asyncio.sleep(0.5)
                
                logger.info(f"Extracted keywords: {completed} completed, {failed} failed")
            
            except Exception as e:
                logger.error(f"Error waiting for extraction jobs: {str(e)}")
            
            # Steps 8-11: Continue with the rest of the workflow (keyword data, scoring, etc.)
            # These can remain mostly the same since they're sequential dependencies
            
            # Step 8: Queue job for getting keyword data from semrush
            kw_query = (
                select(Keyword.id)
                .join(BriefKeyword, Keyword.id == BriefKeyword.keyword_id)
                .where(
                    BriefKeyword.brief_id == brief_id,
                    or_(
                        BriefKeyword.volume.is_(None),
                        BriefKeyword.kd.is_(None),
                        BriefKeyword.score.is_(None)
                    )
                ).distinct()
            )
            kw_results = await session.execute(kw_query)
            keyword_ids = kw_results.scalars().all()
            
            # IMPROVEMENT 6: Use a more strategic approach to SEMrush API calls
            # Split into smaller batches to avoid hitting API limits
            semrush_batch_size = settings.SEMRUSH_DATA_BATCH_SIZE  # Use configured batch size
            
            # Process in smaller batches
            for i in range(0, len(keyword_ids), semrush_batch_size):
                batch_keyword_ids = keyword_ids[i:i + semrush_batch_size]
                
                job = await redis.enqueue_job(
                    "get_keyword_data_from_semrush",
                    brief_id,
                    batch_keyword_ids,
                    _queue_name=queue_name,
                    _job_id=f"get_keyword_data_from_semrush_{brief_id}_{i}"
                )
                
                if job:
                    try:
                        # Wait for each batch to complete before proceeding
                        # This avoids overwhelming the SEMrush API
                        await job.result(timeout=180)
                        logger.info(f"Completed SEMrush data fetch for batch {i//semrush_batch_size + 1}")
                    except Exception as e:
                        logger.error(f"Failed to get SEMrush data for batch {i//semrush_batch_size + 1}: {str(e)}")
                else:
                    logger.error(f"Failed to queue job for getting keyword data batch {i//semrush_batch_size + 1}")
            
            # Step 9: Calculate keyword usage and gap
            job = await redis.enqueue_job(
                "calculate_competitor_usage_and_gap",
                brief_id,
                _queue_name=queue_name,
                _job_id=f"calculate_competitor_usage_and_gap_{brief_id}"
            )
            
            # Step 10: Get keyword intents for any keywords missing them
            kw_query = (
                select(Keyword.id)
                .join(BriefKeyword, Keyword.id == BriefKeyword.keyword_id)
                .where(
                    BriefKeyword.brief_id == brief_id,
                    BriefKeyword.intent.is_(None),
                ).distinct()
            )
            kw_results = await session.execute(kw_query)
            keyword_ids = [row[0] for row in kw_results.all()]
            
            # IMPROVEMENT 7: Process intents in batches
            intent_batch_size = 50
            for i in range(0, len(keyword_ids), intent_batch_size):
                batch_keyword_ids = keyword_ids[i:i + intent_batch_size]
                
                job = await redis.enqueue_job(
                    "get_keyword_intents",
                    brief_id,
                    batch_keyword_ids,
                    _queue_name=queue_name,
                    _job_id=f"get_keyword_intents_{brief_id}_{i}"
                )
                
                if job:
                    logger.info(f"Queued job for getting keyword intents batch {i//intent_batch_size + 1}")
                else:
                    logger.error(f"Failed to queue job for getting keyword intents batch {i//intent_batch_size + 1}")
            
            # Wait for gap calculation to complete (required for scoring)
            if job:
                try:
                    await job.result(timeout=180)
                    logger.info("Competitor usage and gap calculation completed")
                except Exception as e:
                    logger.error(f"Failed to calculate competitor usage and gap: {str(e)}")
            
            # Step 11: Score keywords
            job = await redis.enqueue_job(
                "score_keywords",
                brief_id,
                _queue_name=queue_name,
                _job_id=f"score_keywords_{brief_id}"
            )
            
            if job:
                try:
                    await job.result(timeout=180)
                    logger.info("Keyword scoring completed")
                except Exception as e:
                    logger.error(f"Failed to score keywords: {str(e)}")
            else:
                logger.error("Failed to queue job for scoring keywords")
            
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
                "keyword_extraction_results": result if isinstance(result, dict) else {"status": "error", "message": str(result)}
            }
            
            # Step 3: Update with a new transaction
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
        return f"❌ Failed to extract keywords: {str(e)}"

async def calculate_competitor_usage_and_gap(ctx: Worker, brief_id: int):
    # Original calculate_competitor_usage_and_gap from keyword_extraction.py (Line 1167)
    logger.info(f"Calculating competitor usage and gap for brief {brief_id}")
    try:
        async with get_db_session() as session:
            # get keywords
            stmt = (
                select(BriefKeyword, Keyword.keyword_text)
                .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                .where(BriefKeyword.brief_id == brief_id)
            )
            result = await session.execute(stmt)
            keywords = result.all()
            if not keywords:
                logger.info(f"No keywords found for brief {brief_id}")
                raise ValueError(f"No keywords found for brief {brief_id}")
            # get competitor ids
            stmt = (
                select(CompetitorPage.id)
                .join(BriefCompetitor)
                .where(BriefCompetitor.brief_id == brief_id)
            )
            result = await session.execute(stmt)
            competitor_ids = result.scalars().all()
            # get competitor snapshots
            stmt = (
                select(CompetitorSnapshot)
                .where(CompetitorSnapshot.competitor_page_id.in_(competitor_ids))
                .distinct(CompetitorSnapshot.competitor_page_id)
                .order_by(CompetitorSnapshot.competitor_page_id, CompetitorSnapshot.scraped_at.desc())
                )
            result = await session.execute(stmt)
            competitors = result.scalars().all()
            if not competitors:
                logger.info(f"No competitors found for brief {brief_id}")
                raise ValueError(f"No competitors found for brief {brief_id}")

            #get tracked page snapshot
            stmt = (
                select(PageSnapshot)
                .join(
                    TrackedPage,
                    PageSnapshot.tracked_page_id == TrackedPage.id
                    )
                .where(TrackedPage.brief_id == brief_id)
            )
            result = await session.execute(stmt)
            tracked_snapshot = result.scalars().first()
            if not tracked_snapshot:
                logger.info(f"No tracked page snapshot found for brief {brief_id}")
                raise ValueError(f"No tracked page snapshot found for brief {brief_id}")
            for brief_keyword, keyword_text in keywords:
                values = []
                for competitor in competitors:
                    values.append(len(re.findall(rf'\b{re.escape(keyword_text)}\b', competitor.markdown_content)) if competitor.markdown_content else 0)
                brief_keyword.competitor_usage = {"competitor_usage": values,
                            "domestic_usage": len(re.findall(rf'\b{re.escape(keyword_text)}\b', tracked_snapshot.markdown_content)) if tracked_snapshot.markdown_content else 0}
            await session.commit()
            return "✅ Successfully calculated competitor usage and gap"
    except Exception as e:
        logger.exception(f"Error calculating competitor usage and gap for brief {brief_id}: {e}")
        raise
async def get_related_keywords_semrush(ctx: Worker, brief_id: int):
    # Original get_related_keywords_semrush from keyword_extraction.py (Line 758)

    logger.info(f"Getting semrush related keywords for brief {brief_id}")
    async with get_db_session() as session:
        try:
            # Get brief
            brief = await session.get(Brief, brief_id)
            if not brief:
                raise ValueError(f"Brief {brief_id} not found")

            # Get semrush service
            semrush_service = ctx.get('semrush_service')
            if not semrush_service:
                semrush_service= SemrushService(worker_ctx=ctx)
                logger.info("Semrush service not configured")

            # Get related keywords
            request = SemrushKeywordRequest(
                keyword=brief.focus_keyword,
                database=brief.country.value.lower()
            )
            logger.info(f"Getting semrush related keywords for brief {brief_id} and request {request}")

            related_keywords = await semrush_service.get_related_keywords(request)
            if related_keywords.error:
                logger.error(f"Error getting semrush related keywords for brief {brief_id}: {related_keywords.error}")
                raise Exception(f"Semrush API error: {related_keywords.error}")
            filtered_keywords = []
            for kw in related_keywords.data:
                is_branded = False
                for branded_kw in settings.BRAND_NAMES:
                    if branded_kw.lower() in kw["keyword"].lower():
                        is_branded = True
                        break
                if not is_branded:
                    filtered_keywords.append(kw)
            # Store related keywords in database
            for keyword in filtered_keywords:
                branded = False
                for brand_name in settings.BRAND_NAMES:
                    if brand_name in keyword["keyword"]:
                        branded = True
                        break
                if branded:
                    logger.debug(f"Skipping branded keyword: {keyword['keyword']}")
                    continue
                keyword_text = keyword["keyword"]
                stmt = select(Keyword).where(
                    Keyword.keyword_text == keyword_text,
                    Keyword.is_deleted.is_(False),
                    Keyword.language == brief.language.value.lower()
                )
                result = await session.execute(stmt)
                db_keyword = result.scalar_one_or_none()
                if not db_keyword:
                    try:
                        db_keyword = Keyword(
                            keyword_text=keyword_text,
                            language=brief.language.value.lower(),
                            volume=keyword["volume"],
                            kd=keyword["kd"],
                            created_at=datetime.now(UTC),
                            updated_at=datetime.now(UTC)
                        )
                        session.add(db_keyword)
                        await session.flush()
                        logger.info(f"Created new keyword: {keyword_text}")
                    except Exception as e:
                        # If we get a unique violation here, try to get the existing keyword again
                        if "unique constraint" in str(e).lower():
                            stmt = select(Keyword).where(
                                Keyword.keyword_text == keyword_text,
                                Keyword.language == brief.language.value.lower()
                            )
                            result = await session.execute(stmt)
                            keyword = result.scalar_one_or_none()
                            if not keyword:
                                raise  # Re-raise if we still can't find it
                        else:
                            raise
                else:
                    db_keyword.volume = keyword["volume"]
                    db_keyword.kd = keyword["kd"]
                    db_keyword.updated_at = datetime.now(UTC)
                    logger.info(f"Updated keyword: {keyword_text}")

                # Create or update BriefKeyword for tracked page
                stmt = select(BriefKeyword).where(
                    BriefKeyword.brief_id == brief_id,
                    BriefKeyword.keyword_id == db_keyword.id,
                )
                result = await session.execute(stmt)
                brief_keyword = result.scalar_one_or_none()

                if not brief_keyword:
                    brief_keyword = BriefKeyword(
                        brief_id=brief_id,
                        keyword_id=db_keyword.id,
                        volume=keyword["volume"],
                        kd=keyword["kd"],
                        intent=keyword["intents"],
                        created_at=datetime.now(UTC),
                        updated_at=datetime.now(UTC)
                    )
                    session.add(brief_keyword)
                    logger.info(f"Created new brief-keyword link for: {keyword_text}")
                else:
                    brief_keyword.volume = keyword["volume"]
                    brief_keyword.kd = keyword["kd"]
                    brief_keyword.intent = keyword["intents"]
                    logger.info(f"Updated brief-keyword link for: {keyword_text}")

                # Commit changes
            await session.commit()
            logger.info(f"Stored semrush related keywords for brief {brief_id}")
            return f"Stored semrush related keywords for brief {brief_id}"
        except SQLAlchemyError as e:
            logger.error(f"Error storing semrush related keywords for brief {brief_id}: {str(e)}")
            raise
        except Exception as e:
            logger.error(f"Error getting semrush related keywords for brief {brief_id}: {str(e)}")
            # raise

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
    Process keyword extraction for a brief using graph-based approach.
    
    Args:
        redis: Redis client
        brief_id: ID of the brief
        
    Returns:
        Dict[str, Any]: Results of keyword extraction
    """
    logger.info(f"Processing keyword extraction for brief {brief_id}")
    
    # Generate a deterministic job ID
    job_id = get_deterministic_job_id("full_keyword_extraction", brief_id)
    
    # Enqueue job with proper error handling
    try:
        job = await redis.enqueue_job(
            "extract_keywords",
            brief_id,
            _queue_name=queue_name,
            _job_id=job_id
        )
        
        if job is None:
            logger.info(f"Keyword extraction job for brief {brief_id} already in queue or running")
            return {"status": "job_already_in_queue", "brief_id": brief_id}
        
        # Wait for job with timeout
        result = await wait_for_job_with_timeout(job, WAIT_TIMEOUT, 
                                               {"status": "timeout", "brief_id": brief_id})
        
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
                        "keyword_extraction_results": result if isinstance(result, dict) else {"status": "error", "message": str(result)}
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
        return {"status": "error", "message": str(e), "brief_id": brief_id}

async def process_keyword_placement_for_graph(redis: Redis, brief_id: int) -> Dict[str, Any]:
    """
    Process keyword placement analysis for a brief using graph-based approach.
    
    Args:
        redis: Redis client
        brief_id: ID of the brief
        
    Returns:
        Dict[str, Any]: Results of keyword placement analysis
    """
    logger.info(f"Processing keyword placement for brief {brief_id}")
    
    # First, get keywords and sections using optimized DB access
    keywords = []
    sections = []
    
    try:
        async with optimized_transaction_pattern() as session:
            # Step 1: Query data with a short transaction
            async with session.begin():
                # Get keywords
                keyword_stmt = (
                    select(BriefKeyword)
                    .where(BriefKeyword.brief_id == brief_id)
                    .order_by(BriefKeyword.importance.desc())
                )
                keyword_result = await session.execute(keyword_stmt)
                keywords = keyword_result.scalars().all()
                
                # Get brief sections
                section_stmt = (
                    select(BriefSection)
                    .where(BriefSection.brief_id == brief_id)
                    .order_by(BriefSection.order)
                )
                section_result = await session.execute(section_stmt)
                sections = section_result.scalars().all()
    except Exception as e:
        logger.error(f"Error querying brief data for keyword placement: {str(e)}")
        return {"status": "error", "message": f"Database error: {str(e)}"}
    
    if not keywords:
        logger.warning(f"No keywords found for brief {brief_id}, skipping placement analysis")
        return {"status": "no_keywords", "brief_id": brief_id}
    
    if not sections:
        logger.warning(f"No sections found for brief {brief_id}, skipping placement analysis")
        return {"status": "no_sections", "brief_id": brief_id}
    
    # Generate a deterministic job ID
    job_id = get_deterministic_job_id("keyword_placement", brief_id)
    
    # Enqueue job with proper error handling
    try:
        job = await redis.enqueue_job(
            "analyze_and_create_keyword_placements",
            brief_id,
            _queue_name=queue_name,
            _job_id=job_id
        )
        
        if job is None:
            logger.info(f"Keyword placement job for brief {brief_id} already in queue or running")
            return {"status": "job_already_in_queue", "brief_id": brief_id}
        
        # Wait for job with timeout
        result = await wait_for_job_with_timeout(job, WAIT_TIMEOUT,
                                               {"status": "timeout", "brief_id": brief_id})
        
        # Update brief metadata with placement analysis status
        try:
            async with optimized_transaction_pattern() as session:
                # Step 1: Query with short transaction
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if not brief:
                        logger.error(f"Brief {brief_id} not found when updating placement status")
                
                if brief:
                    # Step 2: Prepare data - Handle case where brief_metadata might be a string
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
                        "keyword_placement_completed_at": datetime.now(UTC).isoformat()
                    }
                    
                    # Count placements
                    placement_count = 0
                    if isinstance(result, dict) and "placement_count" in result:
                        placement_count = result["placement_count"]
                        metadata["keyword_placement_count"] = placement_count
                    
                    # Step 3: Update with new transaction
                    async with session.begin():
                        brief = await session.get(Brief, brief_id)
                        if brief:
                            brief.brief_metadata = metadata
        except Exception as e:
            logger.error(f"Error updating brief metadata for keyword placement: {str(e)}")
        
        return result
        
    except Exception as e:
        logger.error(f"Error in keyword placement for brief {brief_id}: {str(e)}")
        return {"status": "error", "message": str(e), "brief_id": brief_id}

