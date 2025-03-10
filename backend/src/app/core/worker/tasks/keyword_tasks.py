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
Moved from keyword_extraction.py.
"""

import asyncio
import re
from datetime import UTC, datetime
from typing import Any
import numpy as np
from arq.worker import Retry, Worker
from loguru import logger
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.core.worker.db import get_db_session
from src.app.models.seo import Brief, BriefKeyword, Keyword, PageSnapshot, TrackedPage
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
from src.app.core.worker.utils import get_deterministic_job_id, get_job_timeouts, get_tracked_pages

# Constants for retries and timeouts
MAX_RETRIES = 3
RETRY_DELAY = 10  # seconds
HTTP_TIMEOUT = 30.0  # seconds
DB_TRANSACTION_TIMEOUT = 10.0  # seconds
JOB_TIMEOUT = 600  # Match ARQ's default
WAIT_TIMEOUT = JOB_TIMEOUT // 2  # Half the job timeout for waiting on results
queue_name = 'arq:queue'

async def extract_keywords_from_snapshot(ctx, snapshot_id, brief_id, source='tracked_page'):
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
                max_keywords=50,  # Adjust as needed
                focus_keyword=brief.focus_keyword
            )

            # Extract keywords
            response = await ai_service.extract_keywords(request)

            if response.error:
                log.error(f"Error extracting keywords: {response.error}")
                raise Exception(f"AI service error: {response.error}")

            # Update snapshot metadata with extraction timestamp
            snapshot.page_metadata = {
                **(snapshot.page_metadata or {}),
                "keyword_extraction_timestamp": datetime.now(UTC).isoformat()
            }

            # Store keywords in the Keyword table and link them to the snapshot
            processed_keywords = 0
            async with get_db_session() as keyword_session:
                for keyword_text in response.keywords:
                # Use a separate transaction for each keyword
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
                        brief_keyword_stmt = (
                            pg_insert(BriefKeyword)
                            .values(
                                brief_id=brief_id,
                                keyword_id=keyword_id,
                                is_primary=False,
                                created_at=datetime.now(UTC),
                                updated_at=datetime.now(UTC),
                                is_deleted=False
                            )
                            .on_conflict_do_update(
                                index_elements=['brief_id', 'keyword_id'],
                                set_={
                                    'updated_at': datetime.now(UTC)
                                }
                            )
                        )
                        await keyword_session.execute(brief_keyword_stmt)
                        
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

async def extract_keywords(ctx, brief_id):
    # Original extract_keywords from keyword_extraction.py (Line 390)
    logger.info(f"Extracting keywords for brief: {brief_id}")
    redis = ctx['redis']

    try:
        async with get_db_session() as session:
            # step 0: create primary keyword
            # get focus keyword from brief
            brief = await session.get(Brief, brief_id)
            if not brief:
                raise ValueError(f"Brief {brief_id} not found")
            if not brief.focus_keyword:
                raise ValueError(f"No focus keyword found for brief {brief_id}")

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
            
            # step 1: queue jobs for extracting keywords from competitor snapshots
            stmt = (
                select(CompetitorPage)
                .join(BriefCompetitor)
                .where(BriefCompetitor.brief_id == brief_id)
            )
            result = await session.execute(stmt)
            competitors = result.scalars().all()
            logger.info(f"Found {len(competitors)} competitors to extract keywords from for brief {brief_id}")
            keyword_jobs = []

            max_retries = 3
            retry_count = 0
            job = None
            job_already_queued = False  # Flag to track if job is already in queue
            tracked_pages = await get_tracked_pages(brief_id)
            for tracked_page in tracked_pages:
                result = await session.execute(
                    select(PageSnapshot)
                    .where(
                        PageSnapshot.tracked_page_id == tracked_page.id
                    ).limit(1)
                )
                tracked_page_snapshot = result.scalar_one_or_none()
                if not tracked_page_snapshot:
                    logger.info(f"No snapshot found for tracked page {tracked_page.id}, skipping")
                    continue
                while retry_count < max_retries and job is None and not job_already_queued:
                    try:
                        # Queue keyword extraction with source=tracked_page
                        keyword_job_id = get_deterministic_job_id("extract_keywords_from_snapshot_", tracked_page_snapshot.id, f"brief_{brief.id}")
                        keyword_job = await redis.enqueue_job(
                            'extract_keywords_from_snapshot',
                            tracked_page_snapshot.id,
                            brief.id,
                            source='tracked_page',
                            _queue_name=queue_name,
                            _job_id=keyword_job_id
                        )
                        if keyword_job:
                            logger.info(f"Queued keyword extraction for tracked page snapshot {tracked_page_snapshot.id}")
                            keyword_jobs.append(keyword_job)

                        else:
                            logger.info(f"Keyword extraction already queued for tracked page snapshot {tracked_page_snapshot.id}")
                            break
                    except Exception as enqueue_error:
                        retry_count += 1
                        logger.error(f"Error enqueueing keyword extraction job \
                            (attempt {retry_count}/{max_retries}): {str(enqueue_error)}")
                        await asyncio.sleep(1)  # Short delay before retry

                
            for competitor in competitors:
                try:
                    is_black_listed = False
                    for domain_name in settings.DOMAIN_BLACKLIST:
                        if domain_name in competitor.url:
                            is_black_listed = True
                            break
                    if is_black_listed:
                        logger.info(f"Competitor page {competitor.url} is black listed, skipping keyword extraction")
                        continue
                    # Get the latest snapshot for this competitor page
                    snapshot_query = (
                        select(CompetitorSnapshot)
                        .where(CompetitorSnapshot.competitor_page_id == competitor.id)
                        .order_by(CompetitorSnapshot.scraped_at.desc())
                        .limit(1)
                    )
                    snapshot_result = await session.execute(snapshot_query)
                    snapshot = snapshot_result.scalar_one_or_none()

                    if not snapshot:
                        logger.warning(f"No snapshot found for competitor page {competitor.id},\
                             skipping keyword extraction")
                        continue

                    logger.info(f"Found snapshot {snapshot.id} for competitor page {competitor.id}\
                         for keyword extraction")

                    # Safely enqueue keyword extraction job with retry logic
                    max_retries = 3
                    retry_count = 0
                    job = None
                    job_already_queued = False  # Flag to track if job is already in queue

                    while retry_count < max_retries and job is None and not job_already_queued:
                        try:
                            # Generate a deterministic job ID
                            keyword_job_id = get_deterministic_job_id(
                                "extract_keywords_from_snapshot",
                                snapshot.id,
                                f"brief_{brief_id}"
                            )

                            job = await redis.enqueue_job(
                                'extract_keywords_from_snapshot',
                                snapshot.id,  # Use the actual snapshot ID, not competitor.id
                                brief_id,
                                'competitor',
                                _queue_name=queue_name,  # Use consistent queue name
                                _job_id=keyword_job_id
                            )

                            if job is None:
                                # This is not an error - it means the job is already in the queue
                                logger.info(f"Keyword extraction job for snapshot {snapshot.id} \
                                    already in queue or running")
                                # We still need to track this job for completion
                                keyword_jobs.append(True)  # Just add a placeholder to indicate we're tracking this
                                job_already_queued = True  # Set flag to indicate job is already queued
                                break  # No need to retry
                            else:
                                logger.info(f"Successfully enqueued keyword extraction job for snapshot \
                                    {snapshot.id} (competitor {competitor.id})")
                                keyword_jobs.append(job)
                        except Exception as enqueue_error:
                            retry_count += 1
                            logger.error(f"Error enqueueing keyword extraction job \
                                (attempt {retry_count}/{max_retries}): {str(enqueue_error)}")
                            await asyncio.sleep(1)  # Short delay before retry

                    if job is None and not job_already_queued:
                        error_msg = f"Failed to enqueue keyword extraction for snapshot {snapshot.id} \
                             (competitor {competitor.id}) after {max_retries} attempts"
                        logger.error(error_msg)
                except Exception as e:
                    error_msg = f"Failed to queue keyword extraction for competitor {competitor.id}: {str(e)}"
                    logger.error(error_msg)
            # step 2: queue job for getting related keywords from semrush
            job = await redis.enqueue_job(
                "get_related_keywords_semrush",
                brief_id,
                _queue_name=queue_name,
                _job_id=f"related_keywords_semrush_{brief_id}"
            )
            if job:
                keyword_jobs.append(job)
                logger.info(f"Queued job for getting related keywords from semrush: {brief_id}")
            else:
                logger.error("Failed to queue job for getting related keywords")
            # # step 3: queue job for getting google autocomplete suggestions and wait for it to finish
            # job = await redis.enqueue_job(
            #     "get_google_autocomplete_suggestions",
            #     brief_id,
            #     _queue_name=queue_name,
            #     _job_id=f"google_autocomplete_suggestions_{brief_id}"
            # )
            # if job:
            #     logger.info(f"Queued job for getting google autocomplete suggestions: {brief_id}")
            #     autocomplete_keyword_ids = await job.result(timeout=180)
            # else:
            #     logger.error("Failed to queue job for getting google autocomplete suggestions")
            # # step 4: queue job for generating keywords from seed (input from step 3)
            # for keyword_id in autocomplete_keyword_ids:
            #     job = await redis.enqueue_job(
            #         "generate_keywords_from_seed",
            #         brief_id,
            #         keyword_id,
            #         _queue_name=queue_name,
            #         _job_id=f"generate_keywords_{brief_id}_{keyword_id}"
            #     )
            #     if job:
            #         keyword_jobs.append(job)
            #         logger.info(f"Queued job for generating keyword: {keyword_id}")
            #     else:
            #         logger.error(f"Failed to queue job for generating keyword: {keyword_id}")
            
            # step 5: wait for all jobs to finish
            for job in keyword_jobs:
                if not isinstance(job, bool):
                    # Add retry logic with backoff
                    max_retries = 3
                    retry_count = 0
                    while retry_count < max_retries:
                        try:
                            await job.result(timeout=300)
                            break  # Success, exit retry loop
                        except Exception as e:
                            retry_count += 1
                            if retry_count >= max_retries:
                                # Final failure after all retries
                                logger.error(f"Failed to get job result after {max_retries} attempts: {str(e)}, type: {type(e).__name__}, job_id: {getattr(job, 'job_id', 'unknown')}")
                            else:
                                # Log retry attempt
                                logger.warning(f"Retry {retry_count}/{max_retries} for job {getattr(job, 'job_id', 'unknown')}: {str(e)}")
                                # Exponential backoff
                                await asyncio.sleep(2 ** retry_count)
            
            # step 6: queue job for getting keyword data from semrush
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

            keyword_data_jobs = []
            job = await redis.enqueue_job(
                "get_keyword_data_from_semrush",
                brief_id,
                keyword_ids,
                _queue_name=queue_name,
                _job_id=f"get_keyword_data_from_semrush_{brief_id}"
            )
            if job:
                # keyword_data_jobs.append(job)
                logger.info(f"Queued job for getting keyword data: {brief_id}")
                await job.result(timeout=180)
            else:
                logger.error("Failed to queue job for getting keyword data")
            # # step 7: queue job for getting keyword embeddings from openai
            # kw_query = (
            #     select(Keyword.id)
            #     .join(BriefKeyword, Keyword.id == BriefKeyword.keyword_id)
            #     .where(
            #         BriefKeyword.brief_id == brief_id,
            #         BriefKeyword.cosine_similarity.is_(None)
            #     ).distinct()
            # )
            # kw_results = await session.execute(kw_query)
            # keyword_ids = [row[0] for row in kw_results.all()]
            # brief = await session.get(Brief, brief_id)
            # focus_keyword = brief.focus_keyword
            # job = await redis.enqueue_job(
            #     "get_keyword_embeddings",
            #     brief_id,
            #     keyword_ids,
            #     _queue_name=queue_name,
            #     _job_id=f"get_keyword_data_{brief_id}"
            # )
            # if job:
            #     keyword_data_jobs.append(job)
            #     logger.info(f"Queued job for getting keyword embeddings: {brief_id}")
            # else:
            #     logger.error("Failed to queue job for getting keyword embeddings")
            # step 8: get missing keyword intent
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
            job = await redis.enqueue_job(
                "get_keyword_intents",
                brief_id,
                keyword_ids,
                _queue_name=queue_name,
                _job_id=f"get_keyword_intents_{brief_id}"
            )
            if job:
                keyword_data_jobs.append(job)
                logger.info(f"Queued job for getting missing keyword intents for brief {brief_id}")
            else:
                logger.error("Failed to queue job for getting keyword intents")
            # step 9: calculate keyword usage and gap
            job = await redis.enqueue_job(
                "calculate_competitor_usage_and_gap",
                brief_id,
                _queue_name=queue_name,
                _job_id=f"calculate_competitor_usage_and_gap_{brief_id}"
            )
            if job:
                keyword_data_jobs.append(job)
                logger.info(f"Queued job for calculating competitor usage and gap: {brief_id}")
            else:
                logger.error("Failed to queue job for calculating competitor usage and gap")
            # step 10: wait for steps 8&9 to finish
            for job in keyword_data_jobs:
                try:
                    await job.result(timeout=180)
                except Exception as e:
                    logger.error(f"Failed to get job result: {str(e)}")
                    continue
            # step 11: score keywords
            kw_query = (
                select(Keyword.id)
                .join(BriefKeyword, Keyword.id == BriefKeyword.keyword_id)
                .where(
                    BriefKeyword.brief_id == brief_id,
                    BriefKeyword.score.is_(None)
                ).distinct()
            )
            kw_results = await session.execute(kw_query)
            keyword_ids = [row[0] for row in kw_results.all()]
            job = await redis.enqueue_job(
                "score_keywords",
                brief_id,
                _queue_name=queue_name,
                _job_id=f"score_keywords_{brief_id}"
            )
            if job:
                logger.info(f"Queued job for scoring keywords: {brief_id}")
                await job.result(timeout=180)
            else:
                logger.error("Failed to queue job for scoring keywords")
            return "✅ Successfully extracted keywords"
    except Exception as e:
        logger.error(f"Error in keyword extraction for brief {brief_id}: {str(e)}")
        if isinstance(e, Retry):
            raise


async def calculate_competitor_usage_and_gap(ctx, brief_id):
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
                    values.append(len(re.findall(rf'{re.escape(keyword_text)}', competitor.markdown_content)) if competitor.markdown_content else 0)
                brief_keyword.competitor_usage = {"competitor_usage": values,
                            "domestic_usage": len(re.findall(rf'{re.escape(keyword_text)}', tracked_snapshot.markdown_content)) if tracked_snapshot.markdown_content else 0}
            await session.commit()
            return "✅ Successfully calculated competitor usage and gap"
    except Exception as e:
        logger.exception(f"Error calculating competitor usage and gap for brief {brief_id}: {e}")
        raise
async def get_related_keywords_semrush(ctx, brief_id):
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
            # Store related keywords in database
            for keyword in related_keywords.data:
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

async def get_google_autocomplete_suggestions(ctx, brief_id):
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
                        index_elements=["brief_id", "keyword_id"],)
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

async def generate_keywords_from_seed(ctx, brief_id, seed_keyword_id):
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
                        index_elements=["brief_id", "keyword_id"],)
                )
                await session.execute(stmt)
                logger.debug(f"Created new brief-keyword link for: {keyword_text}")
            return f"Successfully generated {len(response.keywords)} keywords from seed: {seed_keyword_id}"
    except Exception as e:
        logger.error(f"Error generating keywords from seed: {str(e)}")
        raise

async def get_keyword_intents(ctx, brief_id, keyword_ids=None):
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

async def get_keyword_embeddings(ctx, brief_id, keyword_ids=None):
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

async def score_keywords(ctx, brief_id):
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
                gap = any(keyword.competitor_usage["competitor_usage"]) and \
                    keyword.competitor_usage["domestic_usage"] == 0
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

async def get_keyword_data_from_semrush(ctx, brief_id, keyword_ids=None):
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
                logger.warning(f"Error from Semrush API: {str(api_error)}. Using mock data instead.")
                # Fall back to mock data if the API call fails
                response = semrush_service._get_mock_keyword_data(request)
            
            if not response:
                logger.info(f"No keyword data found for brief {brief_id} and keywords {keyword_ids}")
                raise ValueError(f"No keyword data found for brief {brief_id} and keywords {keyword_ids}")
            if response.error:
                logger.error(f"Error getting keyword data for brief {brief_id}: {response.error}")
                # Fall back to mock data if there's an error
                logger.warning(f"Using mock data instead due to API error.")
                response = semrush_service._get_mock_keyword_data(request)
            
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

