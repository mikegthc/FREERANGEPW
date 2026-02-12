"""Graph-based keyword extraction workflow.

This module contains functions for orchestrating keyword extraction using a graph-based approach with progress tracking.
"""

import asyncio
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from arq.connections import ArqRedis
from arq.jobs import Job
from arq.worker import Retry
from langfuse import observe
from loguru import logger
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from src.app.core.config import settings
from src.app.core.protocols.document import HasLanguage
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.utils.redis_helpers import update_task_status
from src.app.core.utils.task_helpers import update_brief_metadata
from src.app.core.worker.constants import RETRY_DELAY, queue_name
from src.app.core.worker.utils import (
    batch_process_with_semaphore,
    enqueue_job_with_observability_meta,
    get_batch_job_results,
    get_deterministic_job_id,
    get_job_status_safely,
    get_tracked_pages,
    wait_for_job_with_timeout,
)
from src.app.models.seo import (
    BriefKeyword,
    Document,
    Keyword,
    PageSnapshot,
)
from src.app.models.serp import BriefCompetitor, CompetitorPage, CompetitorSnapshot

from .orchestration import add_manual_keywords_for_focus_keyword


@observe(name="process_keyword_extraction_for_graph", as_type="span")
async def process_keyword_extraction_for_graph(redis: ArqRedis, document_id: int, force: bool = False) -> dict[str, Any]:
    """Process keyword extraction for any document type using graph-based approach with progress tracking.

    This is the main entry point for the graph-based orchestrator. Works with Brief, KeywordAnalysis,
    and CompetitorAnalysis documents.

    Args:
        redis: Redis client
        document_id: ID of the document (Brief, KeywordAnalysis, or CompetitorAnalysis)
        force: If True, will force reprocessing of all steps even if data already exists

    Returns:
        dict[str, Any]: Results of the keyword extraction process
    """
    # Generic wrapper - determine document type and route accordingly
    from src.app.core.worker.tasks.document_tasks_generic import get_document_context
    from src.app.models.enums import DocumentType

    try:
        doc_context = await get_document_context(document_id)
        doc_type = doc_context["document_type"]
        logger.info(f"Processing keyword extraction for {doc_type.value} document {document_id}")
    except Exception as e:
        logger.error(f"Failed to get document context for {document_id}: {e}")
        raise ValueError(f"Document {document_id} not found or invalid")

    if doc_type == DocumentType.BRIEF or doc_type == DocumentType.KEYWORD_ANALYSIS:
        # For Brief documents, use the original implementation
        return await process_keyword_extraction_for_graph_brief(redis, document_id, force)

    elif doc_type == DocumentType.KEYWORD_ANALYSIS:
        # For KeywordAnalysis documents, use simplified implementation
        from src.app.core.worker.tasks.document_tasks_generic import build_task_key
        from src.app.core.worker.tasks.keyword_extraction_tasks import (
            _process_keyword_analysis_extraction,
        )

        task_key = build_task_key(doc_type, document_id, "keyword_extraction")
        return await _process_keyword_analysis_extraction(redis, document_id, force, task_key, doc_context)

    elif doc_type == DocumentType.COMPETITOR_ANALYSIS:
        # For CompetitorAnalysis documents, skip processing as per code review comment
        logger.info(f"Skipping keyword extraction for CompetitorAnalysis {document_id} - not applicable")
        return {"status": "skipped", "reason": "Keyword extraction not applicable for competitor analysis"}

    else:
        raise ValueError(f"Unsupported document type: {doc_type}")


@observe(
    name="process_keyword_extraction_for_graph_brief",
    as_type="span",
    capture_input=False,
    capture_output=False,
)
async def process_keyword_extraction_for_graph_brief(redis: ArqRedis, document_id: int, force: bool = False) -> dict[str, Any]:
    """Process keyword extraction for a brief using graph-based approach with progress tracking.

    This contains the original Brief-specific implementation.

    Args:
        redis: Redis client
        document_id: ID of the document (Brief)
        force: If True, will force reprocessing of all steps even if data already exists

    Returns:
        dict[str, Any]: Results of the keyword extraction process
    """
    logger.info(f"Processing keyword extraction for document {document_id} with force={force}")

    # Initialize task status tracking
    task_key = f"task:document_{document_id}:keyword_extraction"

    # Initialize task status using utility function from utils.py
    await update_task_status(
        redis=redis, task_key=task_key, status="running", progress=0, task_name="keyword_extraction"
    )

    try:
        # Step 1: Get the document info first
        document = None
        focus_keyword = None

        # First transaction: Fetch document and check for primary keyword
        async with optimized_transaction_pattern() as session:
            async with session.begin():
                # Get document data
                document = await session.get(Document, document_id)
                if not document:
                    raise ValueError(f"Document {document_id} not found")
                if not document.focus_keyword:
                    raise ValueError(
                        f"No focus keyword found for document {document_id}"
                    )
                if not isinstance(document, HasLanguage):
                    raise ValueError(
                        f"Document {document_id} does not support language requirement"
                    )

                # Check for primary keyword
                stmt_bk = select(BriefKeyword).where(
                    BriefKeyword.document_id == document_id, BriefKeyword.is_primary.is_(True)
                )
                result_bk = await session.execute(stmt_bk)
                focus_keyword = result_bk.scalar_one_or_none()

        # Update progress to 10%
        await update_task_status(
            redis=redis, task_key=task_key, status="running", progress=10, task_name="keyword_extraction"
        )

        # Second transaction: Handle focus keyword if needed
        if not focus_keyword and document:
            logger.info("Focus keyword not added to the keyword tables, adding")

            # Create db_keyword in a separate transaction
            db_keyword_id = None
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    stmt = (
                        pg_insert(Keyword)
                        .values(
                            keyword_text=document.focus_keyword.lower(),
                            language=document.language.value.lower(),
                            created_at=datetime.now(UTC),
                            updated_at=datetime.now(UTC),
                            is_deleted=False,
                        )
                        .on_conflict_do_update(
                            constraint="uq_keyword_text_language",
                            set_={
                                "updated_at": datetime.now(UTC),
                                "is_deleted": False,
                            },
                        )
                        .returning(Keyword.id)
                    )
                    db_keyword_id = (await session.execute(stmt)).scalar_one_or_none()
                    await session.commit()

            # Create brief-keyword association in a separate transaction
            if db_keyword_id:
                async with optimized_transaction_pattern() as session:
                    async with session.begin():
                        # Create brief keyword association
                        focus_keyword = BriefKeyword(
                            document_id=document_id,
                            keyword_id=db_keyword_id,
                            is_primary=True,
                            created_at=datetime.now(UTC),
                            updated_at=datetime.now(UTC),
                            is_deleted=False,
                        )
                        session.add(focus_keyword)
                        # Let context manager handle commit/rollback

        # Update progress to 20%
        await update_task_status(
            redis=redis, task_key=task_key, status="running", progress=20, task_name="keyword_extraction"
        )

        # Extra Step: Add previously manual added keywords for this focus keyword
        if focus_keyword and document:
            await add_manual_keywords_for_focus_keyword(
                document_id=document_id, focus_keyword_text=document.focus_keyword
            )

        # Step 2: Get tracked pages and competitors efficiently
        # Using optimized utility function from worker.utils
        tracked_pages = await get_tracked_pages(document_id)

        # Get competitors with optimized transaction
        competitors: Sequence[CompetitorPage] = []
        async with optimized_transaction_pattern() as session:
            async with session.begin():
                stmt_cp = select(CompetitorPage).join(BriefCompetitor).where(BriefCompetitor.document_id == document_id)
                result_cp = await session.execute(stmt_cp)
                competitors = result_cp.scalars().all()

        logger.info(
            f"Found {len(competitors)} competitors and {len(tracked_pages)} tracked pages for keyword extraction"
        )

        # Update progress to 30%
        await update_task_status(
            redis=redis, task_key=task_key, status="running", progress=30, task_name="keyword_extraction"
        )

        # Step 3: Extract keywords from tracked pages
        tracked_page_jobs: list[Job | dict[str, str]] = []
        if tracked_pages:
            # Simpler implementation since we typically have just 1 tracked page
            for tracked_page in tracked_pages:
                async with optimized_transaction_pattern() as session:
                    async with session.begin():
                        # Get latest snapshot
                        result = await session.execute(
                            select(PageSnapshot)
                            .where(PageSnapshot.tracked_page_id == tracked_page.id)
                            .order_by(PageSnapshot.scraped_at.desc())
                            .limit(1)
                        )
                        snapshot = result.scalar_one_or_none()

                        if snapshot:
                            # Generate deterministic job ID
                            job_id = get_deterministic_job_id(
                                "extract_keywords_from_snapshot_", snapshot.id, f"document_{document_id}"
                            )

                            # Check if job is already running
                            job_status = await get_job_status_safely(job_id, redis)
                            if job_status in ["queued", "in_progress"]:
                                logger.info(
                                    f"Job already queued for tracked page {tracked_page.id} with status: {job_status}"
                                )
                                tracked_page_jobs.append({"job_id": job_id, "status": job_status})
                                continue

                            # Enqueue job
                            job = await enqueue_job_with_observability_meta(
                                redis,
                                "extract_keywords_from_snapshot",
                                snapshot.id,
                                document_id,
                                source="tracked_page",
                                force=force,
                                _queue_name=queue_name,
                                _job_id=job_id,
                            )

                            if job:
                                logger.info(f"Successfully queued extraction job for tracked page {tracked_page.id}")
                                tracked_page_jobs.append(job)
                            else:
                                logger.info(f"Job already queued for tracked page {tracked_page.id}")
                                tracked_page_jobs.append({"job_id": job_id, "status": "unknown"})
                        else:
                            logger.warning(f"No snapshot found for tracked page {tracked_page.id}")

        # Step 4: Extract keywords from competitors using batch_process_with_semaphore
        competitor_jobs = []
        if competitors:

            async def process_competitor(competitor: CompetitorPage) -> Job | dict[str, str] | None:
                # Skip blacklisted domains
                if any(domain_name in competitor.url for domain_name in settings.DOMAIN_BLACKLIST):
                    logger.info(f"Competitor page {competitor.url} is blacklisted, skipping")
                    return None

                async with optimized_transaction_pattern() as session:
                    async with session.begin():
                        # Get latest snapshot
                        result = await session.execute(
                            select(CompetitorSnapshot)
                            .where(CompetitorSnapshot.competitor_page_id == competitor.id)
                            .order_by(CompetitorSnapshot.scraped_at.desc())
                            .limit(1)
                        )
                        snapshot = result.scalar_one_or_none()

                        if snapshot:
                            # Generate deterministic job ID
                            job_id = get_deterministic_job_id(
                                "extract_keywords_from_snapshot_", snapshot.id, f"document_{document_id}"
                            )

                            # Check if job is already running
                            job_status = await get_job_status_safely(job_id, redis)
                            if job_status in ["queued", "in_progress"]:
                                logger.info(
                                    f"Job already queued for competitor {competitor.id} with status: {job_status}"
                                )
                                return {"job_id": job_id, "status": job_status}

                            # Enqueue job
                            job = await enqueue_job_with_observability_meta(
                                redis,
                                "extract_keywords_from_snapshot",
                                snapshot.id,
                                document_id,
                                source="competitor",
                                force=force,
                                _queue_name=queue_name,
                                _job_id=job_id,
                            )

                            if job:
                                logger.info(f"Successfully queued extraction job for competitor {competitor.id}")
                                return job
                            else:
                                logger.info(f"Job already queued for competitor {competitor.id}")
                                return {"job_id": job_id, "status": "unknown"}
                        else:
                            logger.warning(f"No snapshot found for competitor {competitor.id}")
                            return None

            # Process competitors with concurrency control
            competitor_results = await batch_process_with_semaphore(
                competitors,
                process_competitor,
                batch_size=5,  # Process all competitors in one batch since we have max 5
                max_concurrency=5,  # Allow all to run concurrently
            )

            competitor_jobs = [job for job in competitor_results if job is not None]

        # Step 4.5: Extract keywords from Snippets
        snippet_job_id = get_deterministic_job_id("extract_keywords_from_snippets", document_id)
        job_status = await get_job_status_safely(snippet_job_id, redis)

        if job_status in ["queued", "in_progress"]:
            logger.info(f"Snippet keywords job already running with status: {job_status}")
            snippet_job = {"job_id": snippet_job_id, "status": job_status}
        else:
            snippet_job = await enqueue_job_with_observability_meta(
                redis,
                "extract_keywords_from_snippets",
                document_id,
                force=force,
                _queue_name=queue_name,
                _job_id=snippet_job_id,
            )
            logger.info("Queued job for extracting keywords from snippets")

        # Step 5: Queue SEMrush related keywords
        semrush_job_id = get_deterministic_job_id("related_keywords_semrush", document_id)
        job_status = await get_job_status_safely(semrush_job_id, redis)

        if job_status in ["queued", "in_progress"]:
            logger.info(f"SEMrush related keywords job already running with status: {job_status}")
            semrush_job = {"job_id": semrush_job_id, "status": job_status}
        else:
            semrush_job = await enqueue_job_with_observability_meta(
                redis,
                "get_related_keywords_semrush",
                document_id,
                force=force,
                _queue_name=queue_name,
                _job_id=semrush_job_id,
            )
            logger.info("Queued job for getting related keywords from SEMrush")

        # Combine all jobs
        all_jobs = tracked_page_jobs + competitor_jobs
        if snippet_job:
            all_jobs.append(snippet_job)
        if semrush_job:
            all_jobs.append(semrush_job)

        # Step 5.5: Get Google Ads keywords
        google_ads_job_id = get_deterministic_job_id("related_keywords_google_ads", document_id)
        job_status = await get_job_status_safely(google_ads_job_id, redis)

        if job_status in ["queued", "in_progress"]:
            logger.info(f"Google Ads related keywords job already running with status: {job_status}")
            google_ads_job = {"job_id": google_ads_job_id, "status": job_status}
        else:
            google_ads_job = await enqueue_job_with_observability_meta(
                redis,
                "get_google_ads_keywords",
                document_id,
                force=force,
                _queue_name=queue_name,
                _job_id=google_ads_job_id,
            )
            logger.info("Queued job for getting related keywords from Google Ads")
            if google_ads_job:
                all_jobs.append(google_ads_job)
            else:
                logger.warning("Failed to queue Google Ads related keywords job")

        # Step 5.6: Get Google Autocomplete Keywords
        google_autocomplete_job_id = get_deterministic_job_id("get_google_autocomplete_suggestions", document_id)
        job_status = await get_job_status_safely(google_autocomplete_job_id, redis)

        if job_status in ["queued", "in_progress"]:
            logger.info(f"Google Autocomplete related keywords job already running with status: {job_status}")
            google_autocomplete_job = {"job_id": google_autocomplete_job_id, "status": job_status}
        else:
            google_autocomplete_job = await enqueue_job_with_observability_meta(
                redis,
                "get_google_autocomplete_suggestions",
                document_id,
                force=force,
                _queue_name=queue_name,
                _job_id=google_autocomplete_job_id,
            )
            logger.info("Queued job for getting related keywords from Google Autocomplete")
            if google_autocomplete_job:
                all_jobs.append(google_autocomplete_job)
            else:
                logger.warning("Failed to queue Google Autocomplete related keywords job")

        # Update progress to 50%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=50,
            task_name="keyword_extraction",
            metadata={"job_count": len(all_jobs)},
        )

        # Step 6: Wait for extraction jobs
        actual_jobs = [job for job in all_jobs if isinstance(job, Job)]

        if actual_jobs:
            try:
                # Use utility for batch job processing with proper timeouts
                batch_results = await get_batch_job_results(
                    jobs=actual_jobs,
                    batch_size=5,  # Process all jobs in one batch since we have few
                    timeout_per_batch=300,  # 5 minutes per batch
                    default_value={"status": "timeout", "message": "Job timed out"},
                )

                # Count completed jobs
                completed = sum(
                    1
                    for result in batch_results
                    if not isinstance(result, Exception)
                    and not (isinstance(result, dict) and result.get("status") == "timeout")
                )
                failed = len(batch_results) - completed

                if failed > 0:
                    logger.warning(f"Completed {completed} jobs with {failed} failures")
                else:
                    logger.info(f"Successfully completed all {completed} extraction jobs")

            except Exception as e:
                logger.error(f"Error waiting for extraction jobs: {str(e)}")
                # Continue despite errors

        # Update progress to 70%
        await update_task_status(
            redis=redis, task_key=task_key, status="running", progress=70, task_name="keyword_extraction"
        )

        # Step 7: Calculate competitor usage and gap
        gap_job_id = get_deterministic_job_id("gap_calculation", document_id)
        job_status = await get_job_status_safely(gap_job_id, redis)

        if job_status in ["queued", "in_progress"]:
            logger.info(f"Gap calculation job already running with status: {job_status}")
        else:
            gap_job = await enqueue_job_with_observability_meta(
                redis,
                "calculate_competitor_usage_and_gap",
                document_id,
                force=force,
                _queue_name=queue_name,
                _job_id=gap_job_id,
            )

            if gap_job:
                try:
                    gap_result = await wait_for_job_with_timeout(
                        gap_job,
                        timeout=180,  # 3 minutes
                        default_value={"status": "timeout", "message": "Gap calculation timed out"},
                    )
                    logger.info("Competitor usage and gap calculation completed")
                except Exception as e:
                    logger.error(f"Failed to calculate competitor usage and gap: {str(e)}")

        # Update progress to 80%
        await update_task_status(
            redis=redis, task_key=task_key, status="running", progress=80, task_name="keyword_extraction"
        )

        # 8.1: Get Google Ads data for keywords if needed
        should_get_google_ads = True
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    stmt_sc = (
                        select(func.count(Keyword.id))
                        .join(BriefKeyword)
                        .where(
                            BriefKeyword.document_id == document_id,
                            or_(Keyword.volume.is_(None)),
                        )
                    )
                    result_sc = await session.execute(stmt_sc)
                    google_ads_none_count = result_sc.scalar_one()
                    should_get_google_ads = google_ads_none_count > 0

        if should_get_google_ads:
            google_ads_data_job_id = get_deterministic_job_id(
                "get_keyword_data_from_google_ads", document_id
            )
            job_status = await get_job_status_safely(google_ads_data_job_id, redis)
            if job_status not in ["queued", "in_progress"]:
                logger.info(f"Enqueuing Google ads data job for document {document_id}")
                job = await enqueue_job_with_observability_meta(
                    redis,
                    "get_keyword_data_from_google_ads",
                    document_id,
                    force=force,
                    _queue_name=queue_name,
                    _job_id=google_ads_data_job_id,
                )

                if job:
                    logger.info(
                        f"Waiting for Google ads data for document {document_id}"
                    )
                    try:
                        # Wait with increased timeout
                        result = await wait_for_job_with_timeout(
                            job,
                            timeout=600,  # 10 minutes - increased for reliability
                            default_value={"status": "timeout"},
                        )
                        if (
                            result
                            and isinstance(result, dict)
                            and result.get("status") == "success"
                        ):
                            logger.info(
                                f"Google ads data successfully fetched for document {document_id}"
                            )
                        else:
                            logger.warning(
                                f"Google ads data task completed with result: {result}"
                            )
                    except Exception as e:
                        logger.error(f"Error waiting for Google ads data job: {str(e)}")
                else:
                    logger.info(
                        f"Google ads data job already queued for document {document_id}"
                    )
            else:
                logger.info(
                    f"Google ads data job already running with status: {job_status}"
                )
        else:
            logger.info(
                f"Skipping Google ads data for document {document_id} (already exists)"
            )

        # 8.2: Get SEMrush data for keywords if needed
        should_get_semrush = True
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    stmt_sc = (
                        select(func.count(Keyword.id))
                        .join(BriefKeyword)
                        .where(
                            BriefKeyword.document_id == document_id,
                            or_(Keyword.volume.is_(None), Keyword.kd.is_(None)),
                        )
                    )
                    result_sc = await session.execute(stmt_sc)
                    semrush_none_count = result_sc.scalar_one()
                    should_get_semrush = semrush_none_count > 0

        if should_get_semrush:
            semrush_data_job_id = get_deterministic_job_id("get_keyword_data_from_semrush", document_id)
            job_status = await get_job_status_safely(semrush_data_job_id, redis)

            if job_status not in ["queued", "in_progress"]:
                logger.info(f"Enqueuing SEMrush data job for document {document_id}")
                job = await enqueue_job_with_observability_meta(
                    redis,
                    "get_keyword_data_from_semrush",
                    document_id,
                    force=force,
                    _queue_name=queue_name,
                    _job_id=semrush_data_job_id,
                )

                if job:
                    logger.info(f"Waiting for SEMrush data for document {document_id}")
                    try:
                        # Wait with increased timeout
                        result = await wait_for_job_with_timeout(
                            job,
                            timeout=600,  # 10 minutes - increased for reliability
                            default_value={"status": "timeout"},
                        )
                        if result and isinstance(result, dict) and result.get("status") == "success":
                            logger.info(f"SEMrush data successfully fetched for document {document_id}")
                        else:
                            logger.warning(f"SEMrush data task completed with result: {result}")
                    except Exception as e:
                        logger.error(f"Error waiting for SEMrush data job: {str(e)}")
                else:
                    logger.info(f"SEMrush data job already queued for document {document_id}")
            else:
                logger.info(f"SEMrush data job already running with status: {job_status}")
        else:
            logger.info(f"Skipping SEMrush data for document {document_id} (already exists)")

        # Step 9: Process final tasks in parallel
        final_tasks = []

        # 9.1: Calculate keyword embeddings if needed
        should_embed = True
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    stmt_ec = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id, BriefKeyword.cosine_similarity.isnot(None)
                    )
                    result_ec = await session.execute(stmt_ec)
                    embedded_count = result_ec.scalar_one()
                    should_embed = embedded_count == 0

        if should_embed:
            embeddings_job_id = get_deterministic_job_id("get_keyword_embeddings", document_id)
            job_status = await get_job_status_safely(embeddings_job_id, redis)

            if job_status not in ["queued", "in_progress"]:

                async def calculate_embeddings() -> Any:
                    job = await enqueue_job_with_observability_meta(
                        redis,
                        "get_keyword_embeddings",
                        document_id,
                        force=force,
                        _queue_name=queue_name,
                        _job_id=embeddings_job_id,
                    )
                    if job:
                        return await wait_for_job_with_timeout(job, timeout=300, default_value={"status": "timeout"})
                    return {"status": "already_queued"}

                final_tasks.append(calculate_embeddings())

        # 9.2: get keyword intents if needed
        should_get_intents = True
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    stmt_ic = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id,
                        BriefKeyword.intent.is_(None),
                    )
                    result_ic = await session.execute(stmt_ic)
                    intent_count = result_ic.scalar_one()
                    should_get_intents = intent_count > 0

        if should_get_intents:
            intents_job_id = get_deterministic_job_id("get_keyword_intents", document_id)
            job_status = await get_job_status_safely(intents_job_id, redis)

            if job_status not in ["queued", "in_progress"]:

                async def get_intents():
                    job = await enqueue_job_with_observability_meta(
                        redis,
                        "get_keyword_intents",
                        document_id,
                        force=force,
                        _queue_name=queue_name,
                        _job_id=intents_job_id,
                    )
                    if job:
                        return await wait_for_job_with_timeout(job, timeout=300, default_value={"status": "timeout"})
                    return {"status": "already_queued"}

                final_tasks.append(get_intents())

        # Execute final tasks in parallel if any
        if final_tasks:
            final_results = await asyncio.gather(*final_tasks, return_exceptions=True)
            logger.info(f"Completed {len(final_tasks)} final tasks")

        # 8.1: Score keywords if needed
        should_score = True
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    stmt_sc = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id, BriefKeyword.score.isnot(None)
                    )
                    result_sc = await session.execute(stmt_sc)
                    scored_count = result_sc.scalar_one()
                    should_score = scored_count == 0

        if should_score:
            scoring_job_id = get_deterministic_job_id("score_keywords", document_id)
            job_status = await get_job_status_safely(scoring_job_id, redis)

            if job_status not in ["queued", "in_progress"]:
                job = await enqueue_job_with_observability_meta(
                    redis,
                    "score_keywords",
                    document_id,
                    force=force,
                    _queue_name=queue_name,
                    _job_id=scoring_job_id,
                )
                if job:
                    logger.info(f"Waiting for keyword scoring for document {document_id}")
                    try:
                        result = await wait_for_job_with_timeout(job, timeout=180, default_value={"status": "timeout"})
                        if result and isinstance(result, dict) and result.get("status") == "success":
                            logger.info(
                                f"Keyword scoring completed for document {document_id}"
                            )
                        else:
                            logger.warning(f"Keyword scoring task completed with result: {result}")
                    except Exception as e:
                        logger.error(f"Error waiting for keyword scoring job: {str(e)}")
                else:
                    logger.info(
                        f"Keyword scoring job already queued for document {document_id}"
                    )

            else:
                logger.info(f"Keyword scoring job already running with status: {job_status}")
        else:
            logger.info(
                f"Skipping keyword scoring for document {document_id} (already exists)"
            )

        # Update progress to 90%
        await update_task_status(
            redis=redis, task_key=task_key, status="running", progress=90, task_name="keyword_extraction"
        )

        # Update brief metadata
        try:
            # Use update_brief_metadata utility from task_helpers
            await update_brief_metadata(
                document_id,
                {
                    "keyword_extraction_completed_at": datetime.now(UTC).isoformat(),
                    "keyword_extraction_status": "completed",
                    "keyword_extraction_stats": {
                        "tracked_pages_processed": len(tracked_page_jobs),
                        "competitors_processed": len(competitor_jobs),
                        "total_jobs": len(all_jobs),
                    },
                    "keyword_embeddings_completed_at": datetime.now(UTC).isoformat(),
                    "semrush_data_completed_at": datetime.now(UTC).isoformat(),
                },
            )
        except Exception as e:
            logger.error(f"Error updating brief metadata: {str(e)}")

        # Update progress to 100%
        await update_task_status(
            redis=redis, task_key=task_key, status="completed", progress=100, task_name="keyword_extraction"
        )

        return {
            "status": "success",
            "keywords_processed": len(all_jobs),
            "tracked_pages_processed": len(tracked_page_jobs),
            "competitors_processed": len(competitor_jobs),
        }
    except Exception as e:
        error_msg = f"Error processing keyword extraction: {str(e)}"
        logger.error(error_msg)

        # Update status to error
        if redis:
            await update_task_status(redis=redis, task_key=task_key, status="failed", error=error_msg)

        # Check if it's a retryable error
        if (
            hasattr(e, "defer")
            or "Retry" in str(type(e))
            or any(term in str(e).lower() for term in ["rate", "timeout", "limit", "capacity"])
        ):
            raise Retry(defer=RETRY_DELAY)

        return {"status": "error", "message": error_msg}


# Main entry point used by legacy code
@observe(
    name="extract_keywords",
    as_type="span",
    capture_input=False,
    capture_output=False
)
async def extract_keywords(ctx: Mapping[str, Any], document_id: int, force: bool = False, **kwargs: Any) -> dict[str, Any]:
    """Legacy entry point that now redirects to the graph-based implementation.

    This function has been replaced by process_keyword_extraction_for_graph and should not be
    used directly in new code. It's maintained for backward compatibility.

    Args:
        ctx: Worker context
        document_id: Document ID (formerly brief_id)
        force: If True, will force reprocessing of all steps even if data already exists
        **kwargs: Additional keyword arguments, including _ctx which may be passed by ARQ

    Returns:
        dict: Result of keyword extraction
    """
    logger.info(
        f"Legacy extract_keywords function called for document {document_id}, delegating to graph-based implementation with force={force}"
    )

    # Delegate to the graph-based implementation
    redis = ctx["redis"]
    return await process_keyword_extraction_for_graph(redis, document_id, force=force)
