"""Database storage functions for keywords.

This module contains functions for storing keywords in the database.
"""

from datetime import UTC, datetime
from typing import cast

from loguru import logger
from sqlalchemy import Table, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from src.app.core.utils.db_optimization import bulk_insert_with_conflict_handling, optimized_transaction_pattern
from src.app.core.worker.db import get_db_session
from src.app.core.worker.utils import batch_insert_keywords
from src.app.models.seo import BriefKeyword, Keyword, PageSnapshot
from src.app.models.serp import CompetitorSnapshot, CompetitorSnapshotKeyword


async def store_keywords_in_database(
    keywords: list[str],
    document_id: int,
    snapshot_id: int | None,
    source: str,
    language: str,
) -> int:
    """Store keywords in the database with optimized transaction patterns.

    Args:
        keywords: List of keywords to store
        document_id: ID of the document
        snapshot_id: ID of the snapshot
        source: Source of the keywords (tracked_page or competitor)
        language: Language of the keywords

    Returns:
        int: Number of keywords processed
    """
    # Update snapshot metadata with extraction timestamp
    if snapshot_id is not None:
        async with optimized_transaction_pattern() as session:
            async with session.begin():
                # Update snapshot metadata with extraction timestamp
                refreshed_snapshot: PageSnapshot | CompetitorSnapshot | None = None
                if source == "competitor":
                    refreshed_snapshot = await session.get(
                        CompetitorSnapshot, snapshot_id
                    )
                else:
                    refreshed_snapshot = await session.get(PageSnapshot, snapshot_id)

                if refreshed_snapshot:
                    refreshed_snapshot.page_metadata = {
                        **(refreshed_snapshot.page_metadata or {}),
                        "keyword_extraction_timestamp": datetime.now(UTC).isoformat(),
                    }

    # Use batch insert for better performance
    try:
        # Get snapshot for competitor keyword associations separately if needed
        snapshot: CompetitorSnapshot | None = None
        if source == "competitor" and snapshot_id is not None:
            async with get_db_session() as snapshot_session:
                snapshot = await snapshot_session.get(CompetitorSnapshot, snapshot_id)

        # Use a fresh session specifically for batch insertion
        async with get_db_session() as keyword_session:
            try:
                # Use the batch insert function for better performance
                keyword_ids = await batch_insert_keywords(
                    db=keyword_session,
                    keywords=keywords,
                    document_id=document_id,
                    language=language,
                    source=source,
                    ai_suggested=False,
                )

                # If this is a competitor snapshot, create the competitor-keyword associations
                if source == "competitor" and snapshot and keyword_ids:
                    # Create competitor snapshot keyword associations in bulk
                    now = datetime.now(UTC)
                    competitor_keyword_values = [
                        {
                            "competitor_snapshot_id": snapshot.id,
                            "keyword_id": keyword_id,
                            "created_at": now,
                            "updated_at": now,
                            "coverage_score": 0.0,
                            "is_deleted": False,
                        }
                        for keyword_id in keyword_ids
                    ]

                    if competitor_keyword_values:
                        # Use our new bulk insert utility for better conflict handling
                        await bulk_insert_with_conflict_handling(
                            session=keyword_session,
                            table=cast(Table, CompetitorSnapshotKeyword.__table__),
                            values=competitor_keyword_values,
                            unique_constraint="uq_competitor_snapshot_keyword",
                        )

                logger.info(f"Successfully inserted {len(keyword_ids)} keywords from {source} snapshot {snapshot_id}")
                return len(keyword_ids)

            except Exception as e:
                logger.error(f"Error in batch keyword insertion: {str(e)}")
                # Fall back to individual insertion
                logger.info("Falling back to individual keyword insertion")

                # Process each keyword individually
                processed_keywords = 0
                for keyword_text in keywords:
                    try:
                        # Create or find keyword
                        stmt_k_id = (
                            pg_insert(Keyword)
                            .values(
                                keyword_text=keyword_text,
                                language=language,
                                created_at=datetime.now(UTC),
                                updated_at=datetime.now(UTC),
                                is_deleted=False,
                            )
                            .on_conflict_do_nothing(
                                constraint="uq_keyword_text_language"
                            )
                            .returning(Keyword.id)
                        )
                        result_k_id = await keyword_session.execute(stmt_k_id)
                        keyword_id = result_k_id.scalar_one_or_none()
                        volume: int | None = None
                        kd: int | None = None
                        intent: str | None = None

                        # If keyword already exists, get its ID
                        if keyword_id is None:
                            stmt_k_vals = select(
                                Keyword.id, Keyword.volume, Keyword.kd, Keyword.intent
                            ).where(
                                Keyword.keyword_text == keyword_text,
                                Keyword.language == language,
                            )
                            result_k_vals = await keyword_session.execute(stmt_k_vals)
                            if (keyword_vals := result_k_vals.first()) is not None:
                                keyword_id, volume, kd, intent = keyword_vals

                        # Create brief-keyword association
                        if keyword_id:
                            # Create brief-keyword link
                            stmt_bk = (
                                pg_insert(BriefKeyword)
                                .values(
                                    document_id=document_id,
                                    keyword_id=keyword_id,
                                    volume=volume,
                                    kd=kd,
                                    intent=intent,
                                    source=source,
                                    is_primary=False,
                                    suggested=False,
                                    ai_suggested=False,
                                    created_at=datetime.now(UTC),
                                    updated_at=datetime.now(UTC),
                                    is_deleted=False,
                                )
                                .on_conflict_do_nothing(constraint="uq_brief_keyword")
                            )
                            await keyword_session.execute(stmt_bk)

                            # Create competitor association if needed
                            if source == "competitor" and snapshot:
                                stmt_csk = (
                                    pg_insert(CompetitorSnapshotKeyword)
                                    .values(
                                        competitor_snapshot_id=snapshot.id,
                                        keyword_id=keyword_id,
                                        created_at=datetime.now(UTC),
                                        updated_at=datetime.now(UTC),
                                        coverage_score=0.0,
                                        is_deleted=False,
                                    )
                                    .on_conflict_do_nothing(
                                        constraint="uq_competitor_snapshot_keyword"
                                    )
                                )
                                await keyword_session.execute(stmt_csk)

                            processed_keywords += 1
                    except Exception as keyword_error:
                        logger.error(f"Error processing keyword '{keyword_text}': {str(keyword_error)}")
                        # Continue to next keyword

                # Commit all changes
                await keyword_session.commit()
                logger.info(f"Processed {processed_keywords} keywords individually")
                return processed_keywords

    except Exception as e:
        logger.error(f"Error in keyword storage: {str(e)}")
        raise

    # Fallback return value
    return 0
