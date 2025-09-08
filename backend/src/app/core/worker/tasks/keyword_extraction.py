"""Simplified helper functions for keyword extraction refactoring."""

import logging
from datetime import UTC, datetime
from typing import Any

from arq.connections import ArqRedis

from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.utils.redis_helpers import update_task_status
from src.app.models.seo import CompetitorAnalysis, KeywordAnalysis

logger = logging.getLogger(__name__)


async def _process_keyword_analysis_extraction(
    redis: ArqRedis, document_id: int, force: bool, task_key: str, doc_context: dict
) -> dict[str, Any]:
    """Handle keyword extraction for KeywordAnalysis documents.

    This processes selected competitors from SERP results and extracts keywords.
    """
    try:
        logger.info(f"Processing keyword extraction for KeywordAnalysis {document_id}")

        # Update progress
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=10,
            task_name="keyword_extraction",
        )

        focus_keyword = doc_context.get("focus_keyword")
        if not focus_keyword:
            logger.warning(f"No focus keyword found for KeywordAnalysis {document_id}")
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="completed",
                progress=100,
                task_name="keyword_extraction",
                result={"keywords": [], "focus_keyword": None},
            )
            return {"keywords": [], "focus_keyword": None, "status": "no_focus_keyword"}

        # Get the KeywordAnalysis document and check for selected competitors
        async with optimized_transaction_pattern() as session:
            ka = await session.get(KeywordAnalysis, document_id)
            if not ka:
                logger.error(f"KeywordAnalysis {document_id} not found")
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="failed",
                    progress=100,
                    task_name="keyword_extraction",
                    result={"error": "Document not found"},
                )
                return {"error": "Document not found", "status": "error"}

            selected_competitors = []
            if ka.analysis_metadata and "selected_competitors" in ka.analysis_metadata:
                selected_competitors = ka.analysis_metadata["selected_competitors"]
                logger.info(
                    f"Found {len(selected_competitors)} selected competitors for KeywordAnalysis {document_id}"
                )
            else:
                logger.warning(
                    f"No selected competitors found for KeywordAnalysis {document_id}, using focus keyword only"
                )

            # Update progress
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="running",
                progress=30,
                task_name="keyword_extraction",
            )

            # Start with focus keyword
            keywords = [focus_keyword]

            # If we have selected competitors, we could scrape them for more keywords
            # For now, we'll store the competitor information and use focus keyword
            # Future enhancement: scrape competitor pages and extract keywords

            competitor_keywords = []
            if selected_competitors:
                logger.info(
                    f"Processing {len(selected_competitors)} selected competitors for keyword extraction"
                )
                # This is where we would implement competitor content scraping
                # For now, we'll just add some related keywords based on competitor domains
                for competitor in selected_competitors:
                    domain = competitor.get("domain", "")
                    # Simple keyword generation based on domain (placeholder)
                    if domain:
                        competitor_keywords.append(f"{focus_keyword} {domain}")

                keywords.extend(
                    competitor_keywords[:5]
                )  # Limit to 5 additional keywords

            # Update progress
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="running",
                progress=70,
                task_name="keyword_extraction",
            )

            # Store results in analysis_metadata
            if not ka.analysis_metadata:
                ka.analysis_metadata = {}

            ka.analysis_metadata["keyword_extraction"] = {
                "focus_keyword": focus_keyword,
                "extracted_keywords": keywords,
                "competitor_count": len(selected_competitors),
                "extraction_method": (
                    "competitor_based" if selected_competitors else "focus_keyword_only"
                ),
                "completed_at": str(datetime.now(UTC)),
            }

            # Clean up non-selected competitors if any exist in SERP results
            if ka.analysis_metadata.get("serp_search", {}).get("results"):
                # Keep only selected competitor results
                if selected_competitors:
                    selected_urls = {comp.get("url") for comp in selected_competitors}
                    original_results = ka.analysis_metadata["serp_search"]["results"]
                    filtered_results = [
                        result
                        for result in original_results
                        if result.get("link") in selected_urls
                    ]
                    ka.analysis_metadata["serp_search"]["results"] = filtered_results
                    logger.info(
                        f"Cleaned up SERP results, kept {len(filtered_results)} selected competitors"
                    )

            await session.commit()

        # Complete the task
        result = {
            "keywords": keywords,
            "focus_keyword": focus_keyword,
            "competitor_count": len(selected_competitors),
            "status": "completed",
        }

        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="completed",
            progress=100,
            task_name="keyword_extraction",
            result=result,
        )

        logger.info(f"Completed keyword extraction for KeywordAnalysis {document_id}")
        return result

    except Exception as e:
        logger.error(
            f"Error in keyword extraction for KeywordAnalysis {document_id}: {e}"
        )
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="failed",
            progress=100,
            task_name="keyword_extraction",
            result={"error": str(e)},
        )
        return {"error": str(e), "status": "error"}


async def _process_competitor_analysis_extraction(
    redis: ArqRedis, document_id: int, force: bool, task_key: str, doc_context: dict
) -> dict[str, Any]:
    """Handle keyword extraction for CompetitorAnalysis documents."""
    try:
        logger.info(
            f"Processing keyword extraction for CompetitorAnalysis {document_id}"
        )

        # Update progress
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=10,
            task_name="keyword_extraction",
        )

        focus_keyword = doc_context.get("focus_keyword")
        if not focus_keyword:
            logger.warning(
                f"No focus keyword found for CompetitorAnalysis {document_id}"
            )
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="completed",
                progress=100,
                task_name="keyword_extraction",
                result={"keywords": [], "focus_keyword": None},
            )
            return {"keywords": [], "focus_keyword": None, "status": "no_focus_keyword"}

        # For CompetitorAnalysis, we could extract keywords from competitor content in the future
        # For now, just use the focus keyword
        keywords = [focus_keyword]

        # Update progress
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=50,
            task_name="keyword_extraction",
        )

        # Store result in analysis_metadata
        async with optimized_transaction_pattern() as session:
            ca = await session.get(CompetitorAnalysis, document_id)
            if ca:
                if not ca.analysis_metadata:
                    ca.analysis_metadata = {}

                ca.analysis_metadata["keyword_extraction"] = {
                    "focus_keyword": focus_keyword,
                    "extracted_keywords": keywords,
                    "extraction_method": "focus_keyword_based",
                    "completed_at": str(datetime.now(UTC)),
                    "note": "Future enhancement: extract from competitor content",
                }
                await session.commit()

        # Complete the task
        result = {
            "keywords": keywords,
            "focus_keyword": focus_keyword,
            "extraction_method": "focus_keyword_based",
            "status": "completed",
        }

        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="completed",
            progress=100,
            task_name="keyword_extraction",
            result=result,
        )

        logger.info(
            f"Completed keyword extraction for CompetitorAnalysis {document_id}"
        )
        return result

    except Exception as e:
        logger.error(
            f"Error in keyword extraction for CompetitorAnalysis {document_id}: {e}"
        )
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="failed",
            progress=0,
            task_name="keyword_extraction",
            error=str(e),
        )
        raise
