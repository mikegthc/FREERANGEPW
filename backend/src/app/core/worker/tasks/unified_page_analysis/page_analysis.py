"""Page content analysis functions.

This module contains functions for analyzing page content and snapshots.
"""

import asyncio
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any, cast

from arq.worker import Worker
from bs4 import BeautifulSoup, Tag
from loguru import logger

from src.app.core.utils.common import get_nested

from .content_analyzer import ContentAnalyzer
from .snapshot_processing import (
    fetch_snapshot_data,
    mark_snapshot_analysis_failed,
    update_snapshot_with_analysis,
)


async def analyze_page_content(
    html_content: str,
    cleaned_html_content: str,
    url: str,
    snapshot_id: int,
    page_type: str = "tracked_page",
) -> dict[str, Any]:
    """Analyze page content and extract structured information.

    Args:
        html_content: HTML content to analyze
        cleaned_html_content: Cleaned HTML content
        url: URL of the page
        snapshot_id: ID of the snapshot
        page_type: Type of page ('tracked_page' or 'competitor_page')

    Returns:
        dict[str, Any]: Content analysis results
    """
    logger.info(f"Analyzing content for {page_type} snapshot {snapshot_id}")

    try:
        # Create analyzer instance
        analyzer = ContentAnalyzer(html_content, cleaned_html_content, url)

        # Run analyses with timeouts to prevent hanging on malformed content
        try:
            structured_data = await asyncio.wait_for(
                asyncio.to_thread(analyzer.analyze_structured_data),
                timeout=60.0,  # 60 second timeout
            )
        except (TimeoutError, Exception) as e:
            logger.warning(f"Error or timeout analyzing structured data: {str(e)}")
            structured_data = {
                "schemas_found": [],
                "by_type": {},
                "counts": {"json_ld": 0, "microdata": 0, "rdfa": 0, "opengraph": 0},
                "summary": {"total_schemas": 0, "schema_types": [], "implementation_counts": {}},
            }

        try:
            visual_elements = await asyncio.wait_for(
                asyncio.to_thread(analyzer.analyze_visual_elements),
                timeout=30.0,  # 30 second timeout
            )
        except (TimeoutError, Exception) as e:
            logger.warning(f"Error or timeout analyzing visual elements: {str(e)}")
            visual_elements = {
                "images": {"count": 0, "details": [], "with_alt": 0, "lazy_loaded": 0},
                "tables": {"count": 0, "details": [], "responsive": 0},
                "links": {
                    "internal_count": 0,
                    "external_count": 0,
                    "internal_links": [],
                    "external_links": [],
                    "nofollow_count": 0,
                },
                "media": {"video": 0, "audio": 0, "iframe": 0, "svg": 0},
            }

        try:
            cta_positions = await asyncio.wait_for(
                asyncio.to_thread(analyzer.find_cta_positions),
                timeout=30.0,  # 30 second timeout
            )
        except (TimeoutError, Exception) as e:
            logger.warning(f"Error or timeout finding CTA positions: {str(e)}")
            cta_positions = []

        try:
            faq_analysis = await asyncio.wait_for(
                asyncio.to_thread(analyzer.analyze_faqs),
                timeout=30.0,  # 30 second timeout
            )
        except (TimeoutError, Exception) as e:
            logger.warning(f"Error or timeout analyzing FAQs: {str(e)}")
            faq_analysis = {"count": 0, "faqs": [], "has_schema_markup": False, "sources": {"schema": 0, "html": 0}}

        # Calculate word count and text/HTML ratio
        text_content = analyzer.cleaned_soup.get_text(strip=True)
        word_count = len(text_content.split())
        text_html_ratio = (
            len(text_content) / len(cleaned_html_content)
            if cleaned_html_content
            else None
        )

        # Count headings
        heading_counts = {
            f"h{i}_count": len(analyzer.cleaned_soup.find_all(f"h{i}"))
            for i in range(1, 7)
        }

        # Extract meta tags
        meta_description = analyzer.raw_soup.find("meta", {"name": "description"})
        meta_robots = analyzer.raw_soup.find("meta", {"name": "robots"})
        canonical_url = analyzer.raw_soup.find("link", {"rel": "canonical"})
        meta_tags = {
            "title": (
                analyzer.raw_soup.title.string if analyzer.raw_soup.title else None
            ),
            "description": (
                meta_description["content"]
                if isinstance(meta_description, Tag)
                else None
            ),
            "robots": (
                meta_robots["content"] if isinstance(meta_robots, Tag) else None
            ),
            "canonical": (
                canonical_url["href"] if isinstance(canonical_url, Tag) else None
            ),
        }

        # Count resources
        resource_counts = {
            "scripts": len(analyzer.raw_soup.find_all("script")),
            "stylesheets": len(
                analyzer.raw_soup.find_all("link", {"rel": "stylesheet"})
            ),
            "images": len(analyzer.cleaned_soup.find_all("img")),
            "fonts": len(
                analyzer.raw_soup.find_all(
                    "link", {"rel": ["preload", "stylesheet"], "as": "font"}
                )
            ),
        }

        # Store all analysis data in the structured format
        analysis_data = {
            "version": "1.0",
            "analyzed_at": datetime.now(UTC).isoformat(),
            "structured_data": {
                "schemas_found": structured_data["schemas_found"],
                "by_type": structured_data["by_type"],
                "counts": structured_data["counts"],
                "summary": structured_data["summary"],
            },
            "content_elements": {
                "faqs": {
                    "count": faq_analysis["count"],
                    "items": faq_analysis["faqs"],
                    "has_schema_markup": faq_analysis["has_schema_markup"],
                },
                "images": {
                    "count": visual_elements["images"]["count"],
                    "with_alt": visual_elements["images"]["with_alt"],
                    "details": visual_elements["images"]["details"],
                },
                "tables": {
                    "count": visual_elements["tables"]["count"],
                    "with_headers": len([t for t in visual_elements["tables"]["details"] if t["has_header"]]),
                    "details": visual_elements["tables"]["details"],
                },
                "links": {
                    "internal_count": visual_elements["links"]["internal_count"],
                    "external_count": visual_elements["links"]["external_count"],
                    "internal_links": visual_elements["links"]["internal_links"],
                    "external_links": visual_elements["links"]["external_links"],
                },
                "ctas": {"count": len(cta_positions), "items": cta_positions},
            },
            "seo_metrics": {
                "text_html_ratio": text_html_ratio,
                "word_count": word_count,
                "heading_structure": heading_counts,
                "meta_tags": meta_tags,
            },
            "performance_metrics": {"page_size": len(html_content), "resource_counts": resource_counts},
        }

        return analysis_data

    except Exception as e:
        logger.error(f"Error analyzing content for {page_type} snapshot {snapshot_id}: {str(e)}")
        # Return basic error analysis
        return {"version": "1.0", "analyzed_at": datetime.now(UTC).isoformat(), "error": str(e), "status": "failed"}


async def analyze_snapshot(ctx: Worker | dict[str, Any], snapshot_id: int) -> str:
    """Analyze page snapshot content and extract headings in a single operation. Works with both PageSnapshot and
    CompetitorSnapshot.

    This unified function combines:
    1. Page content analysis (schema, links, images, etc.)
    2. Heading extraction and storage

    Args:
        ctx: Worker context or context dictionary
        snapshot_id: ID of the snapshot to analyze

    Returns:
        str: Success message
    """
    logger.info(f"Starting unified content analysis [snapshot_id={snapshot_id}]")

    # Initialize variables we'll need
    raw_html = None
    cleaned_html = None
    url = None
    is_competitor = False
    snapshot_type = None
    analysis_results = None
    headings_data = []
    soup = None

    # Step 1: Fetch the snapshot and extract necessary data
    # Use a single function call with one session to get everything we need
    try:
        fetch_result = await fetch_snapshot_data(snapshot_id)
        if isinstance(fetch_result, str):
            # Error message was returned
            return fetch_result

        # Extract the returned data
        raw_html = fetch_result["raw_html"]
        cleaned_html = fetch_result["cleaned_html"]
        url = fetch_result["url"]
        is_competitor = fetch_result["is_competitor"]
        snapshot_type = "competitor_page" if is_competitor else "tracked_page"

    except Exception as e:
        logger.error(f"Failed to fetch snapshot data: {str(e)}", exc_info=True)
        return f"Error fetching snapshot data: {str(e)}"

    # Step 2: Analyze content without any session
    try:
        # Analyze content
        analysis_results = await analyze_page_content(
            raw_html, cleaned_html, url, snapshot_id, snapshot_type
        )

        # Parse HTML for headings
        if is_competitor:
            logger.info(f"Extracting headings for competitor snapshot {snapshot_id}")
            soup = BeautifulSoup(raw_html, "html.parser")
        else:
            logger.info(f"Extracting headings for tracked snapshot {snapshot_id}")
            soup = BeautifulSoup(cleaned_html, "html.parser")

        position = 0
        for tag in cast(
            Iterable[Tag], soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])
        ):
            # Skip empty headings
            text = tag.get_text(strip=True)
            if not text:
                continue

            # Get heading level from tag name
            level = int(tag.name[1])

            # Store heading data
            headings_data.append(
                {
                    "level": level,
                    "text": text[:255],  # Truncate to fit in String column
                    "position": position,
                }
            )
            position += 1
    except Exception as e:
        logger.error(f"Failed to analyze content: {str(e)}", exc_info=True)
        return f"Error analyzing content: {str(e)}"

    # Step 3: Update the database with our analysis results
    try:
        # Capture the results of the update operation
        update_result = await update_snapshot_with_analysis(snapshot_id, is_competitor, analysis_results, headings_data)
        if isinstance(update_result, str) and update_result.startswith("Error"):
            return update_result
    except Exception as e:
        logger.error(f"Failed to update snapshot with analysis: {str(e)}", exc_info=True)
        # Try to set the error status
        await mark_snapshot_analysis_failed(snapshot_id, is_competitor, str(e))
        return f"Error updating snapshot with analysis: {str(e)}"

    # Step 4: Log analysis results summary
    try:
        # Only log if analysis was successful
        page_type = "competitor" if is_competitor else "tracked"
        logger.info(f"Successfully analyzed {page_type} snapshot {snapshot_id}")
        logger.info(f"Content Analysis Summary for {url}:")
        logger.info(f"- Word Count: {get_nested(analysis_results, ['seo_metrics', 'word_count'], 0)}")
        logger.info(f"- Headings: {len(headings_data)}")

        image_count = get_nested(analysis_results, ["content_elements", "images", "count"], 0)
        with_alt = get_nested(analysis_results, ["content_elements", "images", "with_alt"], 0)
        logger.info(f"- Images: {image_count} ({with_alt} with alt text)")

        internal = get_nested(analysis_results, ["content_elements", "links", "internal_count"], 0)
        external = get_nested(analysis_results, ["content_elements", "links", "external_count"], 0)
        logger.info(f"- Links: {internal} internal, {external} external")

        faq_count = get_nested(analysis_results, ["content_elements", "faqs", "count"], 0)
        logger.info(f"- FAQs: {faq_count}")

        cta_count = get_nested(analysis_results, ["content_elements", "ctas", "count"], 0)
        logger.info(f"- CTAs: {cta_count}")

        schemas: list[str] = get_nested(analysis_results, ["structured_data", "schemas_found"], [])
        logger.info(f"- Schema.org types: {', '.join(schemas) or 'None'}")
    except Exception as e:
        # Logging errors shouldn't affect the overall success
        logger.error(f"Error logging analysis results: {str(e)}")

    # Return success
    return f"Successfully analyzed {page_type} page snapshot {snapshot_id} with {len(headings_data)} headings"
