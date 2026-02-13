"""Snapshot processing functions.

This module contains functions for processing keyword extraction from various snapshot types.
"""

from collections.abc import MutableMapping
from typing import Any

from arq.worker import Retry
from langfuse import observe
from loguru import logger
from sqlalchemy import exists, select

from src.app.core.protocols.document import HasLanguage
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.utils.redis_helpers import is_valid_key_type, safe_hgetall, update_task_status
from src.app.core.worker.utils import batch_insert_keywords
from src.app.models.seo import BriefKeyword, Document, PageSnapshot, SnapshotHeading
from src.app.models.serp import CompetitorHeading, CompetitorSnapshot, CompetitorSnapshotKeyword, SerpEntry, SerpQuery

from .core import extract_keywords_from_content
from .storage import store_keywords_in_database


@observe(
    name="extract_keywords_from_snapshot",
    as_type="span",
    capture_input=False,
    capture_output=False
)
async def extract_keywords_from_snapshot(
    ctx: dict[str, Any],
    snapshot_id: int,
    document_id: int,
    source: str = "tracked_page",
    force: bool = False,
) -> str:
    """Extract keywords from a snapshot with optimized progress tracking.

    Args:
        ctx: Worker context
        snapshot_id: ID of the snapshot
        document_id: ID of the document (formerly brief_id)
        source: Source of the keywords ('tracked_page' or 'competitor')
        force: If True, will force reprocessing even if keywords already exist

    Returns:
        str: Result message
    """
    log = logger.bind(snapshot_id=snapshot_id, document_id=document_id, source=source)
    log.info("Starting keyword extraction")

    # Create Redis client and task key for status tracking
    redis = ctx.get("redis")
    task_key = f"task:snapshot_{snapshot_id}:keyword_extraction"

    # Process with proper progress tracking
    try:
        # Initialize task status if Redis is available
        if redis:
            # Check if task already completed
            is_valid = await is_valid_key_type(redis, task_key, "hash")
            if is_valid:
                task_data = await safe_hgetall(redis, task_key, {})
                if task_data.get("status") == "completed" and not force:
                    log.info(f"Task for snapshot {snapshot_id} already completed according to Redis")
                    return f"Task already completed for snapshot {snapshot_id}"
                elif task_data.get("status") == "running":
                    log.info(f"Task for snapshot {snapshot_id} already running according to Redis")

            # Initialize task status
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="running",
                progress=0,
                task_name="keyword_extraction",
                metadata={"document_id": str(document_id), "source": source},
            )

        # Process the snapshot with optimized transaction patterns
        async with optimized_transaction_pattern() as session:
            # Get the snapshot and document data
            document = None
            snapshot: CompetitorSnapshot | PageSnapshot | None
            has_existing_keywords = False

            # Step 1: Query data with a short transaction
            async with session.begin():
                # Get the snapshot based on source
                if source == "competitor":
                    snapshot = await session.get(CompetitorSnapshot, snapshot_id)
                    if not snapshot:
                        raise ValueError(f"CompetitorSnapshot with id {snapshot_id} not found")
                    stmt_ch = select(CompetitorHeading).where(CompetitorHeading.competitor_snapshot_id == snapshot_id)
                    result_ch = await session.execute(stmt_ch)
                    headers_ch = result_ch.scalars().all()
                    content = "\n".join([header.text for header in headers_ch])
                    metadata = snapshot.page_metadata.get("metadata", {}) if snapshot.page_metadata else {}
                    if metadata:
                        title = metadata.get("title") or metadata.get("ogTitle") or metadata.get("og:title")
                        description = (
                            metadata.get("description")
                            or metadata.get("ogDescription")
                            or metadata.get("og:description")
                        )
                        content = f"{title}\n{description}\n{content}"
                else:
                    snapshot = await session.get(PageSnapshot, snapshot_id)
                    if not snapshot:
                        raise ValueError(f"PageSnapshot with id {snapshot_id} not found")
                    stmt_sh = select(SnapshotHeading).where(SnapshotHeading.snapshot_id == snapshot_id)
                    result_sh = await session.execute(stmt_sh)
                    headers_sh = result_sh.scalars().all()
                    content = "Headers:\n" + "\n".join(
                        [header.text for header in headers_sh]
                    )
                    metadata = snapshot.page_metadata.get("metadata", {})
                    if metadata:
                        title = metadata.get("title") or metadata.get("ogTitle") or metadata.get("og:title")
                        description = (
                            metadata.get("description")
                            or metadata.get("ogDescription")
                            or metadata.get("og:description")
                        )
                        content = f"{title}\n{description}\n{content}"

                # Check if keywords have already been extracted
                if (
                    snapshot.page_metadata and snapshot.page_metadata.get("keyword_extraction_timestamp")
                ) and not force:
                    # Check for existing keyword associations
                    if source == "competitor":
                        stmt = (
                            select(CompetitorSnapshotKeyword)
                            .where(CompetitorSnapshotKeyword.competitor_snapshot_id == snapshot_id)
                            .limit(1)
                        )
                    else:
                        stmt = (
                            select(BriefKeyword)
                            .where(BriefKeyword.document_id == document_id, BriefKeyword.source == source)
                            .limit(1)
                        )

                    result = await session.execute(stmt)
                    has_existing_keywords = result.scalar_one_or_none() is not None

                # Get the document
                document = await session.get(Document, document_id)
                if not document:
                    raise ValueError(f"Document with id {document_id} not found")

                if not isinstance(document, HasLanguage):
                    raise ValueError(
                        f"Document with id {document_id} does not have language requirement"
                    )

            # Update progress
            if redis:
                await update_task_status(
                    redis=redis, task_key=task_key, status="running", progress=20, task_name="keyword_extraction"
                )

            # Early return if already processed and not forced
            if has_existing_keywords and not force:
                log.info(f"Keywords already extracted for snapshot {snapshot_id}")

                # Update Redis status to completed
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="completed",
                        progress=100,
                        task_name="keyword_extraction",
                        result="Keywords already extracted",
                    )

                return f"Keywords already extracted for snapshot {snapshot_id}"

            # Check for content
            if not content:
                log.warning(f"No content found for snapshot {snapshot_id}")

                # Update Redis status to failed
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="failed",
                        progress=0,
                        task_name="keyword_extraction",
                        error="No content found",
                    )

                return "No content found"

            # Update progress
            if redis:
                await update_task_status(
                    redis=redis, task_key=task_key, status="running", progress=40, task_name="keyword_extraction"
                )

            # Step 2: Extract keywords outside of transaction
            # Extract keywords with AI
            try:
                keywords = await extract_keywords_from_content(
                    content=content,
                    focus_keyword=document.focus_keyword,
                    language=document.language.value,
                    worker_ctx=ctx,
                )

                # Update progress
                if redis:
                    await update_task_status(
                        redis=redis, task_key=task_key, status="running", progress=70, task_name="keyword_extraction"
                    )

            except Exception as e:
                log.error(f"Error extracting keywords: {str(e)}")

                # Update Redis status to failed
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="failed",
                        progress=0,
                        task_name="keyword_extraction",
                        error=f"Error extracting keywords: {str(e)}",
                    )

                # Check if it's a retry exception
                if hasattr(e, "defer") or "Retry" in str(type(e)):
                    log.info(f"Retrying keyword extraction for snapshot {snapshot_id}")
                    raise

                return f"Error extracting keywords: {str(e)}"

            # Step 3: Store keywords in database
            try:
                processed_keywords = await store_keywords_in_database(
                    keywords=keywords,
                    document_id=document_id,
                    snapshot_id=snapshot_id,
                    source=source,
                    language=document.language.value.lower(),
                )

                # Update progress
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="completed",
                        progress=100,
                        task_name="keyword_extraction",
                        result=f"Successfully extracted {processed_keywords} keywords",
                    )

                return f"Successfully extracted {processed_keywords} keywords from {source} snapshot {snapshot_id}"

            except Exception as e:
                log.error(f"Error storing keywords: {str(e)}")

                # Update Redis status to failed
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="failed",
                        progress=0,
                        task_name="keyword_extraction",
                        error=f"Error storing keywords: {str(e)}",
                    )

                return f"Error storing keywords: {str(e)}"

    except Retry:
        # This is a special case for retryable errors - pass through to let ARQ handle it
        log.warning(f"Retryable error for snapshot {snapshot_id}")

        # Update Redis status if available
        if redis:
            await update_task_status(
                redis=redis, task_key=task_key, status="retry", progress=30, error="Rate limit or timeout, retrying"
            )

        raise  # Re-raise Retry exception to let ARQ handle it properly

    except Exception as e:
        log.error(f"Unexpected error in keyword extraction: {str(e)}")

        # Update Redis status if available
        if redis:
            await update_task_status(redis=redis, task_key=task_key, status="failed", error=str(e))

        # Wrap in more informative exception
        raise Exception(f"Failed to extract keywords: {str(e)}")


async def extract_keywords_from_snippets(
    ctx: MutableMapping[str, Any], document_id: int, force: bool = False
) -> dict[str, Any]:
    """Extract keywords from SERP snippets with optimized progress tracking.

    Args:
        ctx: Worker context
        document_id: ID of the document
        force: If True, will force reprocessing even if keywords already exist

    Returns:
        str: Result message
    """
    logger.info(
        f"Extracting keywords from SERP snippets for document {document_id}, force={force}"
    )
    redis = ctx.get("redis")
    task_key = f"task:keyword_extraction_snippets_{document_id}"
    try:
        async with optimized_transaction_pattern() as session:
            document = None
            has_extracted_keywords = False

            # Step 1: Query data with a short transaction
            async with session.begin():
                document = await session.get(Document, document_id)
                if not document:
                    raise ValueError(f"Document with id {document_id} not found")

                if not isinstance(document, HasLanguage):
                    raise ValueError(
                        f"Document with id {document_id} does not support language requirement"
                    )

                stmt_bk = select(
                    exists().where(
                        BriefKeyword.document_id == document_id,
                        BriefKeyword.source == "snippets",
                        BriefKeyword.is_deleted.is_(False),
                    )
                )

                has_extracted_keywords = bool(await session.scalar(stmt_bk))

                stmt_se = (
                    select(SerpEntry.snippet, SerpEntry.title)
                    .join(SerpQuery)
                    .where(SerpQuery.document_id == document_id)
                )
                result_se = await session.execute(stmt_se)
                snippets = result_se.all()
                content = "\n".join("\n".join(part for part in snippet if part is not None) for snippet in snippets)

            # Extract keywords from the brief keywords
            if has_extracted_keywords and not force:
                logger.info(
                    f"Keywords already extracted from SERP snippets for document {document_id}, skipping"
                )
                return {"status": "skipped", "message": "snippet keywords already exist"}

            if not content:
                logger.warning(f"No snippet content found for document {document_id}")
                return {"status": "skipped", "message": "no snippet content found"}

            logger.info(
                f"Extracting keywords from SERP snippets for document {document_id}"
            )

            try:
                keywords = await extract_keywords_from_content(
                    content=content,
                    focus_keyword=document.focus_keyword,
                    language=document.language.value,
                    worker_ctx=ctx,
                )

                # Update progress
                logger.info(
                    f"Extracted {len(keywords)} keywords from SERP snippets for document {document_id}"
                )

            except Exception as e:
                # Check if it's a retry exception
                logger.error(f"Error extracting keywords: {str(e)}")
                if hasattr(e, "defer") or "Retry" in str(type(e)):
                    logger.info(
                        f"Retrying snippet keyword extraction for document {document_id}"
                    )
                    raise
                error_msg = f"Error extracting keywords from SERP snippets {e.__traceback__}: {str(e)}"
                return {"status": "error", "message": error_msg}

            # Step 3: Store keywords in database
            try:
                keywords_ids = await batch_insert_keywords(
                    db=session,
                    keywords=keywords,
                    document_id=document_id,
                    source="snippets",
                    language=document.language.value.lower(),
                )

                return {
                    "status": "success",
                    "message": f"Successfully extracted {len(keywords_ids)} keywords from SERP snippets for document {document_id}",
                }

            except Exception as e:
                logger.error(f"Error storing keywords: {str(e)}")
                return {"status": "error", "message": f"Error storing keywords: {str(e)}"}

    except Retry:
        # This is a special case for retryable errors - pass through to let ARQ handle it
        logger.warning(f"Retryable error for document {document_id}")

        raise  # Re-raise Retry exception to let ARQ handle it properly

    except Exception as e:
        logger.error(f"Unexpected error in keyword extraction: {str(e)}")
        raise Exception(f"Failed to extract keywords, line {e.__traceback__}: {str(e)}")
