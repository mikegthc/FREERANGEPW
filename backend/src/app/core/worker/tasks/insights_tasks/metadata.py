"""Metadata update functions.

This module contains functions for updating brief metadata with AI insights.
"""

from datetime import UTC, datetime
from typing import Any

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.utils.circuit_breaker import CircuitBreaker
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.models.seo import Brief

from .data_fetching import fetch_document_basic_data, fetch_keyword_and_heading_data
from .keyword_placement import KeywordPlacementAnalyzer


async def update_ai_insights_metadata(
    document_id: int,
    tracked_page_insights: dict[str, Any] | None = None,
    competitor_insights: dict[str, Any] | None = None,
    performance_insights: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Update brief metadata with AI insights information.

    Args:
        document_id: ID of the brief
        tracked_page_insights: Results of tracked page insights
        competitor_insights: Results of competitor insights
        performance_insights: Results of performance insights

    Returns:
        dict[str, Any]: Updated metadata
    """
    logger.info(f"Updating AI insights metadata for brief {document_id}")

    # Default empty values if not provided
    tracked_page_insights = tracked_page_insights or {}
    competitor_insights = competitor_insights or {}
    performance_insights = performance_insights or {}

    # Create circuit breaker for database operations
    circuit_breaker = CircuitBreaker("db-metadata-update")

    try:
        return await circuit_breaker.execute(
            _update_brief_metadata, document_id, tracked_page_insights, competitor_insights, performance_insights
        )
    except Exception as e:
        error_type = type(e).__name__
        logger.error(f"Error updating brief metadata: {error_type}: {str(e)}")

        if "Circuit" in error_type or "Circuit" in str(e):
            return {"status": "error", "message": f"Database service unavailable: {str(e)}"}

        return {"status": "error", "message": str(e)}


async def _update_brief_metadata(
    document_id: int,
    tracked_page_insights: dict[str, Any],
    competitor_insights: dict[str, Any],
    performance_insights: dict[str, Any],
) -> dict[str, Any]:
    """Update brief metadata with AI insights information using optimized transaction pattern.

    Args:
        document_id: ID of the brief
        tracked_page_insights: Results of tracked page insights
        competitor_insights: Results of competitor insights
        performance_insights: Results of performance insights

    Returns:
        dict[str, Any]: Updated metadata
    """
    async with optimized_transaction_pattern() as session:
        # Step 1: Query with short transaction
        async with session.begin():
            brief = await session.get(Brief, document_id)
            if not brief:
                logger.error(f"Brief {document_id} not found when updating insights")
                return {"status": "error", "message": f"Brief {document_id} not found"}

        # Step 2: Prepare metadata
        existing_metadata = brief.analysis_metadata or {}

        # Count completed insights
        tracked_pages_count = len(tracked_page_insights.get("results", {}))
        competitors_count = len(competitor_insights.get("results", {}))
        performance_status = "completed" if performance_insights.get("status") == "success" else "failed"

        # Create summary
        insights_summary = {
            "tracked_pages": tracked_pages_count,
            "competitors": competitors_count,
            "performance": performance_status,
            "completed_at": datetime.now(UTC).isoformat(),
        }

        # Update metadata with insights summary
        metadata = {
            **existing_metadata,
            "ai_insights_completed_at": datetime.now(UTC).isoformat(),
            "ai_insights_summary": insights_summary,
        }

        # Step 3: Update with new transaction
        async with session.begin():
            brief = await session.get(Brief, document_id)
            if not brief:
                logger.error(f"Brief {document_id} not found when updating insights metadata")
                return {"status": "error", "message": f"Brief {document_id} not found"}

            brief.analysis_metadata = metadata

        return {"status": "success", "insights_summary": insights_summary}


async def get_keyword_placements(document_id: int, db: AsyncSession) -> list[dict[str, Any]]:
    """Get keyword placement suggestions for a brief.

    Args:
        document_id: ID of the brief
        db: Database session

    Returns:
        list of keyword placement suggestions
    """
    # Get keyword and heading data
    keyword_data, heading_data, _ = await fetch_keyword_and_heading_data(document_id)

    if not keyword_data:
        logger.warning(f"No keywords found for brief {document_id}")
        return []

    if not heading_data:
        logger.warning(f"No headings found for brief {document_id}")
        return []

    tracked_page_url, language, focus_keyword, focus_keyword_intents = (
        await fetch_document_basic_data(document_id, db)
    )

    # Get AI suggestions
    analyzer = KeywordPlacementAnalyzer()
    suggestions = await analyzer.analyze_keyword_placements(
        keyword_data,
        heading_data,
        tracked_page_url=tracked_page_url,
        language=language,
        focus_keyword=focus_keyword,
        focus_keyword_intents=focus_keyword_intents,
    )
    return suggestions
