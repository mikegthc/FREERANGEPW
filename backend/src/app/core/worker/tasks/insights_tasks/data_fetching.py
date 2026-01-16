"""Data fetching functions.

This module contains functions for fetching keyword, heading, and document data from the database for insights
processing.
"""

from collections.abc import Sequence
from typing import cast

from loguru import logger
from sqlalchemy import and_, exists, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.models.enums import LanguageEnum
from src.app.models.seo import (
    Brief,
    BriefKeyword,
    Keyword,
    PageSnapshot,
    PerformanceMetrics,
    Placement,
    SnapshotHeading,
)
from src.app.models.serp import BriefCompetitor
from src.app.models.tracked_page import TrackedPage


async def fetch_keyword_and_heading_data(
    document_id: int, only_missing: bool = False
) -> tuple[list[tuple[str, int]], list[tuple[str, int]], int | None]:
    """Fetch keyword and heading data for a brief with optimized transaction handling.

    Args:
        document_id: ID of the brief
        only_missing: Flag to indicate if only missing keywords/headings should be fetched

    Returns:
        Tuple containing:
        - list of keyword tuples (keyword_text, keyword_id)
        - list of heading tuples (heading_text, heading_id)
        - ID of the tracked page (or None if not found)
    """
    keyword_data = []
    heading_data = []
    tracked_page_id = None

    async with optimized_transaction_pattern() as db:
        # Step 1: Get brief keywords
        async with db.begin():
            bk_query = (
                select(BriefKeyword)
                .where(
                    BriefKeyword.document_id == document_id,
                    BriefKeyword.suggested == True,
                    BriefKeyword.is_deleted == False,
                )
                .join(Keyword)
                .order_by(Keyword.volume.desc().nullslast())
            )
            if only_missing:
                # Filter to brief keywords that have NO (active) placements
                placement_exists = (
                    select(literal(1))
                    .select_from(Placement)
                    .where(
                        and_(
                            Placement.brief_keyword_id == BriefKeyword.id,
                            Placement.is_deleted.is_(False),
                        )
                    )
                    .limit(1)
                )
                bk_query = bk_query.where(~exists(placement_exists))

            result_bk = await db.execute(bk_query)
            brief_keywords = result_bk.scalars().all()

            # Get tracked pages
            result_tp = await db.execute(
                select(TrackedPage).where(TrackedPage.document_id == document_id, TrackedPage.is_deleted == False)
            )
            tracked_pages = result_tp.scalars().all()

            # If no keywords or tracked pages, return early
            if not brief_keywords or not tracked_pages:
                return [], [], None

            tracked_page_id = tracked_pages[0].id

            # Get the latest snapshot
            result_ps = await db.execute(
                select(PageSnapshot)
                .where(PageSnapshot.tracked_page_id == tracked_page_id)
                .order_by(PageSnapshot.scraped_at.desc())
                .limit(1)
            )
            snapshot = result_ps.scalar_one_or_none()

            # If no snapshot, return early
            if not snapshot:
                return [], [], tracked_page_id

            # Get headings
            result = await db.execute(
                select(SnapshotHeading)
                .where(SnapshotHeading.snapshot_id == snapshot.id)
                .order_by(SnapshotHeading.position)
            )
            headings: Sequence[SnapshotHeading] = result.scalars().all()

            # If no headings, return early
            if not headings:
                return [], [], tracked_page_id

        # Step 2: Process results without holding locks
        # Prepare keyword data
        for kw in brief_keywords:
            keyword = await kw.awaitable_attrs.keyword
            keyword_data.append((keyword.keyword_text, kw.id))

        # Prepare heading data
        for heading in headings:
            heading_data.append((f"h{heading.level}:{heading.text}", heading.id))

    return keyword_data, heading_data, tracked_page_id


async def fetch_document_basic_data(
    document_id: int, db: AsyncSession
) -> tuple[str | None, str | None, str | None, str | None]:
    """Fetch tracked_page_url, language, focus_keyword, focus_keyword_intent for a brief.

    Args:
        document_id: ID of the brief.
        db: Database session.

    Returns:
        A tuple of (tracked_page_url, language, focus_keyword, focus_keyword_intent)
        or None if the brief is not found.
    """
    stmt = (
        select(
            # URL of (effectively) the "first" tracked page
            TrackedPage.main_url,
            Brief.language,
            Brief.focus_keyword,
            Keyword.intent,
        )
        .select_from(Brief)
        .outerjoin(
            TrackedPage,
            TrackedPage.document_id == Brief.id,
        )
        .outerjoin(
            BriefKeyword,
            and_(
                BriefKeyword.document_id == Brief.id,
                BriefKeyword.is_primary.is_(True),
                BriefKeyword.is_deleted.is_(False),
            ),
        )
        .outerjoin(
            Keyword,
            and_(
                Keyword.id == BriefKeyword.keyword_id,
                # keep same semantics as before: must match focus_keyword
                Keyword.keyword_text == Brief.focus_keyword,
            ),
        )
        .where(Brief.id == document_id)
        # Ensure we pick a deterministic "first" tracked page
        .order_by(TrackedPage.id)
        .limit(1)
    )

    result = await db.execute(stmt)
    row = result.one_or_none()

    if row is None:
        logger.warning("Document %s not found in database", document_id)
        return (None, None, None, None)

    tracked_page_url, language_enum, focus_keyword, focus_keyword_intent = cast(
        tuple[str | None, LanguageEnum, str | None, str | None],
        row,
    )

    language = language_enum.value if language_enum else None

    return tracked_page_url, language, focus_keyword, focus_keyword_intent


async def get_tracked_pages(document_id: int) -> list[TrackedPage]:
    """Get tracked pages for a document using optimized transaction pattern.

    Args:
        document_id: ID of the document

    Returns:
        list[TrackedPage]: list of tracked pages
    """
    async with optimized_transaction_pattern() as db:
        async with db.begin():
            result = await db.execute(
                select(TrackedPage).where(TrackedPage.document_id == document_id, TrackedPage.is_deleted == False)
            )
            return list(result.scalars().all())


async def get_competitors(document_id: int) -> Sequence[BriefCompetitor]:
    """Get competitors for a brief using optimized transaction pattern.

    Args:
        document_id: ID of the brief

    Returns:
        list[BriefCompetitor]: list of competitors
    """
    async with optimized_transaction_pattern() as db:
        async with db.begin():
            result = await db.execute(
                select(BriefCompetitor).where(
                    BriefCompetitor.document_id == document_id, BriefCompetitor.is_deleted == False
                )
            )
            return result.scalars().all()


async def get_performance_metrics(document_id: int) -> PerformanceMetrics | None:
    """Get latest performance metrics for a brief using optimized transaction pattern.

    Args:
        document_id: ID of the brief

    Returns:
        Optional[PerformanceMetrics]: Latest performance metrics or None if not found
    """
    async with optimized_transaction_pattern() as db:
        async with db.begin():
            result = await db.execute(
                select(PerformanceMetrics)
                .join(TrackedPage)
                .where(TrackedPage.document_id == document_id)
                .order_by(PerformanceMetrics.created_at.desc())
                .limit(1)
            )
            return result.scalar_one_or_none()
