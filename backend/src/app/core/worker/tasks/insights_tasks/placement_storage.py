"""Placement storage functions.

This module contains functions for creating and managing keyword placements.
"""

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from loguru import logger
from redis.asyncio import Redis
from sqlalchemy import select

from src.app.core.utils.circuit_breaker import CircuitBreaker
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.models.seo import BriefKeyword, Placement, SnapshotHeading
from src.app.models.tracked_page import TrackedPage

from .data_fetching import fetch_document_basic_data, fetch_keyword_and_heading_data
from .keyword_placement import KeywordPlacementAnalyzer


async def get_keyword_suggestions(
    document_id: int,
    only_missing: bool = False,
    ctx_or_redis: Mapping[str, Any] | Redis | None = None,
) -> list[dict[str, Any]]:
    """Get keyword placement suggestions for a brief.

    Args:
        document_id: ID of the brief
        ctx_or_redis: Optional worker context or Redis client

    Returns:
        list of keyword placement suggestions
    """
    logger.info(f"Getting keyword placement suggestions for brief {document_id}")

    # Extract worker context if available
    worker_ctx = None
    if isinstance(ctx_or_redis, Mapping):
        worker_ctx = ctx_or_redis

    # Use our helper function to get keyword and heading data
    keyword_data, heading_data, tracked_page_id = await fetch_keyword_and_heading_data(
        document_id, only_missing
    )

    if not keyword_data:
        logger.warning(f"No keywords found for brief {document_id}")
        return []

    if not heading_data:
        logger.warning(f"No headings found for brief {document_id}")
        return []

    async with optimized_transaction_pattern() as db:
        tracked_page_url, language, focus_keyword, focus_keyword_intents = (
            await fetch_document_basic_data(document_id, db)
        )

    # Get AI suggestions using the AIService
    analyzer = KeywordPlacementAnalyzer(worker_ctx)
    try:
        suggestions = await analyzer.analyze_keyword_placements(
            keyword_data,
            heading_data,
            only_missing,
            tracked_page_url=tracked_page_url,
            language=language,
            focus_keyword=focus_keyword,
            focus_keyword_intents=focus_keyword_intents,
        )

        if not suggestions:
            logger.warning(f"No keyword placement suggestions generated for brief {document_id}")
            return []

        return suggestions
    except Exception as e:
        logger.error(f"Error getting keyword placement suggestions: {str(e)}")
        # Return empty list on error, the parent function will handle this case
        return []


async def create_placements(
    document_id: int,
    suggestions: list[dict[str, Any]] | None = None,
    force: bool = False,
    only_missing: bool = False,
) -> int:
    """Create placement records from AI suggestions.

    Args:
        document_id: ID of the brief
        suggestions: list of keyword placement suggestions (if None, will be fetched)

    Returns:
        Number of placements created
    """
    logger.info(f"Creating placements for brief {document_id}")

    # Set up circuit breakers
    db_circuit = CircuitBreaker("db-placements-create")

    # If suggestions were not passed, fetch them
    if suggestions is None:
        try:
            logger.info(f"No suggestions provided to create_placements, fetching them for brief {document_id}")
            suggestions = await get_keyword_suggestions(document_id)
        except Exception as e:
            logger.error(f"Error fetching keyword suggestions: {str(e)}")
            return 0

    if not suggestions:
        logger.warning(f"No suggestions available for creating placements for brief {document_id}")
        return 0

    # Create placements with circuit breaker protection
    try:
        return await db_circuit.execute(
            _create_placements_internal,
            document_id,
            suggestions,
            force=force,
            only_missing=only_missing,
        )
    except Exception as e:
        error_type = type(e).__name__
        logger.error(f"Error creating placements: {error_type}: {str(e)}")

        if "Circuit" in error_type or "Circuit" in str(e):
            logger.warning("Database service unavailable when creating placements")
            return 0

        return 0


async def _create_placements_internal(
    document_id: int,
    suggestions: list[dict[str, Any]],
    force: bool = False,
    only_missing: bool = False,
) -> int:
    """Internal function to create placement records with optimized transaction pattern.

    Args:
        document_id: ID of the brief
        suggestions: list of keyword placement suggestions

    Returns:
        Number of placements created
    """
    placements_created = 0
    placements_deleted = 0

    async with optimized_transaction_pattern() as db:
        # Step 1: Get tracked pages with a single transaction
        async with db.begin():
            result = await db.execute(
                select(TrackedPage).where(TrackedPage.document_id == document_id, TrackedPage.is_deleted == False)
            )
            tracked_pages = result.scalars().all()

            if not tracked_pages:
                logger.warning(f"No tracked pages found for brief {document_id}")
                return 0

            tracked_page = tracked_pages[0]

            # Pre-fetch all headings and brief keywords to optimize
            heading_ids = [suggestion["headline_id"] for suggestion in suggestions]
            headings = {}

            if heading_ids:
                heading_result = await db.execute(select(SnapshotHeading).where(SnapshotHeading.id.in_(heading_ids)))
                headings = {h.id: h for h in heading_result.scalars().all()}

            # Get all unique keyword IDs
            keyword_ids = set()
            for suggestion in suggestions:
                keyword_ids.update(suggestion["suggestions"])

            brief_keywords = {}
            if keyword_ids:
                keyword_result = await db.execute(select(BriefKeyword).where(BriefKeyword.id.in_(keyword_ids)))
                brief_keywords = {kw.id: kw for kw in keyword_result.scalars().all()}

        # Step 2: Prepare placement records (without holding transaction)
        now = datetime.now(UTC)
        placements_to_create = []

        for suggestion in suggestions:
            heading_id = suggestion["headline_id"]
            heading = headings.get(heading_id)

            if not heading:
                logger.warning(f"Heading {heading_id} not found, skipping")
                continue

            # Process each keyword suggestion for this heading
            for position, keyword_id in enumerate(suggestion["suggestions"]):
                brief_keyword = brief_keywords.get(keyword_id)

                if not brief_keyword:
                    logger.warning(f"Brief keyword {keyword_id} not found, skipping")
                    continue

                # Create the placement object
                placements_to_create.append(
                    {
                        "brief_keyword_id": brief_keyword.id,
                        "snapshot_heading_id": heading.id,
                        "manual": False,  # AI-suggested
                        "tracked_page_id": tracked_page.id,
                        "keyword_id": brief_keyword.keyword_id,
                        "position": position,
                        "date": now,
                        "created_at": now,
                        "updated_at": now,
                    }
                )

        # Step 3: Batch create placements in a new transaction
        if placements_to_create:
            async with db.begin():
                if force and not only_missing:
                    # Delete existing placements for this brief and tracked page
                    delete_result = await db.execute(
                        select(Placement)
                        .join(TrackedPage, Placement.tracked_page_id == TrackedPage.id)
                        .where(
                            TrackedPage.document_id == document_id,
                            TrackedPage.id == tracked_page.id,
                        )
                    )
                    existing_placements = delete_result.scalars().all()

                    if existing_placements:
                        for placement in existing_placements:
                            await db.delete(placement)
                        placements_deleted = len(existing_placements)

                try:
                    # Use a more efficient bulk insert approach
                    # Process in batches to avoid PostgreSQL limitations
                    batch_size = 100
                    for i in range(0, len(placements_to_create), batch_size):
                        batch = placements_to_create[i : i + batch_size]

                        # Create using core SQLAlchemy for better performance
                        for placement_data in batch:
                            placement = Placement(**placement_data)
                            db.add(placement)
                            placements_created += 1

                except Exception as e:
                    logger.error(f"Error bulk inserting placements: {str(e)}")
                    # Re-raise to be caught by circuit breaker
                    raise
    if force and not only_missing:
        logger.info(
            f"Deleted {placements_deleted} existing placements for brief {document_id}"
        )
    logger.info(f"Successfully created {placements_created} placements for brief {document_id}")
    return placements_created


async def check_existing_placements(document_id: int, force: bool = False) -> bool:
    """Check if placements already exist for a brief.

    Args:
        document_id: ID of the brief
        force: If True, will delete existing placements

    Returns:
        bool: True if processing should continue, False if it should be skipped
    """
    logger.info(f"Checking existing placements for brief {document_id}, force={force}")

    # Set up circuit breaker for database operations
    db_circuit = CircuitBreaker("db-placements-check")

    try:
        # Use circuit breaker to protect against database failures
        return await db_circuit.execute(_check_existing_placements_internal, document_id, force)
    except Exception as e:
        error_type = type(e).__name__
        logger.error(f"Error checking existing placements: {error_type}: {str(e)}")

        if "Circuit" in error_type or "Circuit" in str(e):
            logger.warning("Database service unavailable when checking placements")
            # Default to continuing processing if we can't check
            return True

        # For other errors, also default to continuing
        return True


async def _check_existing_placements_internal(document_id: int, force: bool = False) -> bool:
    """Internal function to check existing placements with optimized transaction pattern.

    Args:
        document_id: ID of the brief
        force: If True, will delete existing placements

    Returns:
        bool: True if processing should continue, False if it should be skipped
    """
    async with optimized_transaction_pattern() as db:
        # Check if placements already exist
        async with db.begin():
            result = await db.execute(
                select(Placement)
                .join(TrackedPage, Placement.tracked_page_id == TrackedPage.id)
                .where(TrackedPage.document_id == document_id)
            )
            existing_placements = result.scalars().all()

            # Delete placements where the BriefKeyword.suggested is set to False
            delete_result = await db.execute(
                select(Placement)
                .join(BriefKeyword, Placement.brief_keyword_id == BriefKeyword.id)
                .join(TrackedPage, Placement.tracked_page_id == TrackedPage.id)
                .where(
                    TrackedPage.document_id == document_id,
                    BriefKeyword.suggested == False,
                )
            )

            existing_placements = delete_result.scalars().all()

            if existing_placements:
                for placement in existing_placements:
                    await db.delete(placement)
                placements_deleted = len(existing_placements)
                logger.info(
                    f"Deleted {placements_deleted} existing placements for brief {document_id}"
                )
        if not existing_placements:
            # No existing placements - continue processing
            return True

        if not force:
            # Placements exist and force is False - skip processing
            logger.info(f"Placements already exist for brief {document_id}, skipping (use force=True to override)")
            return False

        return True
