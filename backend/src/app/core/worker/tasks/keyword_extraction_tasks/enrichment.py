"""Keyword enrichment functions.

This module contains functions for enriching keywords with data from various sources, including SEMrush, embeddings, and
intent classification.
"""

import asyncio
from collections.abc import Mapping, MutableMapping, Sequence
from datetime import UTC, datetime
from typing import Any, cast

from arq.connections import ArqRedis
from arq.worker import Retry
from langfuse import observe
from loguru import logger
from sqlalchemy import func, or_, select
from sqlalchemy.engine import Row
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.config import settings
from src.app.core.protocols.document import HasAnalysisMetadata, HasCountry, HasLanguage
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.utils.redis_helpers import update_task_status
from src.app.core.worker.constants import RETRY_DELAY
from src.app.models.seo import Brief, BriefKeyword, Document, Keyword
from src.app.services.ai_service import KeywordEmbeddingRequest, KeywordIntentRequest, KeywordIntentResponse
from src.app.services.google_ads_service import GoogleAdsService
from src.app.services.semrush_service import (
    SemrushKeywordDataRequest,
    SemrushKeywordRequest,
    build_keyword_batches_with_mapping,
)

from .ai_service import KeywordAIService


async def get_keywords_to_process(
    session: AsyncSession,
    document_id: int,
    keyword_ids: Sequence[int] | None = None,
    *,
    is_brief_keyword: bool = False,
    only_without_intent: bool = False,
    log_context: str | None = None,
) -> tuple[Document, Sequence[tuple[BriefKeyword, str]]]:
    """Fetch (BriefKeyword, Keyword.keyword_text) rows for a given brief.

    Arguments:
        session: Async SQLAlchemy session.
        document_id: ID of the document whose keywords will be fetched.
        keyword_ids: Optional list of IDs to filter by.
        is_brief_keyword: If True, `keyword_ids` are BriefKeyword.id values.
                          If False, `keyword_ids` are Keyword.id values.
        include_deleted: If True, does not filter out BriefKeyword.is_deleted == False.
        only_without_intent: If True, filters BriefKeyword.intent IS NULL.
        require_focus_keyword: If True, raises if brief.focus_keyword is missing.
        log_context: Optional label added to the info log line.

    Returns:
        (document, keywords) where:
          - document is the Document ORM instance
          - keywords is a list of tuples: (BriefKeyword, keyword_text)
    """
    async with session.begin():
        # 1) Document
        document = await session.get(Document, document_id)
        if not document:
            raise ValueError(f"Document {document_id} not found")

        # 2) Base query
        query = (
            select(BriefKeyword, Keyword.keyword_text)
            .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
            .where(BriefKeyword.document_id == document_id)
        )

        query = query.where(BriefKeyword.is_deleted.is_(False))

        if only_without_intent:
            query = query.where(BriefKeyword.intent.is_(None))

        # 3) Optional filtering by IDs
        if keyword_ids:
            if is_brief_keyword:
                query = query.where(BriefKeyword.id.in_(keyword_ids))
            else:
                query = query.where(BriefKeyword.keyword_id.in_(keyword_ids))

        # 4) Execute
        result = await session.execute(query)
        keywords_to_process = result.tuples().all()

        if log_context:
            logger.info(
                "Found {} keywords to process for {}",
                len(keywords_to_process),
                log_context,
            )

        return document, keywords_to_process


@observe(
    name="get_keyword_embeddings",
    as_type="span",
    capture_input=False,
    capture_output=False
)
async def get_keyword_embeddings(
    ctx: MutableMapping[str, Any],
    document_id: int,
    force: bool = False,
    keyword_ids: list[int] | None = None,
    is_brief_keyword: bool = True,
) -> dict[str, Any]:
    """Get keyword embeddings and calculate cosine similarity to focus keyword.

    This function:
    1. Gets embeddings for all keywords
    2. Gets embedding for focus keyword
    3. Calculates cosine similarity between each keyword and the focus keyword
    4. Updates the database with similarity scores

    Args:
        ctx: Worker context
        document_id: ID of the document
        force: If True, will recalculate embeddings even if they already exist
        keyword_ids: Optional list of keyword IDs to process (if None, all brief keywords)

    Returns:
        dict[str, Any]: Result information
    """
    logger.info(f"Getting keyword embeddings for document {document_id}, force={force}")

    # Initialize Redis for task status tracking
    redis = ctx.get("redis")
    task_key = f"task:document_{document_id}:embeddings"

    try:
        # Get AI service from context
        ai_service = KeywordAIService(worker_ctx=ctx)

        # Initialize task status
        if redis:
            await update_task_status(
                redis=redis, task_key=task_key, status="running", progress=0, task_name="embeddings"
            )

        # Skip if embeddings already exist and not forced
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    stmt_ec = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id, BriefKeyword.cosine_similarity.isnot(None)
                    )
                    result_ec = await session.execute(stmt_ec)
                    embedded_count = result_ec.scalar_one()

                    if embedded_count > 0:
                        logger.info(
                            f"Keywords already have embeddings for document {document_id}, skipping (use force=True to override)"
                        )

                        # Update task status to completed
                        if redis:
                            await update_task_status(
                                redis=redis,
                                task_key=task_key,
                                status="completed",
                                progress=100,
                                task_name="embeddings",
                                result="Keywords already have embeddings",
                            )

                        return {
                            "status": "skipped",
                            "message": f"Keywords already have embeddings for document {document_id}",
                        }

        # Use optimized transaction pattern
        async with optimized_transaction_pattern() as session:
            brief: Brief | None
            # Step 1: Query data with a short transaction
            brief, keywords_to_process = await get_keywords_to_process(
                session,
                document_id,
                keyword_ids=keyword_ids,
                is_brief_keyword=is_brief_keyword,  # ids are BriefKeyword.id
                log_context="embeddings",
            )

            if (focus_keyword := brief.focus_keyword) is None:
                raise ValueError(f"No focus keyword found for document {document_id}")

            # Get keywords to process
            query = (
                select(BriefKeyword, Keyword.keyword_text)
                .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                .where(BriefKeyword.document_id == document_id)
            )

            # Filter by keyword_ids if provided
            if keyword_ids:
                broad_query = query
                if is_brief_keyword:
                    query = broad_query.where(BriefKeyword.id.in_(keyword_ids))
                    result = await session.execute(query)
                    keywords_to_process = result.all()
                else:
                    query = broad_query.where(BriefKeyword.keyword_id.in_(keyword_ids))
                    result = await session.execute(query)
                    keywords_to_process = result.all()

            else:
                result = await session.execute(query)
                keywords_to_process = result.all()

            await session.commit()

            logger.info(
                f"Found {len(keywords_to_process)} keywords to process for embeddings"
            )

            # Update progress to 10%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=10,
                    task_name="embeddings",
                    metadata={"keyword_count": len(keywords_to_process)},
                )

            # Early return if no keywords to process
            if not keywords_to_process:
                logger.warning(f"No keywords found for document {document_id}")
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="completed",
                        progress=100,
                        task_name="embeddings",
                        result="No keywords found",
                    )
                return {"status": "warning", "message": "No keywords found"}

            # Step 2: Process embeddings
            # Extract keyword texts and create mapping
            keyword_texts = [kw_text for _, kw_text in keywords_to_process]
            keyword_map = {kw_text: brief_kw for brief_kw, kw_text in keywords_to_process}

            # Create embedding request
            request = KeywordEmbeddingRequest(keywords=keyword_texts, focus_keyword=focus_keyword)

            # Get embeddings and similarity scores
            logger.info(f"Getting embeddings for {len(keyword_texts)} keywords")
            response = await ai_service.get_keyword_embeddings(request)

            if response.error:
                error_msg = f"Error getting embeddings: {response.error}"
                logger.error(error_msg)
                if redis:
                    await update_task_status(redis=redis, task_key=task_key, status="failed", error=error_msg)
                return {"status": "error", "message": error_msg}

            # Update progress to 50%
            if redis:
                await update_task_status(
                    redis=redis, task_key=task_key, status="running", progress=50, task_name="embeddings"
                )

            # Step 3: Update keywords with similarity scores
            updated = 0

            # Process in smaller batches to avoid long transactions
            batch_size = 50
            similarity_scores = response.similarity_scores

            for i in range(0, len(keyword_texts), batch_size):
                batch_texts = keyword_texts[i : i + batch_size]
                batch_scores = similarity_scores[i : i + batch_size] if i < len(similarity_scores) else []

                if len(batch_scores) != len(batch_texts):
                    logger.warning(f"Score length mismatch: got {len(batch_scores)}, expected {len(batch_texts)}")
                    # Pad with zeros if needed
                    batch_scores.extend([0.0] * (len(batch_texts) - len(batch_scores)))

                try:
                    async with session.begin():
                        for idx, keyword_text in enumerate(batch_texts):
                            if idx >= len(batch_scores):
                                break

                            score = batch_scores[idx]
                            brief_keyword = keyword_map.get(keyword_text)

                            if brief_keyword is not None:
                                brief_keyword.cosine_similarity = float(score)
                                brief_keyword.updated_at = datetime.now(UTC)
                                session.add(brief_keyword)
                                updated += 1
                except Exception as batch_error:
                    logger.error(f"Error updating batch of embeddings: {str(batch_error)}")
                    # Continue with next batch instead of failing entire process

            # Update brief metadata
            async with session.begin():
                if (brief := await session.get(Brief, document_id)) is not None:
                    brief.analysis_metadata = {
                        **(brief.analysis_metadata or {}),
                        "embeddings_completed_at": datetime.now(UTC).isoformat(),
                        "embeddings_stats": {
                            "keywords_processed": len(keyword_texts),
                            "keywords_updated": updated,
                        },
                    }

            # Update progress to 100%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="completed",
                    progress=100,
                    task_name="embeddings",
                    metadata={"processed": len(keyword_texts), "updated": updated},
                )

            logger.info(
                f"Completed embeddings for document {document_id}: {updated}/{len(keyword_texts)} keywords updated"
            )
            return {"status": "success", "keywords_processed": len(keyword_texts), "keywords_updated": updated}

    except Exception as e:
        error_msg = f"Error processing keyword embeddings: {str(e)}"
        logger.error(error_msg)

        # Update status to error if Redis is available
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


@observe(
    name="get_keyword_data_from_semrush",
    as_type="span",
    capture_input=False,
    capture_output=False
)
async def get_keyword_data_from_semrush(
    ctx: Mapping[str, Any],
    document_id: int,
    force: bool = False,
    keyword_ids: list[int] | None = None,
    is_brief_keyword: bool = False,
) -> dict[str, Any]:
    """Get keyword data from SEMrush API for difficulty and volume.

    This function enriches keywords with SEMrush data including:
    - Search volume
    - Keyword difficulty
    - CPC
    - Competition

    Args:
        ctx: Worker context
        document_id: ID of the document
        force: If True, will recalculate data even if it already exists
        keyword_ids: Optional list of keyword IDs to process (if None, all brief keywords)

    Returns:
        dict[str, Any]: Result information
    """
    logger.info(
        f"Getting keyword data from SEMrush for document {document_id}, force={force}"
    )

    # Initialize Redis for task status tracking
    redis = ctx.get("redis")
    assert isinstance(redis, ArqRedis), "Redis instance is not available in the context"
    task_key = f"task:document_{document_id}:semrush_data"

    try:
        # Get SEMrush service with circuit breaker from context
        semrush_service = ctx.get("semrush_service")
        if not semrush_service:
            logger.error("SEMrush service not available in worker context")
            return {"status": "error", "message": "SEMrush service not available"}

        # Initialize task status
        if redis:
            await update_task_status(
                redis=redis, task_key=task_key, status="running", progress=0, task_name="semrush_data"
            )

        # Skip if data already exists and not forced
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    # Check BriefKeyword table specifically for volume and kd
                    stmt_bkc = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id,
                        or_(BriefKeyword.volume.is_(None), BriefKeyword.kd.is_(None)),
                    )
                    result_bkc = await session.execute(stmt_bkc)
                    missing_brief_keyword_count = result_bkc.scalar_one()

                    # Check Keyword table as a fallback
                    stmt_kc = (
                        select(func.count(Keyword.id))
                        .join(BriefKeyword)
                        .where(
                            BriefKeyword.document_id == document_id,
                            or_(Keyword.volume.is_(None), Keyword.kd.is_(None)),
                        )
                    )
                    result_kc = await session.execute(stmt_kc)
                    missing_keyword_count = result_kc.scalar_one()

                    logger.info(
                        f"Document {document_id} has {missing_brief_keyword_count} BriefKeywords and {missing_keyword_count} Keywords without existing SEMrush data"
                    )

                    if missing_brief_keyword_count == 0 and missing_keyword_count == 0:
                        logger.info(
                            f"Keywords already have SEMrush data for document {document_id}, skipping (use force=True to override)"
                        )

                        # Update task status to completed
                        if redis:
                            await update_task_status(
                                redis=redis,
                                task_key=task_key,
                                status="completed",
                                progress=100,
                                task_name="semrush_data",
                                result="Keywords already have SEMrush data",
                            )

                        return {
                            "status": "skipped",
                            "message": f"Keywords already have SEMrush data for document {document_id}",
                        }
        else:
            logger.info(
                f"Force=True provided, will update SEMrush data even if it already exists for document {document_id}"
            )

        # Use optimized transaction pattern to reduce lock time
        async with optimized_transaction_pattern() as session:
            # Step 1: Query data with a short transaction
            document: Document | None
            document, keywords_to_process = await get_keywords_to_process(
                session,
                document_id,
                keyword_ids,
                is_brief_keyword=True,
                log_context="SEMrush data",
            )
            document = None
            keywords_to_process = []

            async with session.begin():
                # Get the document
                document = await session.get(Document, document_id)
                if not document:
                    raise ValueError(f"Document {document_id} not found")

                if not isinstance(document, HasCountry):
                    raise ValueError(
                        f"Document {document_id} does not have country requirement"
                    )

                # Get keywords to process
                query = (
                    select(BriefKeyword, Keyword.keyword_text)
                    .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                    .where(BriefKeyword.document_id == document_id, BriefKeyword.is_deleted == False)
                )

                # Filter by keyword_ids if provided
                if keyword_ids:
                    broad_query = query
                    if is_brief_keyword:
                        query = broad_query.where(BriefKeyword.id.in_(keyword_ids))
                        result = await session.execute(query)
                        keywords_to_process = result.all()
                    else:
                        query = broad_query.where(
                            BriefKeyword.keyword_id.in_(keyword_ids)
                        )
                        result = await session.execute(query)
                        keywords_to_process = result.all()
                else:
                    result = await session.execute(query)
                    keywords_to_process = result.all()

                logger.info(f"Found {len(keywords_to_process)} keywords to process for SEMrush data")

            # Update progress to 10%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=10,
                    task_name="semrush_data",
                    metadata={"keyword_count": len(keywords_to_process)},
                )

            # Early return if no keywords to process
            if not keywords_to_process:
                logger.warning(f"No keywords found for document {document_id}")
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="completed",
                        progress=100,
                        task_name="semrush_data",
                        result="No keywords found",
                    )
                return {"status": "warning", "message": "No keywords found"}

            # Process keywords in batches
            batch_size = settings.SEMRUSH_DATA_BATCH_SIZE if hasattr(settings, "SEMRUSH_DATA_BATCH_SIZE") else 50
            total_keywords = len(keywords_to_process)
            processed = 0
            successful = 0

            # Prepare keyword texts for API
            batches = build_keyword_batches_with_mapping(
                keywords_to_process=keywords_to_process,
                max_batch_size=batch_size,
                max_encoded_len=3500,  # 3500
            )

            total_keywords = len(keywords_to_process)
            processed = 0
            successful = 0

            # Update progress to 20%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=20,
                    task_name="semrush_data",
                    metadata={"batch_count": len(batches)},
                )

            # Process each batch with SEMrush API
            for batch_index, batch in enumerate(batches):
                try:
                    # Create request for this batch
                    request = SemrushKeywordDataRequest(
                        keywords=batch["keywords"],
                        database=document.country.value.lower(),
                    )

                    # Make API call with circuit breaker
                    logger.info(
                        f"Calling SEMrush API for batch {batch_index + 1}/{len(batches)} ({len(batch['keywords'])} keywords)"
                    )
                    response = await semrush_service.get_keyword_data(request)

                    if response.error:
                        logger.error(f"SEMrush API error for batch {batch_index + 1}: {response.error}")
                        continue

                    if not response.data:
                        logger.warning(f"No data returned from SEMrush for batch {batch_index + 1}")
                        continue

                    # Log response data sample for debugging
                    sample_data = response.data[:2] if response.data and len(response.data) > 0 else []
                    logger.debug(f"SEMrush API response sample: {sample_data}")

                    # Update keywords with SEMrush data in a new transaction
                    batch_updates = 0
                    async with session.begin():
                        for keyword_data in response.data:
                            keyword_text = keyword_data.get("keyword")
                            if not keyword_text:
                                logger.warning(f"Missing keyword text in SEMrush response: {keyword_data}")
                                continue

                            # Get all brief_keywords that match this keyword text
                            brief_keywords = batch["mapping"].get(keyword_text, [])
                            if not brief_keywords:
                                logger.warning(f"No brief_keywords found for keyword text '{keyword_text}'")
                                continue

                            # Parse numeric values with error handling
                            volume = keyword_data.get("volume", None)
                            if isinstance(volume, str):
                                if volume == "0-10":
                                    volume = 5  # Use average for range
                                else:
                                    try:
                                        volume = int(volume.replace(",", ""))
                                    except (ValueError, AttributeError):
                                        logger.warning(f"Invalid volume format: {volume}")
                                        volume = None
                            elif isinstance(volume, (int, float)):
                                # Already a number, use as is
                                volume = int(volume)
                            else:
                                logger.warning(f"Unexpected volume type: {type(volume).__name__}, value: {volume}")
                                volume = None

                            kd = keyword_data.get("kd", None)
                            if isinstance(kd, str):
                                try:
                                    kd = float(kd.replace("%", ""))
                                except (ValueError, AttributeError):
                                    logger.warning(f"Invalid KD format: {kd}")
                                    kd = None
                            elif isinstance(kd, (int, float)):
                                # Already a number, use as is
                                kd = float(kd)
                            elif kd is None:
                                ...
                            else:
                                logger.warning(f"Unexpected KD type: {type(kd).__name__}, value: {kd}")
                                kd = None

                            intents: str | None = keyword_data.get("intents", None) or None
                            if intents is not None:
                                # Semrush to internal
                                intent_map = {
                                    "0": "2",  # Commercial
                                    "2": "1",  # Informational
                                    "1": "0",  # Navigational
                                    "3": "3",  # Transactional"
                                }
                                intents = "".join(intent_map.get(ch, ch) for ch in intents)

                            # Debug logging
                            logger.debug(
                                f"Parsed values for '{keyword_text}': volume={volume}, kd={kd}, intents={intents}"
                            )

                            # Update each matching brief_keyword
                            for brief_keyword in brief_keywords:
                                # Track original values for logging
                                original_bk_volume = brief_keyword.volume
                                original_bk_kd = brief_keyword.kd
                                original_bk_intent = brief_keyword.intent

                                # Update the brief_keyword
                                brief_keyword.volume = volume
                                brief_keyword.kd = kd
                                brief_keyword.intent = intents or original_bk_intent

                                # Debug info about the update
                                logger.debug(
                                    f"Updating BriefKeyword {brief_keyword.id}: volume {original_bk_volume} -> {volume}, kd {original_bk_kd} -> {kd}, intents {original_bk_intent} -> {brief_keyword.intent}"
                                )

                                try:
                                    # Also update the global Keyword table record
                                    keyword_id = brief_keyword.keyword_id
                                    keyword = await session.get(Keyword, keyword_id)
                                    if keyword:
                                        original_k_volume = keyword.volume
                                        original_k_kd = keyword.kd
                                        original_k_intent = keyword.intent

                                        keyword.volume = volume
                                        keyword.kd = kd
                                        keyword.intent = intents or original_k_intent
                                        session.add(keyword)

                                        logger.debug(
                                            f"Updated Keyword record {keyword_id}: volume {original_k_volume} -> {volume}, kd {original_k_kd} -> {kd}, intents {original_k_intent} -> {keyword.intent}"
                                        )
                                    else:
                                        logger.warning(f"Keyword {keyword_id} not found when updating SEMrush data")
                                except Exception as keyword_err:
                                    logger.error(f"Error updating Keyword record: {str(keyword_err)}")

                                # Add any additional fields if present in the response
                                if "cpc" in keyword_data:
                                    try:
                                        brief_keyword.cpc = float(keyword_data.get("cpc", "0").replace("$", ""))
                                    except (ValueError, AttributeError):
                                        brief_keyword.cpc = 0

                                if "competition" in keyword_data:
                                    try:
                                        brief_keyword.competition = float(keyword_data.get("competition", "0"))
                                    except (ValueError, AttributeError):
                                        brief_keyword.competition = 0

                                brief_keyword.updated_at = datetime.now(UTC)
                                session.add(brief_keyword)
                                batch_updates += 1

                    # Log explicit confirmation of the batch updates
                    logger.info(f"Successfully updated {batch_updates} keywords in batch {batch_index + 1}")
                    successful += batch_updates

                    # Update processed count and progress
                    processed += len(batch["keywords"])
                    progress = min(20 + (70 * processed // total_keywords), 90)

                    if redis:
                        await update_task_status(
                            redis=redis,
                            task_key=task_key,
                            status="running",
                            progress=progress,
                            task_name="semrush_data",
                            metadata={"processed": processed, "total": total_keywords, "successful": successful},
                        )

                    # Add delay between batches to avoid rate limits
                    if batch_index < len(batches) - 1:
                        await asyncio.sleep(1)
                    else:
                        # Add a longer delay before processing the last batch (often smaller)
                        logger.info(
                            f"Adding extra delay before processing final batch of {len(batch['keywords'])} keywords"
                        )
                        await asyncio.sleep(2)

                except Exception as batch_error:
                    error_msg = str(batch_error)
                    logger.error(f"Error processing batch {batch_index + 1}: {error_msg}")

                    # Check for specific error types that might be more actionable
                    if "rate limit" in error_msg.lower() or "quota" in error_msg.lower():
                        logger.warning("SEMrush API rate limit or quota exceeded. Adding extra delay and continuing.")
                        await asyncio.sleep(3)  # Add longer delay for rate limits
                    elif "timeout" in error_msg.lower():
                        logger.warning("SEMrush API timeout. Adding extra delay and continuing.")
                        await asyncio.sleep(2)  # Add delay for timeouts

                    # Continue with next batch instead of failing entire process

            # Verify updates were successful by querying the database
            async with session.begin():
                # Check BriefKeyword table
                stmt_bkc = select(func.count(BriefKeyword.id)).where(
                    BriefKeyword.document_id == document_id, BriefKeyword.volume.isnot(None), BriefKeyword.kd.isnot(None)
                )
                result_bkc = await session.execute(stmt_bkc)
                final_brief_keyword_count = result_bkc.scalar_one()

                # Check Keyword table
                stmt_kc = (
                    select(func.count(Keyword.id))
                    .join(BriefKeyword)
                    .where(BriefKeyword.document_id == document_id, Keyword.volume.isnot(None), Keyword.kd.isnot(None))
                )
                result_kc = await session.execute(stmt_kc)
                final_keyword_count = result_kc.scalar_one()

                logger.info(
                    f"Final counts: {final_brief_keyword_count} BriefKeywords and {final_keyword_count} Keywords have SEMrush data"
                )

                # Update document metadata with completion status
                document = await session.get(Document, document_id)
                if document and isinstance(document, HasAnalysisMetadata):
                    document.analysis_metadata = {
                        **(document.analysis_metadata or {}),
                        "semrush_data_completed_at": datetime.now(UTC).isoformat(),
                        "semrush_data_stats": {
                            "total_keywords": total_keywords,
                            "processed": processed,
                            "successful": successful,
                            "final_brief_keyword_count": final_brief_keyword_count,
                            "final_keyword_count": final_keyword_count,
                        },
                    }

            # Update progress to 100%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="completed",
                    progress=100,
                    task_name="semrush_data",
                    metadata={
                        "processed": processed,
                        "total": total_keywords,
                        "successful": successful,
                        "final_brief_keyword_count": final_brief_keyword_count,
                        "final_keyword_count": final_keyword_count,
                    },
                )

            logger.info(
                f"Completed SEMrush data enrichment for document {document_id}: {successful}/{total_keywords} keywords updated"
            )
            return {
                "status": "success",
                "keywords_processed": processed,
                "keywords_updated": successful,
                "brief_keywords_with_data": final_brief_keyword_count,
                "keywords_with_data": final_keyword_count,
            }

    except Retry:
        # For Retry exceptions, update status and re-raise
        if redis:
            await update_task_status(
                redis=redis, task_key=task_key, status="retry", error="Rate limit or timeout, retrying"
            )
        raise

    except Exception as e:
        error_msg = f"Error getting keyword data from SEMrush: {str(e)}"
        logger.error(error_msg)

        # Update status to error if Redis is available
        if redis:
            await update_task_status(redis=redis, task_key=task_key, status="failed", error=error_msg)

        # Check if it's a retryable error
        if any(term in str(e).lower() for term in ["rate", "timeout", "limit", "capacity"]):
            raise Retry(defer=RETRY_DELAY)

        return {"status": "error", "message": error_msg}


@observe(
    name="get_keyword_data_from_google_ads",
    as_type="span",
    capture_input=False,
    capture_output=False
)
async def get_keyword_data_from_google_ads(
    ctx: Mapping[str, Any],
    document_id: int,
    force: bool = False,
    keyword_ids: list[int] | None = None,
    is_brief_keyword: bool = True,
) -> dict[str, Any]:
    """Get keyword data from Google Ads API for volume.

    This function enriches keywords with Google Ads data including:
    - Search volume

    Args:
        ctx: Worker context
        document_id: ID of the document
        force: If True, will recalculate data even if it already exists
        keyword_ids: Optional list of keyword IDs to process (if None, all brief keywords)

    Returns:
        dict[str, Any]: Result information
    """
    logger.info(
        f"Getting keyword data from Google Ads for document {document_id}, force={force}"
    )

    # Initialize Redis for task status tracking
    redis = ctx.get("redis")
    assert isinstance(redis, ArqRedis), "Redis instance is not available in the context"
    task_key = f"task:document_{document_id}:google_ads_data"

    try:
        # Get Google Ads service with circuit breaker from context
        google_ads_service: GoogleAdsService | None = ctx.get("google_ads_service")
        if not google_ads_service:
            logger.error("Google Ads service not available in worker context")
            return {"status": "error", "message": "Google Ads service not available"}

        # Initialize task status
        if redis:
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="running",
                progress=0,
                task_name="google_ads_data",
            )

        # Skip if data already exists and not forced
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    # Check BriefKeyword table specifically for volume
                    stmt_bkc = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id,
                        or_(BriefKeyword.volume.isnot(None)),
                    )
                    result_bkc = await session.execute(stmt_bkc)
                    brief_keyword_count = result_bkc.scalar_one()

                    # Check Keyword table as a fallback
                    stmt_kc = (
                        select(func.count(Keyword.id))
                        .join(BriefKeyword)
                        .where(
                            BriefKeyword.document_id == document_id,
                            or_(Keyword.volume.isnot(None)),
                        )
                    )
                    result_kc = await session.execute(stmt_kc)
                    keyword_count = result_kc.scalar_one()

                    logger.info(
                        f"Document {document_id} has {brief_keyword_count} BriefKeywords and {keyword_count} Keywords with existing Google Ads data"
                    )

                    if brief_keyword_count > 0 and keyword_count > 0:
                        logger.info(
                            f"Keywords already have Google Ads data for document {document_id}, skipping (use force=True to override)"
                        )

                        # Update task status to completed
                        if redis:
                            await update_task_status(
                                redis=redis,
                                task_key=task_key,
                                status="completed",
                                progress=100,
                                task_name="google_ads_data",
                                result="Keywords already have Google Ads data",
                            )

                        return {
                            "status": "skipped",
                            "message": f"Keywords already have Google Ads data for document {document_id}",
                        }
        else:
            logger.info(
                f"Force=True provided, will update Google Ads data even if it already exists for document {document_id}"
            )

        # Use optimized transaction pattern to reduce lock time
        async with optimized_transaction_pattern() as session:
            # Step 1: Query data with a short transaction
            document: Document | None
            document, keywords_to_process = await get_keywords_to_process(
                session,
                document_id,
                keyword_ids,
                is_brief_keyword=is_brief_keyword,
                log_context="Google Ads data",
            )

            # Update progress to 10%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=10,
                    task_name="google_ads_data",
                    metadata={"keyword_count": len(keywords_to_process)},
                )

            # Early return if no keywords to process
            if not keywords_to_process:
                logger.warning(f"No keywords found for document {document_id}")
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="completed",
                        progress=100,
                        task_name="google_ads_data",
                        result="No keywords found",
                    )
                return {"status": "warning", "message": "No keywords found"}

            # Process keywords in batches
            batch_size = 100
            total_keywords = len(keywords_to_process)
            processed = 0
            successful = 0

            # Prepare keyword texts for API
            batches = build_keyword_batches_with_mapping(
                keywords_to_process=keywords_to_process,
                max_batch_size=batch_size,
                max_encoded_len=10000,  # 3500
            )

            total_keywords = len(keywords_to_process)
            processed = 0
            successful = 0

            # Update progress to 20%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=20,
                    task_name="google_ads_data",
                    metadata={"batch_count": len(batches)},
                )

            # Process each batch with Google Ads API
            for batch_index, batch in enumerate(batches):
                try:
                    # Make API call with circuit breaker
                    logger.info(
                        f"Calling Google Ads API for batch {batch_index + 1}/{len(batches)} ({len(batch['keywords'])} keywords)"
                    )
                    response = await google_ads_service.get_keywords_volumes(
                        customer_id=settings.GOOGLE_ADS_CUSTOMER_ID,
                        keywords=batch["keywords"],
                        language=document.language.value,
                        country_code=document.country.value,
                        batch_size=len(batch["keywords"]),
                    )
                    if response.error:
                        logger.error(
                            f"Google Ads API error for batch {batch_index + 1}: {response.error}"
                        )
                        continue

                    if not response.data:
                        logger.warning(
                            f"No data returned from Google Ads for batch {batch_index + 1}"
                        )
                        continue

                    # Log response data sample for debugging
                    sample_data = (
                        response.data[:2]
                        if response.data and len(response.data) > 0
                        else []
                    )
                    logger.debug(f"Google Ads API response sample: {sample_data}")

                    # Update keywords with Google Ads data in a new transaction
                    batch_updates = 0
                    async with session.begin():
                        for keyword_data in response.data:
                            keyword_text = keyword_data.get("keyword")
                            if not keyword_text:
                                logger.warning(
                                    f"Missing keyword text in Google Ads response: {keyword_data}"
                                )
                                continue

                            # Get all brief_keywords that match this keyword text
                            brief_keywords = batch["mapping"].get(keyword_text, [])
                            if not brief_keywords:
                                logger.warning(
                                    f"No brief_keywords found for keyword text '{keyword_text}'"
                                )
                                continue

                            # Parse numeric values with error handling
                            volume = keyword_data.get("volume", None)
                            if isinstance(volume, str):
                                if volume == "0-10":
                                    volume = 5  # Use average for range
                                else:
                                    try:
                                        volume = int(volume.replace(",", ""))
                                    except (ValueError, AttributeError):
                                        logger.warning(
                                            f"Invalid volume format: {volume}"
                                        )
                                        volume = None
                            elif isinstance(volume, (int, float)):
                                # Already a number, use as is
                                volume = int(volume)
                            else:
                                logger.warning(
                                    f"Unexpected volume type: {type(volume).__name__}, value: {volume}"
                                )
                                volume = None

                            # Debug logging
                            logger.debug(
                                f"Parsed values for '{keyword_text}': volume={volume}"
                            )

                            # Update each matching brief_keyword
                            for brief_keyword in brief_keywords:
                                # Track original values for logging
                                original_bk_volume = brief_keyword.volume

                                # Update the brief_keyword
                                brief_keyword.volume = volume or original_bk_volume

                                # Debug info about the update
                                logger.debug(
                                    f"Updating BriefKeyword {brief_keyword.id}: volume {original_bk_volume} -> {volume}"
                                )

                                try:
                                    # Also update the global Keyword table record
                                    keyword_id = brief_keyword.keyword_id
                                    keyword = await session.get(Keyword, keyword_id)
                                    if keyword:
                                        original_k_volume = keyword.volume

                                        keyword.volume = volume or original_k_volume
                                        session.add(keyword)

                                        logger.debug(
                                            f"Updated Keyword record {keyword_id}: volume {original_k_volume} -> {volume}"
                                        )
                                    else:
                                        logger.warning(
                                            f"Keyword {keyword_id} not found when updating Google Ads data"
                                        )
                                except Exception as keyword_err:
                                    logger.error(
                                        f"Error updating Keyword record: {str(keyword_err)}"
                                    )

                                brief_keyword.updated_at = datetime.now(UTC)
                                session.add(brief_keyword)
                                batch_updates += 1

                    # Log explicit confirmation of the batch updates
                    logger.info(
                        f"Successfully updated {batch_updates} keywords in batch {batch_index + 1}"
                    )
                    successful += batch_updates

                    # Update processed count and progress
                    processed += len(batch["keywords"])
                    progress = min(20 + (70 * processed // total_keywords), 90)

                    if redis:
                        await update_task_status(
                            redis=redis,
                            task_key=task_key,
                            status="running",
                            progress=progress,
                            task_name="google_ads_data",
                            metadata={
                                "processed": processed,
                                "total": total_keywords,
                                "successful": successful,
                            },
                        )

                    # Add delay between batches to avoid rate limits
                    if batch_index < len(batches) - 1:
                        await asyncio.sleep(1)
                    else:
                        # Add a longer delay before processing the last batch (often smaller)
                        logger.info(
                            f"Adding extra delay before processing final batch of {len(batch['keywords'])} keywords"
                        )
                        await asyncio.sleep(2)

                except Exception as batch_error:
                    error_msg = str(batch_error)
                    logger.error(
                        f"Error processing batch {batch_index + 1}: {error_msg}"
                    )

                    # Check for specific error types that might be more actionable
                    if (
                        "rate limit" in error_msg.lower()
                        or "quota" in error_msg.lower()
                    ):
                        logger.warning(
                            "Google Ads API rate limit or quota exceeded. Adding extra delay and continuing."
                        )
                        await asyncio.sleep(3)  # Add longer delay for rate limits
                    elif "timeout" in error_msg.lower():
                        logger.warning(
                            "Google Ads API timeout. Adding extra delay and continuing."
                        )
                        await asyncio.sleep(2)  # Add delay for timeouts

                    # Continue with next batch instead of failing entire process

            # Verify updates were successful by querying the database
            async with session.begin():
                # Check BriefKeyword table
                stmt_bkc = select(func.count(BriefKeyword.id)).where(
                    BriefKeyword.document_id == document_id,
                    BriefKeyword.volume.isnot(None),
                )
                result_bkc = await session.execute(stmt_bkc)
                final_brief_keyword_count = result_bkc.scalar_one()

                # Check Keyword table
                stmt_kc = (
                    select(func.count(Keyword.id))
                    .join(BriefKeyword)
                    .where(
                        BriefKeyword.document_id == document_id,
                        Keyword.volume.isnot(None),
                    )
                )
                result_kc = await session.execute(stmt_kc)
                final_keyword_count = result_kc.scalar_one()

                logger.info(
                    f"Final counts: {final_brief_keyword_count} BriefKeywords and {final_keyword_count} Keywords have Google Ads data"
                )

                # Update document metadata with completion status
                document = await session.get(Document, document_id)
                if document and isinstance(document, HasAnalysisMetadata):
                    document.analysis_metadata = {
                        **(document.analysis_metadata or {}),
                        "google_ads_data_completed_at": datetime.now(UTC).isoformat(),
                        "google_ads_data_stats": {
                            "total_keywords": total_keywords,
                            "processed": processed,
                            "successful": successful,
                            "final_brief_keyword_count": final_brief_keyword_count,
                            "final_keyword_count": final_keyword_count,
                        },
                    }

            # Update progress to 100%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="completed",
                    progress=100,
                    task_name="google_ads_data",
                    metadata={
                        "processed": processed,
                        "total": total_keywords,
                        "successful": successful,
                        "final_brief_keyword_count": final_brief_keyword_count,
                        "final_keyword_count": final_keyword_count,
                    },
                )

            logger.info(
                f"Completed Google Ads data enrichment for document {document_id}: {successful}/{total_keywords} keywords updated"
            )
            return {
                "status": "success",
                "keywords_processed": processed,
                "keywords_updated": successful,
                "brief_keywords_with_data": final_brief_keyword_count,
                "keywords_with_data": final_keyword_count,
            }

    except Retry:
        # For Retry exceptions, update status and re-raise
        if redis:
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="retry",
                error="Rate limit or timeout, retrying",
            )
        raise

    except Exception as e:
        error_msg = f"Error getting keyword data from Google Ads: {str(e)}"
        logger.error(error_msg)

        # Update status to error if Redis is available
        if redis:
            await update_task_status(
                redis=redis, task_key=task_key, status="failed", error=error_msg
            )

        # Check if it's a retryable error
        if any(
            term in str(e).lower() for term in ["rate", "timeout", "limit", "capacity"]
        ):
            raise Retry(defer=RETRY_DELAY)

        return {"status": "error", "message": error_msg}


@observe(
    name="get_related_keywords_semrush",
    as_type="span",
    capture_input=False,
    capture_output=False
)
async def get_related_keywords_semrush(
    ctx: Mapping[str, Any], document_id: int, force: bool = False
) -> dict[str, Any]:
    """Get related keywords from SEMrush with circuit breaker and optimized DB access.

    This function fetches related keywords based on the focus keyword
    and adds them to the brief's keywords.

    Args:
        ctx: Worker context
        document_id: ID of the document
        force: If True, will fetch keywords even if they already exist

    Returns:
        dict[str, Any]: Information about the process result
    """
    from sqlalchemy import update

    from src.app.core.worker.utils import batch_insert_keywords

    logger.info(
        f"Getting related keywords from SEMrush for document {document_id}, force={force}"
    )

    try:
        # Get SEMrush service with circuit breaker from context
        semrush_service = ctx.get("semrush_service")
        if not semrush_service:
            logger.error("SEMrush service not available in worker context")
            return {"status": "error", "message": "SEMrush service not available"}

        # Use optimized transaction pattern to reduce lock time
        async with optimized_transaction_pattern() as session:
            # Skip if related keywords already exist and not forced
            if not force:
                async with session.begin():
                    stmt_ec = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id, BriefKeyword.source == "semrush"
                    )
                    result_ec = await session.execute(stmt_ec)
                    existing_count = result_ec.scalar_one()

                    if existing_count > 0:
                        logger.info(
                            f"Related keywords already exist for document {document_id}, skipping (use force=True to override)"
                        )
                        return {"status": "skipped", "message": "Related keywords already exist"}

            # Get document information with a short transaction
            document = None
            async with session.begin():
                document = await session.get(Document, document_id)
                if not document:
                    raise ValueError(f"Document {document_id} not found")

                if not isinstance(document, HasCountry):
                    raise ValueError(
                        f"Document {document_id} does not have country requirement"
                    )

                # Log information about the document
                logger.info(
                    f"Processing SEMrush related keywords for document {document_id} with focus keyword '{document.focus_keyword}'"
                )

            # Create SEMrush request outside of transaction
            if not document.focus_keyword:
                logger.warning(f"No focus keyword found for document {document_id}")
                return {"status": "warning", "message": "No focus keyword found"}

            # Get related keywords
            request = SemrushKeywordRequest(
                keyword=document.focus_keyword,
                # country=document.country.value,
                database=document.country.value.lower(),
                keyword_count=(
                    settings.SEMRUSH_RELATED_KEYWORD_COUNT
                    if hasattr(settings, "SEMRUSH_RELATED_KEYWORD_COUNT")
                    else 200
                ),
            )

            # Make SEMrush API call with circuit breaker
            response = await semrush_service.get_related_keywords(request)
            if response.error:
                logger.error(f"SEMrush API error: {response.error}")
                return {"status": "error", "message": f"SEMrush API error: {response.error}"}

            # Process results and store keywords
            if not response.data:
                logger.warning("No related keywords found from SEMrush")
                return {"status": "warning", "message": "No related keywords found"}

            filtered_keywords = []
            for keyword_data in response.data:
                keyword_text = keyword_data.get("keyword")
                if any(brand.lower() in keyword_text.lower() for brand in settings.BRAND_NAMES):
                    continue
                filtered_keywords.append(keyword_data)

            logger.info(
                f"Filtered {len(response.data) - len(filtered_keywords)} branded keywords from semrush related keywords"
            )

            # get related questions
            request = SemrushKeywordRequest(
                keyword=document.focus_keyword,
                # country=document.country.value,
                database=document.country.value.lower(),
                keyword_count=(
                    settings.SEMRUSH_QUESTIONS_COUNT
                    if hasattr(settings, "SEMRUSH_QUESTIONS_COUNT")
                    else 20
                ),
            )

            # Make SEMrush API call with circuit breaker
            response = await semrush_service.get_related_questions(request)
            if response.error:
                logger.error(f"SEMrush API error for related questions: {response.error}")
                return {"status": "Error in related keywords: {response.error}"}

            # Process results and store keywords
            if not response.data:
                logger.warning("No related questions found from SEMrush")
                return {"status": "No related questions found from SEMrush"}

            filtered_questions = []
            for keyword_data in response.data:
                keyword_text = keyword_data.get("keyword")
                if any(brand.lower() in keyword_text.lower() for brand in settings.BRAND_NAMES):
                    continue
                filtered_questions.append(keyword_data)

            logger.info(
                f"Filtered {len(response.data) - len(filtered_questions)} branded keywords from semrush related questions"
            )

            filtered_keywords.extend(filtered_questions)

            # Use batch insertion for better performance
            keyword_ids = []

            # Process in batches to avoid DB transaction timeouts
            batch_size = 50
            for i in range(0, len(filtered_keywords), batch_size):
                batch = filtered_keywords[i : i + batch_size]

                try:
                    # Extract just the keyword texts from the response data
                    keyword_texts = [item.get("keyword") for item in batch if item.get("keyword")]

                    # Use optimized DB session for batch processing
                    batch_ids = await batch_insert_keywords(
                        db=session,
                        keywords=keyword_texts,
                        document_id=document_id,
                        language=document.language.value.lower(),
                        source="semrush",
                        ai_suggested=False,
                    )
                    keyword_ids.extend(batch_ids)
                except Exception as e:
                    logger.error(f"Error batch inserting SEMrush keywords: {str(e)}")
                    # Continue with next batch instead of failing entire process

            # Update BriefKeyword entries with proper source
            if keyword_ids:
                async with session.begin():
                    # Update in smaller batches
                    for i in range(0, len(keyword_ids), batch_size):
                        batch = keyword_ids[i : i + batch_size]
                        await session.execute(
                            update(BriefKeyword)
                            .where(BriefKeyword.document_id == document_id, BriefKeyword.keyword_id.in_(batch))
                            .values(source="semrush", updated_at=datetime.now(UTC))
                        )

            # Update document metadata in separate transaction
            async with session.begin():
                document = await session.get(Document, document_id)
                if document and isinstance(document, HasAnalysisMetadata):
                    document.analysis_metadata = {
                        **(document.analysis_metadata or {}),
                        "semrush_completed_at": datetime.now(UTC).isoformat(),
                        "semrush_stats": {
                            "keywords_processed": len(response.data),
                            "keywords_stored": len(keyword_ids),
                        },
                    }

            logger.info(
                f"Successfully processed {len(keyword_ids)} related keywords from SEMrush for document {document_id}"
            )
            return {"status": "success", "keywords_processed": len(response.data), "keywords_stored": len(keyword_ids)}

    except Exception as e:
        error_msg = f"Error getting related keywords from SEMrush: {str(e)}"
        logger.error(error_msg)

        # Check if it's a retryable error
        if "rate limit" in str(e).lower() or "timeout" in str(e).lower():
            raise Retry(defer=RETRY_DELAY)

        return {"status": "error", "message": error_msg}


@observe(name="get_all_keyword_intents", as_type="span")
async def get_keyword_intents(
    ctx: MutableMapping[str, Any],
    document_id: int,
    force: bool = False,
    keyword_ids: list[int] | None = None,
    is_brief_keyword: bool = False,
) -> dict[str, Any]:
    """Get keyword intents for a list of keywords using AI.

    This function analyzes keywords and classifies their intent:
    1 = Informational
    2 = Commercial
    3 = Transactional

    Args:
        ctx: Worker context
        document_id: ID of the document
        force: If True, will recalculate intents even if they already exist
        keyword_ids: Optional list of keyword IDs to process (if None, all brief keywords)

    Returns:
        dict[str, Any]: Result information
    """
    logger.info(f"Getting keyword intents for document {document_id}, force={force}")

    # Initialize Redis for task status tracking
    redis = ctx.get("redis")
    task_key = f"task:document_{document_id}:intents"

    try:
        # Get AI service from context
        ai_service = KeywordAIService(worker_ctx=ctx)

        # Initialize task status
        if redis:
            await update_task_status(redis=redis, task_key=task_key, status="running", progress=0, task_name="intents")

        # Skip if intents already exist and not forced
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    stmt_ic = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id, BriefKeyword.intent.isnot(None)
                    )
                    result_ic = await session.execute(stmt_ic)
                    intent_count = result_ic.scalar_one()

                    if intent_count == 0:
                        logger.info(
                            f"Keywords already have intents for document {document_id}, skipping (use force=True to override)"
                        )

                        # Update task status to completed
                        if redis:
                            await update_task_status(
                                redis=redis,
                                task_key=task_key,
                                status="completed",
                                progress=100,
                                task_name="intents",
                                result="Keywords already have intents",
                            )

                        return {
                            "status": "skipped",
                            "message": f"Keywords already have intents for document {document_id}",
                        }

        # Use optimized transaction pattern
        async with optimized_transaction_pattern() as session:
            # Step 1: Query data with a short transaction
            document, keywords_to_process = await get_keywords_to_process(
                session,
                document_id,
                keyword_ids=keyword_ids,
                is_brief_keyword=True,
                only_without_intent=True,
                log_context="intent classification",
            )

            # Update progress to 10%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=10,
                    task_name="intents",
                    metadata={"keyword_count": len(keywords_to_process)},
                )

            # Early return if no keywords to process
            if not keywords_to_process:
                logger.info(
                    f"No keywords need intent classification for document {document_id}"
                )
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="completed",
                        progress=100,
                        task_name="intents",
                        result="No keywords need classification",
                    )
                return {"status": "success", "message": "No keywords need classification"}

            # Step 2: Process keywords in batches
            batch_size = 50  # Process up to 100 keywords at once
            total_keywords = len(keywords_to_process)
            processed = 0
            updated = 0
            INTENT_CONCURRENCY = 5

            sem = asyncio.Semaphore(INTENT_CONCURRENCY)

            async def fetch_intents_for_batch(
                batch_index: int, batch: Sequence[Row[tuple[BriefKeyword, str]]]
            ) -> tuple[
                int,
                Sequence[Row[tuple[BriefKeyword, str]]],
                dict[str, BriefKeyword],
                KeywordIntentResponse | None,
            ]:
                """Only talks to the LLM and returns what we need to update later.

                No DB access here to avoid sharing the session concurrently.
                """
                keyword_texts = [kw_text for _, kw_text in batch]
                keyword_map = {kw_text: brief_kw for brief_kw, kw_text in batch}

                request = KeywordIntentRequest(
                    keywords=keyword_texts,
                    language=document.language.value,
                )

                async with sem:
                    try:
                        logger.info(
                            f"[batch {batch_index}] Getting intents for {len(keyword_texts)} keywords"
                        )
                        response = await ai_service.get_keyword_intents(request)
                        if response.error:
                            logger.error(
                                f"[batch {batch_index}] Error getting intents: {response.error}"
                            )
                            return batch_index, batch, keyword_map, None
                        return batch_index, batch, keyword_map, response
                    except Exception as e:
                        logger.error(
                            f"[batch {batch_index}] Error processing intent batch: {e}"
                        )
                        return batch_index, batch, keyword_map, None

            # 1) Schedule all LLM calls in parallel (with concurrency limit)
            tasks = []
            for idx, i in enumerate(range(0, total_keywords, batch_size)):
                batch = cast(
                    Sequence[Row[tuple[BriefKeyword, str]]],
                    keywords_to_process[i : i + batch_size],
                )
                tasks.append(asyncio.create_task(fetch_intents_for_batch(idx, batch)))

            # gather keeps order, but we also return batch_index just in case
            results: list[
                tuple[
                    int,
                    Sequence[Row[tuple[BriefKeyword, str]]],
                    dict[str, BriefKeyword],
                    KeywordIntentResponse | None,
                ]
            ] = await asyncio.gather(*tasks)

            # 2) Apply DB updates & progress **sequentially**
            #    (safe to reuse the same session)
            for batch_index, batch, keyword_map, response in results:
                if not response:
                    # LLM call failed; skip this batch
                    processed += len(batch)
                    continue

                keyword_texts = [kw_text for _, kw_text in batch]

                if len(response.intents) != len(keyword_texts):
                    logger.debug(response)
                    logger.warning(
                        f"[batch {batch_index}] Intent response length mismatch: "
                        f"got {len(response.intents)}, expected {len(keyword_texts)}"
                    )
                    # still try to process what we have

                # Update keywords with intents in a transaction
                async with session.begin():
                    for keyword_intent_resp in response.intents:
                        keyword_text = keyword_intent_resp.keyword
                        intents = keyword_intent_resp.intents
                        brief_keyword = keyword_map.get(keyword_text)
                        if brief_keyword and intents:
                            filtered_intents = [
                                intent for intent in intents if intent in range(0, 4)
                            ]
                            intent_value = "".join(str(x) for x in filtered_intents)
                            brief_keyword.intent = intent_value or "0"  # Default to "0"
                            brief_keyword.updated_at = datetime.now(UTC)

                            brief_keyword.keyword.intent = intent_value or "0"
                            brief_keyword.keyword.updated_at = datetime.now(UTC)
                            session.add(brief_keyword)
                            updated += 1

                # Update processed count
                processed += len(batch)

                # Update progress
                progress = min(10 + (80 * processed // total_keywords), 90)
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="running",
                        progress=progress,
                        task_name="intents",
                        metadata={
                            "processed": processed,
                            "updated": updated,
                            "total": total_keywords,
                        },
                    )

            # Update document metadata with completion information
            async with session.begin():
                document = await session.get(Document, document_id)
                if document and isinstance(document, HasAnalysisMetadata):
                    document.analysis_metadata = {
                        **(document.analysis_metadata or {}),
                        "intent_classification_completed_at": datetime.now(
                            UTC
                        ).isoformat(),
                        "intent_classification_stats": {
                            "keywords_processed": processed,
                            "keywords_updated": updated,
                        },
                    }

            # Update progress to 100%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="completed",
                    progress=100,
                    task_name="intents",
                    metadata={"processed": processed, "updated": updated},
                )

            logger.info(
                f"Completed intent classification for document {document_id}: {updated}/{processed} keywords updated"
            )
            return {"status": "success", "keywords_processed": processed, "keywords_updated": updated}

    except Exception as e:
        error_msg = f"Error classifying keyword intents: {str(e)}"
        logger.error(error_msg)

        # Update status to error if Redis is available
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
