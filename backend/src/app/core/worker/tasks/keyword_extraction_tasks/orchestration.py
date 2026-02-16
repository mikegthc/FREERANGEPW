"""Keyword orchestration functions.

This module contains functions that orchestrate keyword-related operations, including populating keyword data and adding
manual keywords.
"""

import hashlib
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from arq.connections import ArqRedis
from langfuse import observe
from loguru import logger
from sqlalchemy import select, update
from sqlalchemy.orm import aliased

from src.app.core.protocols.document import HasLanguage
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.utils.redis_helpers import update_task_status
from src.app.core.worker.constants import queue_name
from src.app.core.worker.utils import (
    enqueue_job_with_observability_meta,
    get_batch_job_results,
    get_deterministic_job_id,
    get_job_status_safely,
    wait_for_job_with_timeout,
)
from src.app.models.seo import BriefKeyword, Document, Keyword

from .storage import store_keywords_in_database


@observe(
    name="populate_keyword_data",
    as_type="span",
    capture_input=False,
    capture_output=False
)
async def populate_keyword_data(
    ctx: Mapping[str, Any], document_id: int, brief_keyword_ids: list[int]
) -> dict[str, Any]:
    """Populate keyword data for a brief with given keywords.

    Args:
        ctx: ARQ worker context
        document_id: ID of the document
        keyword_ids: List of keyword IDs to process

    Returns:
        dict with status and message
    """
    logger.info(
        f"Getting keyword data for document {document_id} for brief keywords {brief_keyword_ids}"
    )
    try:
        redis = ctx.get("redis")
        assert isinstance(redis, ArqRedis), "Redis connection not found in context"
        keyword_list_hash = hashlib.md5(
            (str(document_id) + str(brief_keyword_ids)).encode()
        ).hexdigest()
        task_key = (
            f"task:document_{document_id}:populate_keyword_data:{keyword_list_hash}"
        )
        if redis:
            await update_task_status(
                redis=redis, task_key=task_key, status="running", progress=0, task_name="populate_keyword_data"
            )

        async with optimized_transaction_pattern() as session:
            document = await session.get(Document, document_id)
            if not document:
                raise ValueError(f"Document {document_id} not found")

            data_jobs = []
            semrush_data_job_id = get_deterministic_job_id(
                "get_keyword_data_from_semrush",
                document_id,
                f"manual_addition_{keyword_list_hash}",
            )
            job_status = await get_job_status_safely(semrush_data_job_id, redis)

            if job_status not in ["queued", "in_progress"]:
                logger.info(f"Enqueuing SEMrush data job for document {document_id}")
                job = await enqueue_job_with_observability_meta(
                    redis,
                    "get_keyword_data_from_semrush",
                    document_id,
                    force=True,
                    keyword_ids=brief_keyword_ids,
                    is_brief_keyword=True,
                    _queue_name=queue_name,
                    _job_id=semrush_data_job_id,
                )

                if job:
                    data_jobs.append(job)
                else:
                    logger.info(
                        f"manual SEMrush data job already queued for document {document_id}"
                    )
            else:
                logger.info(f"manual SEMrush data job already running with status: {job_status}")

            intent_job_id = get_deterministic_job_id(
                "get_keyword_intents",
                document_id,
                f"manual_addition_{keyword_list_hash}",
            )
            job_status = await get_job_status_safely(intent_job_id, redis)

            if job_status not in ["queued", "in_progress"]:
                logger.info(f"Enqueuing intent job for document {document_id}")
                job = await enqueue_job_with_observability_meta(
                    redis,
                    "get_keyword_intents",
                    document_id,
                    force=True,
                    keyword_ids=brief_keyword_ids,
                    is_brief_keyword=True,
                    _queue_name=queue_name,
                    _job_id=intent_job_id,
                )

                if job:
                    data_jobs.append(job)
                else:
                    logger.info(
                        f"manual intent job already queued for document {document_id}"
                    )
            else:
                logger.info(f"manual intent job already running with status: {job_status}")

            embedding_job_id = get_deterministic_job_id(
                "get_keyword_embeddings",
                document_id,
                f"manual_addition_{keyword_list_hash}",
            )
            job_status = await get_job_status_safely(embedding_job_id, redis)

            if job_status not in ["queued", "in_progress"]:
                logger.info(f"Enqueuing embedding job for document {document_id}")
                job = await enqueue_job_with_observability_meta(
                    redis,
                    "get_keyword_embeddings",
                    document_id,
                    force=True,
                    keyword_ids=brief_keyword_ids,
                    is_brief_keyword=True,
                    _queue_name=queue_name,
                    _job_id=embedding_job_id,
                )

                if job:
                    data_jobs.append(job)
                else:
                    logger.info(
                        f"manual embedding job already queued for document {document_id}"
                    )
            else:
                logger.info(f"manual embedding job already running with status: {job_status}")

            competitor_usage_count_job_id = get_deterministic_job_id(
                "calculate_competitor_usage_and_gap",
                document_id,
                f"manual_addition_{keyword_list_hash}",
            )
            job_status = await get_job_status_safely(competitor_usage_count_job_id, redis)

            if job_status not in ["queued", "in_progress"]:
                logger.info(
                    f"Enqueuing competitor usage count job for document {document_id}"
                )
                job = await enqueue_job_with_observability_meta(
                    redis,
                    "calculate_competitor_usage_and_gap",
                    document_id,
                    force=True,
                    _queue_name=queue_name,
                    _job_id=competitor_usage_count_job_id,
                )

                if job:
                    data_jobs.append(job)
                else:
                    logger.info(
                        f"manual competitor usage count job already queued for document {document_id}"
                    )
            else:
                logger.info(f"manual competitor usage count job already running with status: {job_status}")

            if data_jobs:
                try:
                    batch_results = await get_batch_job_results(
                        jobs=data_jobs,
                        batch_size=5,
                        timeout_per_batch=300,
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
                    logger.error(f"Error waiting for manual data jobs: {str(e)}")

            try:
                scoring_job_id = get_deterministic_job_id(
                    "score_keywords",
                    document_id,
                    f"manual_addition_{keyword_list_hash}",
                )
                job_status = await get_job_status_safely(scoring_job_id, redis)

                if job_status not in ["queued", "in_progress"]:
                    job = await enqueue_job_with_observability_meta(
                        redis,
                        "score_keywords",
                        document_id,
                        force=True,
                        _queue_name=queue_name,
                        _job_id=scoring_job_id,
                    )
                    if job:
                        logger.info(f"Waiting for keyword scoring for document {document_id}")
                        try:
                            result = await wait_for_job_with_timeout(
                                job, timeout=180, default_value={"status": "timeout"}
                            )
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
            except Exception as e:
                logger.error(f"Error waiting for keyword scoring job: {str(e)}")
        async with optimized_transaction_pattern() as session:
            async with session.begin():
                # Update added keywords status to completed
                stmt_uk = (
                    update(BriefKeyword)
                    .where(
                        BriefKeyword.document_id == document_id,
                        BriefKeyword.id.in_(brief_keyword_ids),
                        BriefKeyword.status != "completed",
                    )
                    .values(status="completed", updated_at=datetime.now(UTC))
                )
                result_uk = await session.execute(stmt_uk)
                logger.info(
                    f"Updated {result_uk.rowcount} manually added keywords to completed status"
                )
        logger.info(f"Successfully populated added keywords for document {document_id}")
        return {"status": "success"}

    except Exception as e:
        error_msg = f"Error populating added keywords: {str(e)}"
        logger.error(error_msg)
        return {"status": "error", "message": error_msg}


async def add_manual_keywords_for_focus_keyword(
    document_id: int,
    focus_keyword_text: str,
) -> None:
    """Add manually added keywords to the given document based on other documents that have the same primary focus
    keyword.

    Rules:
    - Do NOT take keywords from this document itself.
    - If the same keyword appears in multiple BriefKeyword rows across those
      documents, only use the latest one (by BriefKeyword.id).
    """
    from sqlalchemy import func

    logger.info(
        f"Adding previously manually added keywords for focus keyword '{focus_keyword_text}' to document {document_id}",
    )

    async with optimized_transaction_pattern() as session:
        # 1) Load document and ensure it has a language
        document = await session.get(Document, document_id)
        if not document or not isinstance(document, HasLanguage):
            raise ValueError(
                f"Document with id {document_id} not found or has no language"
            )

        BK = BriefKeyword
        KW = Keyword

        # 2) Build an EXISTS condition that checks whether the document
        #     of a given BriefKeyword has the focus keyword as primary.
        bk_focus = aliased(BriefKeyword, name="bk_focus")
        kw_focus = aliased(Keyword, name="kw_focus")

        focus_exists = (
            select(1)
            .select_from(bk_focus)
            .join(kw_focus, bk_focus.keyword_id == kw_focus.id)
            .where(
                bk_focus.document_id == BK.document_id,
                bk_focus.is_primary.is_(True),
                kw_focus.keyword_text == focus_keyword_text,
            )
            .correlate(BK)
            .exists()
        )

        # 3) Subquery:
        #    - Take all manual_addition BriefKeywords from *other* documents
        #      (document_id != current one)
        #    - Only from documents that have the primary focus keyword
        #    - Use row_number() over keyword_text ordered by BK.id desc
        #      so rn = 1 is the "latest" row for that keyword.
        subq = (
            select(
                KW.keyword_text,
                func.row_number()
                .over(
                    partition_by=KW.keyword_text,
                    order_by=BK.id.desc(),
                )
                .label("rn"),
            )
            .select_from(BK)
            .join(KW, BK.keyword_id == KW.id)
            .where(
                BK.source == "manual_addition",
                BK.document_id != document_id,  # never pull from the current document
                focus_exists,  # only docs with the same primary focus keyword
            )
        ).subquery()

        # 4) Take only the latest keyword_text per keyword (rn == 1)
        stmt = select(subq.c.keyword_text).where(subq.c.rn == 1)
        result = await session.execute(stmt)
        manual_keywords = result.scalars().all()

        if not manual_keywords:
            logger.info(
                f"No manually added keywords found for focus keyword '{focus_keyword_text}' (other documents only)",
            )
            return

        # 5) Insert these keywords into the current document
        await store_keywords_in_database(
            keywords=list(manual_keywords),
            document_id=document_id,
            snapshot_id=None,
            source="manual_addition",
            language=document.language.value.lower() if document.language else "de",
        )

        logger.info(
            f"Successfully added {len(manual_keywords)} manually added keywords for focus keyword '{focus_keyword_text}' to document {document_id}",
        )
