"""Competitor analysis functions.

This module contains functions for calculating competitor usage and content gap analysis.
"""

import asyncio
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from arq.worker import Retry
from langfuse import observe
from loguru import logger
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from src.app.core.protocols.document import HasAnalysisMetadata
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.worker.constants import RETRY_DELAY
from src.app.models.seo import BriefKeyword, Document, Keyword, PageSnapshot
from src.app.models.serp import BriefCompetitor, CompetitorPage, CompetitorSnapshot
from src.app.models.tracked_page import TrackedPage


@observe(
    name="calculate_competitor_usage_and_gap",
    as_type="span",
    capture_input=False,
    capture_output=False
)
async def calculate_competitor_usage_and_gap(
    ctx: Mapping[str, Any],
    document_id: int,
    force: bool = False,
    keyword_ids: list[int] | None = None,
) -> str:
    """Calculate keyword usage across competitors and identify content gaps.

    This function analyzes how keywords are used across competitors and identifies
    gaps where competitors are using keywords that the tracked page is not.

    Args:
        ctx: Worker context
        document_id: ID of the document
        force: If True, will force recalculation even if data already exists

    Returns:
        str: Result message
    """
    logger.info(
        f"Calculating competitor usage and gap for document {document_id}, force={force}"
    )

    try:
        # Skip if gap already calculated and not forced
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    # Check if data already exists
                    stmt_gc = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id,
                        BriefKeyword.competitor_usage.isnot(None),
                    )
                    result_gc = await session.execute(stmt_gc)
                    gap_count = result_gc.scalar_one()

                    if gap_count > 0:
                        logger.info(
                            f"Competitor gap already calculated for brief {document_id}, skipping (use force=True to override)"
                        )
                        return "✅ Competitor usage and gap already calculated"

        # Use optimized transaction pattern to reduce lock time
        async with optimized_transaction_pattern() as session:
            # Step 1: Query data with a short transaction
            keywords = None
            competitors = None
            tracked_snapshot = None

            async with session.begin():
                # Get keywords
                stmt_bk = (
                    select(BriefKeyword, Keyword.keyword_text)
                    .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                    .where(BriefKeyword.document_id == document_id)
                )
                result_bk = await session.execute(stmt_bk)
                keywords = result_bk.all()

                # Get competitor IDs
                stmt_cp = (
                    select(CompetitorPage.id)
                    .join(BriefCompetitor)
                    .where(BriefCompetitor.document_id == document_id)
                )
                result_cp = await session.execute(stmt_cp)
                competitor_ids = result_cp.scalars().all()

                # Get competitor snapshots
                stmt_cs = (
                    select(CompetitorSnapshot)
                    .where(CompetitorSnapshot.competitor_page_id.in_(competitor_ids))
                    .distinct(CompetitorSnapshot.competitor_page_id)
                    .order_by(CompetitorSnapshot.competitor_page_id, CompetitorSnapshot.scraped_at.desc())
                )
                result_cs = await session.execute(stmt_cs)
                competitors = result_cs.scalars().all()

                # Get tracked page snapshot - FIXED: Get only the most recent snapshot
                stmt_ps = (
                    select(PageSnapshot)
                    .join(TrackedPage, PageSnapshot.tracked_page_id == TrackedPage.id)
                    .where(TrackedPage.document_id == document_id)
                    .order_by(PageSnapshot.scraped_at.desc())
                    .limit(1)
                )
                result_ps = await session.execute(stmt_ps)
                tracked_snapshot = result_ps.scalar_one_or_none()
                # Commit happens here, releasing locks

            # Step 2: Validate data outside of transaction
            if not keywords:
                logger.info(f"No keywords found for document {document_id}")
                raise ValueError(f"No keywords found for document {document_id}")

            if not competitors:
                logger.info(f"No competitors found for document {document_id}")
                raise ValueError(f"No competitors found for document {document_id}")

            if not tracked_snapshot:
                logger.info(
                    f"No tracked page snapshot found for document {document_id}"
                )
                # TODO: Handle the cases where this might be necessary(Brief generation)
                # raise ValueError(
                #     f"No tracked page snapshot found for document {document_id}"
                # )

            # Step 3: Process data without holding locks
            # Pre-compile regex patterns for better performance
            regex_patterns = {
                keyword_text: re.compile(rf"\b{re.escape(keyword_text)}\b", re.IGNORECASE)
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
                batch = keywords[i : i + batch_size]
                batch_updates = []

                for brief_keyword, keyword_text in batch:
                    try:
                        # Count occurrences in competitor content using pre-compiled pattern
                        pattern = regex_patterns[keyword_text]
                        values = []
                        for competitor in competitors:
                            count = (
                                len(pattern.findall(competitor.markdown_content)) if competitor.markdown_content else 0
                            )
                            values.append(count)

                        # Count occurrences in tracked page content
                        domestic_count = (
                            len(pattern.findall(tracked_snapshot.markdown_content))
                            if tracked_snapshot and tracked_snapshot.markdown_content
                            else 0
                        )

                        # Add to batch updates
                        batch_updates.append(
                            {
                                "brief_keyword_id": brief_keyword.id,
                                "competitor_usage": {"competitor_usage": values, "domestic_usage": domestic_count},
                            }
                        )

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
                    document = await session.get(Document, document_id)
                    if document and isinstance(document, HasAnalysisMetadata):
                        document.analysis_metadata = {
                            **(document.analysis_metadata or {}),
                            "competitor_usage_completed_at": datetime.now(
                                UTC
                            ).isoformat(),
                            "competitor_usage_status": "completed",
                            "competitor_usage_stats": {
                                "total_keywords": total_keywords,
                                "processed_keywords": processed_keywords,
                                "successful_updates": len(updates),
                            },
                        }
            except SQLAlchemyError as e:
                logger.error(f"Error updating brief metadata: {str(e)}")
                # Don't raise here as the main task was completed

            logger.info(
                f"Completed processing {processed_keywords}/{total_keywords} keywords with {len(updates)} successful updates"
            )
            return "✅ Successfully calculated competitor usage and gap"

    except Exception as e:
        logger.exception(
            f"Error calculating competitor usage and gap for document {document_id}: {e}"
        )
        # Determine if we should retry based on the error type
        if isinstance(e, (SQLAlchemyError, ConnectionError)) or "deadlock" in str(e).lower():
            raise Retry(defer=RETRY_DELAY)
        raise
