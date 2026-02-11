"""
Module: competitor_tasks.py
Contains functions:
  - competitor_page_scrape
  - analyze_competitor_content
  - generate_competitor_insights
  - process_competitor_insights
moved from functions.py and older competitor tasks files.
"""

import asyncio
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, cast
from urllib.parse import urlparse

import httpx
from arq.connections import ArqRedis
from arq.worker import Retry, Worker
from bs4 import Tag
from langfuse import observe, get_client as get_langfuse_client
from loguru import logger
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from src.app.core.utils.common import get_nested
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.utils.markdown import normalise_markdown
from src.app.core.utils.redis_helpers import safe_hgetall, safe_hmset
from src.app.core.utils.task_helpers import execute_batch_tasks_with_progress
from src.app.core.worker.constants import RETRY_DELAY, WAIT_TIMEOUT, queue_name
from src.app.core.worker.db import get_db_session
from src.app.core.worker.tasks.unified_page_analysis import ContentAnalyzer
from src.app.core.worker.utils import (
    check_snapshot_age,
    get_deterministic_job_id,
    wait_for_job_with_timeout, enqueue_job_with_observability_meta,
)
from src.app.models.seo import Brief
from src.app.models.serp import BriefCompetitor, CompetitorPage, CompetitorSnapshot
from src.app.services.ai_service import AIService, CompetitorInsightRequest
from src.app.services.firecrawl import FirecrawlService


def _extract_domain(url: str) -> str:
    """Extract domain from URL."""
    try:
        parsed = urlparse(url)
        return parsed.netloc or url
    except Exception:
        return url


@observe(
    name="competitor_page_scrape",
    as_type="span",
    capture_input=False,
    capture_output=False
)
async def competitor_page_scrape(ctx: Mapping[str, Any], competitor_page_id: int, force: bool = False) -> str:
    """Scrape a competitor page and store the result.

    Args:
        ctx: ARQ worker context
        competitor_page_id: ID of the competitor page to scrape
        force: If True, force reprocessing even if already done

    Returns:
        str: Result message in format 'success|snapshot_id' or error message
    """
    logger.info(f"Scraping competitor page {competitor_page_id} with force={force}")

    try:
        async with get_db_session() as session:
            async with session.begin():
                # Check if page exists and needs updating
                should_skip, existing_snapshot = await check_snapshot_age(competitor_page_id, session, logger)

                if should_skip:
                    if existing_snapshot and existing_snapshot.analysis_status != "completed":
                        redis = ctx["redis"]
                        # Use unique job ID for analysis
                        job_id = f"analyze_content_{existing_snapshot.id}_{int(datetime.now(UTC).timestamp())}"
                        await enqueue_job_with_observability_meta(
                            redis,
                            "analyze_competitor_content",
                            existing_snapshot.id,
                            _queue_name=queue_name,
                            _job_id=job_id,
                        )
                        logger.info(
                            f"Queued analysis for existing snapshot [snapshot_id={existing_snapshot.id}, job_id={job_id}]"
                        )
                    if existing_snapshot is not None:
                        return f"Competitor page {competitor_page_id} snapshot is still fresh|{existing_snapshot.id}"
                    else:
                        return f"Competitor page {competitor_page_id} has no existing snapshot to analyze"

                competitor_page = await session.get(CompetitorPage, competitor_page_id)
                if not competitor_page:
                    raise ValueError(f"CompetitorPage with id {competitor_page_id} not found")

                # Use Firecrawl service to scrape the page
                firecrawl_service = FirecrawlService()
                now = datetime.now(UTC)

                # Get brief country and language if available
                country = None
                language = None
                # We need to get the brief through the BriefCompetitor relationship
                brief_competitor_result = await session.execute(
                    select(BriefCompetitor)
                    .where(BriefCompetitor.competitor_page_id == competitor_page.id)
                    .options(joinedload(BriefCompetitor.document))
                    .order_by(BriefCompetitor.created_at.desc())
                    .limit(1)
                )
                brief_competitor = brief_competitor_result.scalar_one_or_none()

                if brief_competitor and brief_competitor.brief:
                    # Use the country and language objects directly
                    country = brief_competitor.brief.country
                    language = brief_competitor.brief.language
                    logger.info(
                        f"Using brief country: {country.name if hasattr(country, 'name') else country} and language: {language.name if hasattr(language, 'name') else language} for competitor page scraping"
                    )

                try:
                    response = await firecrawl_service.scrape_url(
                        competitor_page.url, origin_country=country, language=language
                    )
                    if not response or not response.get("success"):
                        error_msg = response.get("error", "Unknown scraping error") if response else "Empty response"
                        logger.error(f"❌ Failed to scrape page {competitor_page.url}: {error_msg}")

                        # Create failed snapshot
                        snapshot = CompetitorSnapshot(
                            competitor_page_id=competitor_page_id,
                            scraped_at=now,
                            raw_html="",
                            cleaned_html="",
                            markdown_content="",
                            content_hash="",
                            status="failed",
                            error_message=error_msg,
                            page_metadata={
                                "error": error_msg,
                                "scraped_at": now.isoformat(),
                            },
                            created_at=now,
                            updated_at=now,
                        )
                        session.add(snapshot)
                        await session.flush()
                        return f"Failed to scrape competitor page {competitor_page_id}: {error_msg}|{snapshot.id}"

                    data = response.get("data", {})
                    raw_html = data.get("rawHtml", "")
                    cleaned_html = data.get("html", "")
                    markdown = data.get("markdown", "")
                    if markdown:
                        # Normalize markdown content
                        markdown = normalise_markdown(markdown)

                    if not raw_html or not cleaned_html:
                        error_msg = "Empty HTML content in response"
                        logger.error(f"❌ {error_msg} for {competitor_page.url}")
                        raise Retry(defer=RETRY_DELAY)

                    logger.info(f"Successfully scraped page {competitor_page.url}")

                    # Create snapshot with successful scrape data
                    snapshot = CompetitorSnapshot(
                        competitor_page_id=competitor_page_id,
                        scraped_at=now,
                        raw_html=raw_html,
                        cleaned_html=cleaned_html,
                        markdown_content=markdown,
                        content_hash=str(hash(cleaned_html)),
                        status="completed",
                        error_message=None,
                        page_metadata={
                            "links": data.get("links", []),
                            "warnings": data.get("warning"),
                            "llm_extraction": data.get("llm_extraction"),
                            "screenshot": data.get("screenshot"),
                            "additional_screenshots": get_nested(
                                data, ["actions", "screenshots"], []
                            ),
                            "metadata": data.get("metadata", {}),
                            "scraped_at": now.isoformat(),
                        },
                        created_at=now,
                        updated_at=now,
                    )
                    session.add(snapshot)
                    await session.flush()  # Get the snapshot ID

                    # Update competitor page metadata
                    competitor_page.page_metadata = {
                        **(competitor_page.page_metadata or {}),
                        "last_scrape": {"timestamp": now.isoformat(), "status": "success", "snapshot_id": snapshot.id},
                    }

                    return f"Successfully created snapshot for competitor page {competitor_page_id}|{snapshot.id}"

                except (httpx.ReadTimeout, httpx.ConnectTimeout) as e:
                    logger.warning(f"⚠️ Timeout scraping [url={competitor_page.url}]: {str(e)}")
                    raise Retry(defer=RETRY_DELAY)
                except httpx.NetworkError as e:
                    logger.warning(f"⚠️ Network error scraping [url={competitor_page.url}]: {str(e)}")
                    raise Retry(defer=RETRY_DELAY)
                except Exception as e:
                    logger.exception(f"❌ Scraping failed [url={competitor_page.url}]: {str(e)}")
                    raise

    except (httpx.ReadTimeout, httpx.ConnectTimeout, httpx.NetworkError) as e:
        logger.warning(
            f"⚠️ Retryable error in competitor page scrape [competitor_page_id={competitor_page_id}]: {str(e)}"
        )
        raise Retry(defer=RETRY_DELAY)
    except Exception as e:
        logger.exception(f"❌ Error in competitor page scrape [competitor_page_id={competitor_page_id}]: {str(e)}")
        raise


@observe(
    name="analyze_competitor_content",
    as_type="span",
    capture_input=False,
    capture_output=False
)
async def analyze_competitor_content(ctx: Worker, snapshot_id: int) -> str:
    """Analyze the content of a competitor snapshot.

    Args:
        ctx: ARQ worker context
        snapshot_id: The ID of the competitor snapshot to analyze
    """
    logger.info(f"Starting content analysis [snapshot_id={snapshot_id}]")

    try:
        async with get_db_session() as session:
            async with session.begin():
                # Get the snapshot
                result_cs = await session.execute(
                    select(CompetitorSnapshot).where(CompetitorSnapshot.id == snapshot_id)
                )
                snapshot = result_cs.scalar_one_or_none()

                if not snapshot:
                    raise ValueError(f"Snapshot {snapshot_id} not found")

                # Get the competitor page for the URL
                result_cp = await session.execute(
                    select(CompetitorPage).where(CompetitorPage.id == snapshot.competitor_page_id)
                )
                competitor_page = result_cp.scalar_one_or_none()

                if not competitor_page:
                    raise ValueError(f"Competitor page not found for snapshot {snapshot_id}")

                try:
                    # Create analyzer instance
                    analyzer = ContentAnalyzer(
                        snapshot.raw_html, snapshot.cleaned_html, competitor_page.url
                    )

                    # Run analyses
                    structured_data = analyzer.analyze_structured_data()
                    visual_elements = analyzer.analyze_visual_elements()
                    cta_positions = analyzer.find_cta_positions()
                    faq_analysis = analyzer.analyze_faqs()

                    # Calculate word count and text/HTML ratio
                    text_content = analyzer.cleaned_soup.get_text(strip=True)
                    word_count = len(text_content.split())
                    text_html_ratio = (
                        len(text_content) / len(snapshot.cleaned_html)
                        if snapshot.cleaned_html
                        else None
                    )

                    # Count headings
                    heading_counts = {
                        f"h{i}_count": len(analyzer.cleaned_soup.find_all(f"h{i}"))
                        for i in range(1, 7)
                    }

                    # Extract meta tags
                    meta_description = cast(
                        Tag | None,
                        analyzer.raw_soup.find("meta", {"name": "description"}),
                    )
                    meta_robots = cast(
                        Tag | None, analyzer.raw_soup.find("meta", {"name": "robots"})
                    )
                    link_canonical = cast(
                        Tag | None, analyzer.raw_soup.find("link", {"rel": "canonical"})
                    )
                    meta_tags = {
                        "title": (
                            analyzer.raw_soup.title.string
                            if analyzer.raw_soup.title
                            else None
                        ),
                        "description": (
                            meta_description["content"] if meta_description else None
                        ),
                        "robots": (meta_robots["content"] if meta_robots else None),
                        "canonical": (
                            link_canonical["href"] if link_canonical else None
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

                    # Store all analysis data in the new structured format
                    snapshot.content_analysis = {
                        "version": "1.0",
                        "analyzed_at": datetime.now(UTC).isoformat(),
                        "structured_data": {
                            "schemas_found": get_nested(
                                structured_data, ["schemas_found"], []
                            ),
                            "by_type": get_nested(structured_data, ["by_type"], {}),
                            "counts": get_nested(
                                structured_data,
                                ["counts"],
                                {
                                    "json_ld": 0,
                                    "microdata": 0,
                                    "rdfa": 0,
                                    "opengraph": 0,
                                },
                            ),
                            "summary": get_nested(
                                structured_data,
                                ["summary"],
                                {
                                    "total_schemas": 0,
                                    "schema_types": [],
                                    "implementation_counts": {},
                                },
                            ),
                        },
                        "content_elements": {
                            "faqs": {
                                "count": get_nested(faq_analysis, ["count"], 0),
                                "items": get_nested(faq_analysis, ["faqs"], []),
                                "has_schema_markup": get_nested(
                                    faq_analysis, ["has_schema_markup"], False
                                ),
                            },
                            "images": {
                                "count": get_nested(
                                    visual_elements, ["images", "count"], 0
                                ),
                                "with_alt": get_nested(
                                    visual_elements, ["images", "with_alt"], 0
                                ),
                                "details": get_nested(
                                    visual_elements, ["images", "details"], []
                                ),
                            },
                            "tables": {
                                "count": get_nested(
                                    visual_elements, ["tables", "count"], 0
                                ),
                                "with_headers": sum(
                                    1
                                    for t in get_nested(
                                        visual_elements,
                                        ["tables", "details"],
                                        cast(list[dict[str, Any]], []),
                                    )
                                    if t.get("has_header", False)
                                ),
                                "details": get_nested(
                                    visual_elements, ["tables", "details"], []
                                ),
                            },
                            "links": {
                                "internal_count": get_nested(
                                    visual_elements, ["links", "internal_count"], 0
                                ),
                                "external_count": get_nested(
                                    visual_elements, ["links", "external_count"], 0
                                ),
                                "internal_links": get_nested(
                                    visual_elements, ["links", "internal_links"], []
                                ),
                                "external_links": get_nested(
                                    visual_elements, ["links", "external_links"], []
                                ),
                            },
                            "ctas": {
                                "count": (
                                    len(cta_positions)
                                    if isinstance(cta_positions, list)
                                    else 0
                                ),
                                "items": (
                                    cta_positions
                                    if isinstance(cta_positions, list)
                                    else []
                                ),
                                "by_section": {},  # Group CTAs by section if needed
                            },
                        },
                        "seo_metrics": {
                            "text_html_ratio": text_html_ratio,
                            "word_count": word_count,
                            "heading_structure": heading_counts,
                            "keyword_density": {},  # To be filled by keyword analysis
                            "meta_tags": meta_tags,
                        },
                        "performance_metrics": {
                            "load_time": None,  # Would need real browser data
                            "page_size": (
                                len(snapshot.cleaned_html)
                                if snapshot.cleaned_html
                                else 0
                            ),
                            "resource_counts": resource_counts,
                        },
                    }

                    snapshot.analysis_status = "completed"
                    snapshot.analyzed_at = datetime.now(UTC)

                    logger.info(f"Successfully analyzed content for snapshot {snapshot_id}")

                    # Log some key metrics
                    logger.info(f"Content Analysis Summary for {competitor_page.url}:")
                    logger.info(f"- Word Count: {word_count}")
                    logger.info(
                        f"- Images: {visual_elements['images']['count']} ({visual_elements['images']['with_alt']} with alt text)"
                    )
                    logger.info(
                        f"- Links: {visual_elements['links']['internal_count']} internal, {visual_elements['links']['external_count']} external"
                    )
                    logger.info(f"- FAQs: {faq_analysis['count']}")
                    logger.info(f"- CTAs: {len(cta_positions)}")
                    logger.info(f"- Schema.org types: {', '.join(structured_data['schemas_found'])}")

                    return f"Successfully analyzed content for snapshot {snapshot_id}"

                except Exception as e:
                    snapshot.analysis_status = "failed"
                    error_message = f"Content analysis failed: {str(e)}"
                    snapshot.error_message = error_message
                    logger.error(f"Error analyzing content for snapshot {snapshot_id}: {str(e)}")

                    # Try to provide a more detailed error message for debugging
                    import traceback

                    detailed_error = traceback.format_exc()
                    logger.debug(f"Detailed error for snapshot {snapshot_id}:\n{detailed_error}")

                    # Still save partial analysis if possible
                    try:
                        # Create a minimal content analysis structure with error information
                        snapshot.content_analysis = {
                            "version": "1.0",
                            "analyzed_at": datetime.now(UTC).isoformat(),
                            "error": str(e),
                            "structured_data": {
                                "schemas_found": [],
                                "by_type": {},
                                "counts": {
                                    "json_ld": 0,
                                    "microdata": 0,
                                    "rdfa": 0,
                                    "opengraph": 0,
                                },
                                "summary": {
                                    "total_schemas": 0,
                                    "schema_types": [],
                                    "implementation_counts": {},
                                },
                            },
                            "content_elements": {
                                "faqs": {
                                    "count": 0,
                                    "items": [],
                                    "has_schema_markup": False,
                                },
                                "images": {"count": 0, "with_alt": 0, "details": []},
                                "tables": {
                                    "count": 0,
                                    "with_headers": 0,
                                    "details": [],
                                },
                                "links": {
                                    "internal_count": 0,
                                    "external_count": 0,
                                    "internal_links": [],
                                    "external_links": [],
                                },
                                "ctas": {"count": 0, "items": [], "by_section": {}},
                            },
                            "seo_metrics": {
                                "text_html_ratio": None,
                                "word_count": None,
                                "heading_structure": {
                                    "h1_count": 0,
                                    "h2_count": 0,
                                    "h3_count": 0,
                                    "h4_count": 0,
                                    "h5_count": 0,
                                    "h6_count": 0,
                                },
                                "keyword_density": {},
                                "meta_tags": {
                                    "title": None,
                                    "description": None,
                                    "robots": None,
                                    "canonical": None,
                                },
                            },
                            "performance_metrics": {
                                "load_time": None,
                                "page_size": (
                                    len(snapshot.cleaned_html)
                                    if snapshot.cleaned_html
                                    else 0
                                ),
                                "resource_counts": {
                                    "scripts": 0,
                                    "stylesheets": 0,
                                    "images": 0,
                                    "fonts": 0,
                                },
                            },
                        }
                    except Exception as inner_e:
                        logger.error(f"Error creating fallback content analysis: {str(inner_e)}")

                    raise Exception(f"Error in analyze_competitor_content for snapshot {snapshot_id}: {str(e)}")

    except Exception as e:
        logger.error(f"Error in analyze_competitor_content for snapshot {snapshot_id}: {str(e)}")
        raise Retry(defer=RETRY_DELAY)


@observe(
    name="generate_competitor_ai_insights",
    as_type="span",
    capture_input=False,
    capture_output=False,
)
async def generate_competitor_ai_insights(ctx: Worker, brief_competitor_id: int) -> str:
    """Generate AI insights for a competitor.

    Args:
        ctx: ARQ worker context
        brief_competitor_id: The ID of the brief competitor to generate insights for
    """
    logger.info(f"Starting AI insights generation for brief competitor [brief_competitor_id={brief_competitor_id}]")

    try:
        async with get_db_session() as db:
            # Wrap the entire database operation in a transaction
            async with db.begin():
                # Get brief competitor
                brief_competitor = await db.get(BriefCompetitor, brief_competitor_id)
                if not brief_competitor:
                    logger.error(f"Brief competitor {brief_competitor_id} not found")
                    return f"Error: Brief competitor {brief_competitor_id} not found"

                # Get competitor page
                competitor_page = await db.get(CompetitorPage, brief_competitor.competitor_page_id)
                if not competitor_page:
                    logger.error(f"Competitor page {brief_competitor.competitor_page_id} not found")
                    return f"Error: Competitor page {brief_competitor.competitor_page_id} not found"

                # Get latest snapshot
                query = (
                    select(CompetitorSnapshot)
                    .where(CompetitorSnapshot.competitor_page_id == competitor_page.id)
                    .order_by(CompetitorSnapshot.created_at.desc())
                    .limit(1)
                )

                result = await db.execute(query)
                snapshot = result.scalar_one_or_none()

                if not snapshot:
                    logger.error(f"No snapshot found for competitor page {competitor_page.id}")
                    return f"Error: No snapshot found for competitor page {competitor_page.id}"

                # Debug logging
                logger.debug(
                    f"Snapshot found: id={snapshot.id}, has_markdown_content={hasattr(snapshot, 'markdown_content')}"
                )
                if hasattr(snapshot, "markdown_content"):
                    content_length = len(snapshot.markdown_content) if snapshot.markdown_content else 0
                    logger.debug(f"Markdown content length: {content_length} chars")

                # Check if content is empty
                content = (
                    snapshot.markdown_content
                    if hasattr(snapshot, "markdown_content") and snapshot.markdown_content
                    else None
                )
                if not content or len(content.strip()) == 0:
                    error_msg = f"Empty content for competitor page {competitor_page.id}, unable to generate insights"
                    logger.warning(error_msg)

                    # Update brief competitor with error status
                    brief_competitor.ai_insights = {
                        "error": error_msg,
                        "status": "failed",
                        "timestamp": str(datetime.now(UTC).timestamp()),
                    }

                    return f"Warning: {error_msg}"

                # Generate AI insights
                from src.app.core.config import settings

                ai_service = AIService(mock=settings.MOCK_API)

                # Get the brief to use its language
                brief = await db.get(Brief, brief_competitor.document_id)
                if not brief:
                    logger.error(f"Document {brief_competitor.document_id} not found")
                    return f"Error: Document {brief_competitor.document_id} not found"

                # Use the brief's language instead of the competitor's language
                language = str(brief.language.value) if hasattr(brief, "language") and brief.language else "en"

                # Add detailed logging about the language
                if hasattr(brief, "language") and brief.language:
                    logger.info(f"Using language '{language}' from brief (language code: {brief.language.name})")
                else:
                    logger.warning("Brief has no language set, defaulting to 'en'")

                logger.debug(
                    f"Creating request with: url={competitor_page.url}, domain={competitor_page.domain}, content_length={len(content)}, language={language}"
                )

                request = CompetitorInsightRequest(
                    url=competitor_page.url, domain=competitor_page.domain, content=content, language=language
                )

                try:
                    # Call AI service
                    response = await ai_service.generate_competitor_insights(request)

                    if response.error:
                        logger.error(f"AI service error: {response.error}")
                        return f"Error: AI service failed: {response.error}"

                    # Update brief competitor with AI insights
                    brief_competitor.ai_insights = response.insights
                    # No need for explicit commit here as it will be done by the transaction context manager

                    logger.info(f"Successfully generated AI insights for brief competitor {brief_competitor_id}")
                    return f"Successfully generated AI insights for brief competitor {brief_competitor_id}"

                except Exception as ai_error:
                    logger.error(f"Error generating AI insights: {str(ai_error)}")
                    return f"Error generating AI insights: {str(ai_error)}"

    except Exception as e:
        logger.error(f"Error in generate_competitor_insights: {str(e)}")
        return f"Error in generate_competitor_insights: {str(e)}"

    finally:
        langfuse_client = get_langfuse_client()
        langfuse_client.update_current_trace(
            name="processing_brief"
        )


async def process_competitors_for_graph(redis: ArqRedis, document_id: int, force: bool = False) -> dict[str, Any]:
    """Process competitors for any document type using graph-based approach.

    Works with Brief, KeywordAnalysis, and CompetitorAnalysis documents.

    Args:
        redis: Redis client
        document_id: ID of the document (Brief, KeywordAnalysis, or CompetitorAnalysis)
        force: If True, will force reprocessing even if already done

    Returns:
        dict[str, Any]: Results for each competitor
    """
    # Generic wrapper - determine document type and route accordingly
    from src.app.core.worker.tasks.document_tasks_generic import get_document_context
    from src.app.models.enums import DocumentType

    try:
        doc_context = await get_document_context(document_id)
        doc_type = doc_context["document_type"]
        logger.info(f"Processing competitors for {doc_type.value} document {document_id}")
    except Exception as e:
        logger.error(f"Failed to get document context for {document_id}: {e}")
        return {"status": "error", "message": f"Document {document_id} not found or invalid"}

    if doc_type in [DocumentType.BRIEF, DocumentType.COMPETITOR_ANALYSIS]:
        # For Brief documents, use the original implementation
        return await process_competitors_for_graph_brief(redis, document_id, force)

    # elif doc_type == DocumentType.COMPETITOR_ANALYSIS:
    #     # For CompetitorAnalysis documents, use focus_keyword based scraping
    #     return await process_competitors_for_competitor_analysis(redis, document_id, force, doc_context)

    elif doc_type == DocumentType.KEYWORD_ANALYSIS:
        # For KeywordAnalysis documents, competitor scraping is not applicable
        logger.info(f"Competitor scraping not applicable for KeywordAnalysis {document_id}")
        return {"status": "skipped", "message": "Competitor scraping not applicable for KeywordAnalysis"}

    else:
        return {"status": "error", "message": f"Unsupported document type: {doc_type}"}


async def process_competitors_for_competitor_analysis(redis: ArqRedis, document_id: int, force: bool, doc_context: dict) -> dict[str, Any]:
    """Process competitors for CompetitorAnalysis documents.

    For CompetitorAnalysis, we might scrape competitors found in SERP results or use focus_keyword to find relevant
    competitors.
    """
    try:
        logger.info(f"Processing competitors for CompetitorAnalysis {document_id}")

        focus_keyword = doc_context.get("focus_keyword")
        if not focus_keyword:
            logger.warning(f"No focus keyword found for CompetitorAnalysis {document_id}")
            return {"status": "skipped", "message": "No focus keyword for competitor discovery"}

        # For now, implement a basic version that stores metadata
        # In the future, this could extract competitors from SERP results or other sources
        from src.app.models.seo import CompetitorAnalysis
        from datetime import UTC, datetime

        async with optimized_transaction_pattern() as session:
            ca = await session.get(CompetitorAnalysis, document_id)
            if ca:
                if not ca.analysis_metadata:
                    ca.analysis_metadata = {}

                # Check if we have SERP results to extract competitors from
                serp_data = ca.analysis_metadata.get("serp_search", {})
                serp_results = serp_data.get("results", []) if isinstance(serp_data, dict) else []

                # Configuration for competitor analysis without domestic page link
                MAX_COMPETITORS_WITHOUT_DOMESTIC = 5  # Predefined number as mentioned in requirements

                competitor_urls = []
                competitor_data = []

                if isinstance(serp_results, list):
                    # Extract URLs from SERP results as potential competitors
                    # Take top 5 results since there's no domestic page to limit by
                    for i, result in enumerate(serp_results[:MAX_COMPETITORS_WITHOUT_DOMESTIC]):
                        if isinstance(result, dict):
                            url = result.get("link") or result.get("url")
                            if url:
                                competitor_urls.append(url)
                                competitor_data.append({
                                    "position": i + 1,
                                    "url": url,
                                    "title": result.get("title", ""),
                                    "snippet": result.get("snippet", ""),
                                    "domain": _extract_domain(url),
                                    "domestic": False,  # None of these are domestic since no domestic page link
                                })

                ca.analysis_metadata["competitor_scraping"] = {
                    "focus_keyword": focus_keyword,
                    "discovered_competitors": competitor_urls,
                    "competitor_data": competitor_data,
                    "max_competitors": MAX_COMPETITORS_WITHOUT_DOMESTIC,
                    "scraping_method": "serp_based_without_domestic",
                    "has_domestic_page": False,
                    "completed_at": str(datetime.now(UTC)),
                    "note": f"Using predefined limit of {MAX_COMPETITORS_WITHOUT_DOMESTIC} competitors since no domestic page link available"
                }
                await session.commit()

        logger.info(f"Completed competitor processing for CompetitorAnalysis {document_id}")
        return {
            "status": "completed",
            "discovered_competitors": len(competitor_urls),
            "focus_keyword": focus_keyword
        }

    except Exception as e:
        logger.error(f"Error in competitor processing for CompetitorAnalysis {document_id}: {e}")
        return {"status": "error", "message": str(e)}


@observe(name="process_competitors_for_graph_brief", as_type="span")
async def process_competitors_for_graph_brief(redis: ArqRedis, document_id: int, force: bool = False) -> dict[str, Any]:
    """Process competitors for a brief using graph-based approach (original implementation).

    Args:
        redis: Redis client
        document_id: ID of the document (Brief)
        force: If True, will force reprocessing even if already done

    Returns:
        dict[str, Any]: Results for each competitor
    """
    logger.info(f"Processing competitors for document {document_id} with force={force}")

    # Get competitors using optimized DB pattern
    try:
        async with optimized_transaction_pattern() as session:
            # Step 1: Query data with a short transaction
            async with session.begin():
                stmt_cp = (
                    select(CompetitorPage)
                    .join(BriefCompetitor)
                    .where(BriefCompetitor.document_id == document_id)
                )
                result_cp = await session.execute(stmt_cp)
                competitors = result_cp.scalars().all()
    except Exception as e:
        logger.error(f"Error querying competitors for document {document_id}: {str(e)}")
        return {"status": "error", "message": f"Database error: {str(e)}"}

    # Use our new batch processing helper
    async def process_single_competitor(competitor: CompetitorPage) -> dict[str, Any]:
        """Process a single competitor."""
        async with semaphore:
            try:
                # Check if competitor has already been processed
                competitor_key = f"competitor:{competitor.id}"
                competitor_data = await safe_hgetall(redis, competitor_key)

                if not force and competitor_data and competitor_data.get("processed") == "true":
                    logger.info(f"Competitor {competitor.id} already processed, skipping")
                    return {"status": "skipped", "message": "Already processed", "competitor_id": competitor.id}

                # Generate a deterministic job ID
                job_id = get_deterministic_job_id(f"competitor_{competitor.id}", document_id)

                # If force is true, check and delete existing job first
                if force:
                    # Delete the competitor status key
                    if competitor_data:
                        logger.info(f"Force parameter used - removing competitor status for {competitor.id}")
                        await redis.delete(competitor_key)

                    # Check if job result exists
                    result_exists = await redis.exists(f"arq:result:{job_id}")
                    if result_exists:
                        logger.info(f"Force parameter used - removing existing job result for {job_id}")
                        await redis.delete(f"arq:result:{job_id}")

                    # Check if job is in progress
                    job_exists = await redis.exists(f"arq:job:{job_id}")
                    if job_exists:
                        logger.info(f"Force parameter used - removing existing job for {job_id}")
                        await redis.delete(f"arq:job:{job_id}")

                # Enqueue competitor scraping job
                logger.info(f"Enqueueing competitor scraping job for competitor {competitor.id} with job_id {job_id}")

                job = await enqueue_job_with_observability_meta(
                    redis,
                    "competitor_page_scrape",  # Use competitor_page_scrape instead of scrape_competitor
                    competitor.id,  # Pass only competitor_id as that's what competitor_page_scrape expects
                    force=force,  # Pass force parameter to the job
                    _job_id=job_id,
                    _queue_name=queue_name,
                )

                if job is None:
                    logger.info(f"Job {job_id} already exists, retrieving")
                    # Wait for job with timeout and proper error handling
                    job_result = await redis._get_job_result(job_id.encode())

                    if job_result is not None:
                        # Job has completed previously
                        logger.info(f"Job {job_id} already completed with result: {job_result}")

                        # Extract snapshot_id if available
                        snapshot_id = None
                        if isinstance(job_result, str) and "|" in job_result:
                            result_parts = job_result.split("|")
                            if len(result_parts) > 1:
                                try:
                                    snapshot_id = int(result_parts[1])
                                except ValueError:
                                    pass

                        # Update competitor status
                        await safe_hmset(
                            redis,
                            competitor_key,
                            {
                                "processed": "true",
                                "processed_at": str(datetime.now(UTC).timestamp()),
                                "result": str(job_result),
                                "snapshot_id": str(snapshot_id) if snapshot_id else "",
                            },
                        )

                        return {
                            "status": "completed",
                            "competitor_id": competitor.id,
                            "snapshot_id": snapshot_id,
                            "message": job_result,
                            "already_processed": True,
                        }
                    else:
                        logger.warning(f"Job {job_id} exists but has no result, processing it now")
                        return {
                            "status": "error",
                            "message": "Job exists but has no result",
                            "competitor_id": competitor.id,
                        }
                else:
                    # Wait for job with timeout and proper error handling
                    try:
                        result = await wait_for_job_with_timeout(job, WAIT_TIMEOUT)

                        # Check if result contains error indicators
                        if isinstance(result, str) and "error" in result.lower():
                            logger.warning(f"Job completed with error for competitor {competitor.id}: {result}")
                            return {"status": "error", "message": result, "competitor_id": competitor.id}
                        elif isinstance(result, str) and "failed to scrape" in result.lower():
                            logger.warning(f"Scraping failed for competitor {competitor.id}: {result}")
                            return {"status": "scrape_failed", "message": result, "competitor_id": competitor.id}
                        else:
                            logger.info(f"Successfully processed competitor {competitor.id}")

                            # Extract snapshot_id if available in the result
                            snapshot_id = None
                            if isinstance(result, str) and "|" in result:
                                result_parts = result.split("|")
                                if len(result_parts) > 1:
                                    try:
                                        snapshot_id = int(result_parts[1])
                                    except ValueError:
                                        pass

                            # Update competitor status
                            await safe_hmset(
                                redis,
                                competitor_key,
                                {
                                    "processed": "true",
                                    "processed_at": str(datetime.now(UTC).timestamp()),
                                    "result": str(result),
                                    "snapshot_id": str(snapshot_id) if snapshot_id else "",
                                },
                            )

                            return {
                                "status": "completed",
                                "competitor_id": competitor.id,
                                "snapshot_id": snapshot_id,
                                "message": result,
                            }
                    except TimeoutError:
                        logger.warning(f"Timeout waiting for competitor job {job_id}")
                        return {"status": "timeout", "competitor_id": competitor.id}
                    except Exception as e:
                        logger.error(f"Error waiting for competitor job {job_id}: {str(e)}")
                        return {"status": "error", "message": str(e), "competitor_id": competitor.id}
            except Exception as e:
                logger.error(f"Failed to queue competitor {competitor.id}: {str(e)}")
                return {"status": "error", "message": str(e), "competitor_id": competitor.id}

    # Process competitors with a concurrency limit
    max_concurrent = min(5, len(competitors))  # Maximum 5 concurrent scrapes
    semaphore = asyncio.Semaphore(max_concurrent)

    # Use our new batch processing helper
    return await execute_batch_tasks_with_progress(
        redis=redis,
        document_id=document_id,
        task_name="competitor_scraping",
        items=competitors,
        process_item_func=process_single_competitor,
        concurrency_limit=max_concurrent,
        item_name="competitor",
    )


@observe(
    name="scrape_competitor",
    as_type="span",
    capture_input=False,
    capture_output=False
)
async def scrape_competitor(ctx: Mapping[str, Any], document_id: int, competitor_id: int) -> str:
    """Scrape a competitor page and store the results. This is a wrapper around competitor_page_scrape that uses
    the new naming convention.

    Args:
        ctx: ARQ worker context
        document_id: ID of the document
        competitor_id: ID of the competitor to scrape

    Returns:
        str: Result message
    """
    logger.info(f"Scraping competitor {competitor_id} for document {document_id}")

    # Just delegate to the existing function
    return await competitor_page_scrape(ctx, competitor_id)
