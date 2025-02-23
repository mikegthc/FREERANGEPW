import asyncio
import logging
from urllib.parse import urlparse
from datetime import datetime, UTC, timedelta
from typing import Optional, Dict, Any
import json
import httpx
from bs4 import BeautifulSoup

import uvloop
from arq.worker import Worker, Retry
from arq.connections import RedisSettings, create_pool
from serpapi import GoogleSearch
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field, field_validator

from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.models.seo import Brief, BriefSection, Keyword, TrackedPage, PageSnapshot
from src.app.models.serp import (
    CompetitorHeading,
    CompetitorPage,
    CompetitorSnapshot,
    CompetitorSnapshotKeyword,
    SerpQuery,
    SerpEntry,
    BriefCompetitor
)
from firecrawl import FirecrawlApp
from src.app.services.firecrawl import FirecrawlService
from src.app.services.ai_service import AIService, KeywordExtractionRequest
from src.app.services.serp_service import SerpService, SerpApiRequest
from src.app.core.content_analyzer import ContentAnalyzer

asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())

# Set up logging
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Create a file handler
handler = logging.FileHandler('logs/worker.log')
handler.setLevel(logging.INFO)

# Create a console handler
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)

# Create a formatter
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
handler.setFormatter(formatter)
console_handler.setFormatter(formatter)

# Add the handlers to the logger
logger.addHandler(handler)
logger.addHandler(console_handler)

# Constants for retries and timeouts
MAX_RETRIES = 3
RETRY_DELAY = 10  # seconds
HTTP_TIMEOUT = 30.0  # seconds
DB_TRANSACTION_TIMEOUT = 10.0  # seconds

class NetworkError(Exception):
    """Custom exception for network-related errors."""
    pass

class DatabaseError(Exception):
    """Custom exception for database-related errors."""
    pass

class ValidationError(Exception):
    """Custom exception for validation-related errors."""
    pass

class SerpApiRequest(BaseModel):
    """Pydantic model for SERP API requests focused on competitor tracking."""
    query: str = Field(..., min_length=1, max_length=255, description="Focus keyword to track")
    gl: str = Field(..., min_length=2, max_length=2, description="Country code (e.g., DE, AT)")
    hl: str = Field(..., min_length=2, max_length=5, description="Language code (e.g., de-de, en)")
    google_domain: str = Field(
        ..., 
        pattern=r'^google\.[a-z]{2,3}$',
        description="Local Google domain (e.g., google.de)"
    )
    num_results: int = Field(
        default=20,  # Increased to ensure we catch more competitors
        ge=10,
        le=100,
        description="Number of results to fetch (10-100)"
    )
    
    @field_validator('gl')
    @classmethod
    def validate_country(cls, v: str) -> str:
        """Ensure country code is uppercase."""
        return v.upper()
    
    @field_validator('hl')
    @classmethod
    def validate_language(cls, v: str) -> str:
        """Ensure language code is lowercase."""
        return v.lower()
    
    def to_params(self) -> Dict[str, Any]:
        """Convert to SERP API parameters."""
        return {
            "q": self.query,
            "gl": self.gl,
            "hl": self.hl,
            "api_key": settings.SERPAPI_KEY,
            "engine": "google",
            "google_domain": self.google_domain,
            "num": self.num_results
        }

# -------- background tasks --------
async def sample_background_task(ctx: Worker, name: str) -> str:
    await asyncio.sleep(5)
    return f"Task {name} is complete!"


# -------- base functions --------
async def startup(ctx: Worker) -> None:
    """Initialize worker context with shared resources."""
    logger.info("Worker Started")
    
    # Create a shared httpx client for the worker with timeout
    timeout = httpx.Timeout(timeout=HTTP_TIMEOUT)
    limits = httpx.Limits(max_keepalive_connections=5, max_connections=10)
    ctx['http_client'] = httpx.AsyncClient(timeout=timeout, limits=limits)
    
    # Initialize Redis connection using ARQ's built-in functionality
    redis_settings = RedisSettings(
        host=settings.REDIS_QUEUE_HOST,
        port=settings.REDIS_QUEUE_PORT,
        password=settings.REDIS_QUEUE_PASSWORD if hasattr(settings, 'REDIS_QUEUE_PASSWORD') else None
    )
    ctx['redis'] = await create_pool(redis_settings)
    
    ctx['logger'] = logger


async def shutdown(ctx: Worker) -> None:
    """Clean up worker resources."""
    logger.info("Worker shutting down")
    if 'http_client' in ctx:
        await ctx['http_client'].aclose()
    if 'redis' in ctx:
        await ctx['redis'].aclose()
    logger.info("Worker end")


def extract_domain(url: str) -> str:
    """Simple helper to extract a domain from a URL."""
    parsed_uri = urlparse(url)
    return parsed_uri.netloc


async def serp_api_search(ctx: Worker, brief_id: int) -> str:
    """
    ARQ task to perform a SERPAPI search for a Brief.
    Uses the brief's focus_keyword with country (gl) and language (hl) to query SERPAPI.
    """
    logger = logging.getLogger(__name__)
    
    try:
        async with async_session() as session:
            async with session.begin():  # Create a transaction context
                # Get and validate brief
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief with id {brief_id} not found")

                # Validate all required brief fields
                validation_errors = []
                if not brief.focus_keyword or not brief.focus_keyword.strip():
                    validation_errors.append("focus_keyword is empty")
                if not brief.country:
                    validation_errors.append("country is not set")
                if not brief.language:
                    validation_errors.append("language is not set")
                
                if validation_errors:
                    error_msg = f"Brief {brief_id} validation failed: {', '.join(validation_errors)}"
                    logger.warning(error_msg)
                    raise ValidationError(error_msg)

                # Create and validate SERP API request
                serp_request = SerpApiRequest(
                    query=brief.focus_keyword,
                    gl=brief.country.value,
                    hl=brief.language.value,
                    google_domain="google.com" if brief.country.value == "US" else f"google.{brief.country.value.lower()}"
                )

                # Use SERP service for API call
                serp_service = SerpService(worker_ctx=ctx)
                try:
                    logger.info(f"Performing SERP search for brief {brief_id} with query: {brief.focus_keyword}")
                    response = await serp_service.search(serp_request)
                    await serp_service.close()
                    
                    if response.error:
                        error_msg = f"SERPAPI error: {response.error}"
                        logger.error(error_msg)
                        if "quota" in response.error.lower():
                            raise Exception(error_msg)
                        raise Retry(defer=RETRY_DELAY)

                    # Validate response structure
                    if not isinstance(response.raw_data, dict):
                        logger.error("Invalid SERP API response format")
                        raise ValueError("Invalid SERP API response format")

                    # Check for error messages in response
                    if 'error' in response.raw_data:
                        error_msg = f"SERP API returned error: {response.raw_data['error']}"
                        logger.error(error_msg)
                        raise Exception(error_msg)

                    # Get organic results with fallback
                    organic_results = response.organic_results or response.raw_data.get('organic_results', [])
                    if not organic_results:
                        logger.warning(f"No organic results found for brief {brief_id}")
                        return f"No organic results found for brief {brief_id}"

                    # Store pagination info for potential future use
                    pagination_info = response.raw_data.get('pagination', {})
                    serpapi_pagination = response.raw_data.get('serpapi_pagination', {})

                    # Create records
                    logger.info(f"Found {len(organic_results)} organic results for brief {brief_id}")
                    
                    # Create SERP query record
                    serp_query = SerpQuery(
                        brief_id=brief_id,
                        query=brief.focus_keyword,
                        location=brief.country.value,
                        language=brief.language.value,
                        device="desktop",
                        created_at=datetime.now(UTC),
                        updated_at=datetime.now(UTC)
                    )
                    session.add(serp_query)
                    await session.flush()
                    logger.info(f"Created SERP query record for brief {brief_id}")

                    entries_created = 0
                    for i, result in enumerate(organic_results, start=1):
                        competitor_url = result.get("link")
                        if not competitor_url:
                            logger.warning(f"Missing URL in result {i} for brief {brief_id}")
                            continue

                        # Efficient competitor lookup/creation
                        competitor_query = await session.execute(
                            select(CompetitorPage)
                            .where(CompetitorPage.url == competitor_url)
                            .order_by(CompetitorPage.created_at.desc())
                        )
                        competitors = competitor_query.scalars().all()
                        
                        if competitors:
                            if len(competitors) > 1:
                                logger.warning(f"Found {len(competitors)} entries for URL {competitor_url}. Using most recent.")
                            competitor = competitors[0]
                        else:
                            competitor = CompetitorPage(
                                url=competitor_url,
                                domain=extract_domain(competitor_url),
                                is_active=True,
                                page_metadata={
                                    "title": result.get("title", ""),
                                    "snippet": result.get("snippet", ""),
                                    "position": i
                                },
                                created_at=datetime.now(UTC),
                                updated_at=datetime.now(UTC)
                            )
                            session.add(competitor)
                            await session.flush()
                            logger.info(f"Created new competitor page record for {competitor_url}")

                        # Create BriefCompetitor relationship directly
                        await brief.add_competitor(
                            competitor_page=competitor,
                            is_primary=(i <= 3),  # Top 3 results are primary competitors
                            source="serp"
                        )
                        
                        # Update competitor rank
                        brief.update_competitor_rank(competitor.id, i)

                        # Create SERP entry for historical tracking
                        serp_entry = SerpEntry(
                            serp_query_id=serp_query.id,
                            competitor_page_id=competitor.id,
                            rank=i,
                            url=competitor_url,
                            domain=competitor.domain,
                            snippet=result.get("snippet") or None,
                            created_at=datetime.now(UTC),
                            updated_at=datetime.now(UTC)
                        )
                        session.add(serp_entry)
                        entries_created += 1
                        logger.info(f"Created SERP entry for competitor {competitor.domain} at rank {i}")

                    # Update brief status to completed after SERP processing
                    brief.status = "completed"
                    brief.brief_metadata = {
                        **(brief.brief_metadata or {}),
                        "serp_results": entries_created,
                        "completed_at": datetime.now(UTC).isoformat(),
                        "processing_time": (datetime.now(UTC) - brief.created_at).total_seconds()
                    }

                    await session.commit()
                    logger.info(f"Successfully created {entries_created} SERP entries for brief {brief_id}")
                    return f"SERP search completed for Brief ID: {brief_id}. Created {entries_created} entries."
                    
                except Exception as e:
                    await serp_service.close()
                    logger.error(f"Error in SERP search for Brief ID {brief_id}: {str(e)}")
                    raise

    except Exception as e:
        if isinstance(e, Retry):
            raise
        logger.error(f"Error in SERP search for Brief ID {brief_id}: {str(e)}")
        raise


async def check_snapshot_age(
    competitor_page_id: int,
    session: AsyncSession,
    logger: logging.Logger
) -> tuple[bool, Optional[CompetitorSnapshot]]:
    """
    Check if a competitor page has a recent snapshot (less than 3 months old).
    
    Returns:
        Tuple of (should_skip: bool, existing_snapshot: Optional[CompetitorSnapshot])
        should_skip is True if there's a recent snapshot (< 3 months old)
    """
    # Check if we already have a successful snapshot
    stmt = (
        select(CompetitorSnapshot)
        .where(
            CompetitorSnapshot.competitor_page_id == competitor_page_id,
            CompetitorSnapshot.status == "completed",
            CompetitorSnapshot.raw_html != "",  # Ensure we got actual content
            CompetitorSnapshot.is_deleted == False  # Add this to ensure we don't get deleted snapshots
        )
        .order_by(CompetitorSnapshot.scraped_at.desc())
        .limit(1)  # Ensure we only get the most recent one
    )
    result = await session.execute(stmt)
    existing_snapshot = result.scalar()  # Use scalar() instead of scalar_one_or_none()
    
    # Always scrape if no snapshot exists
    if not existing_snapshot:
        logger.info(f"No existing snapshot for competitor page {competitor_page_id} - scraping")
        return False, None
    
    # Check age of existing snapshot
    age = datetime.now(UTC) - existing_snapshot.scraped_at
    if age < timedelta(days=90):
        logger.info(
            f"Skipping competitor page {competitor_page_id} - "
            f"last scrape {age.days} days ago is less than 3 months"
        )
        return True, existing_snapshot
    else:
        logger.info(
            f"Re-scraping competitor page {competitor_page_id} - "
            f"last scrape {age.days} days ago"
        )
        return False, existing_snapshot


async def extract_headings_from_snapshot(ctx: Worker, snapshot_id: int) -> str:
    """
    ARQ task to extract headings from a page snapshot and store them in the appropriate heading table.
    Works with both PageSnapshot and CompetitorSnapshot types.
    
    Args:
        ctx: ARQ worker context
        snapshot_id: ID of the snapshot to process
    
    Returns:
        str: Success/error message
    
    Raises:
        Retry: When a retryable error occurs
        Exception: For non-retryable errors
    """
    logger = logging.getLogger(__name__)
    
    try:
        async with async_session() as session:
            async with session.begin():
                # Try to get PageSnapshot first
                snapshot = await session.get(PageSnapshot, snapshot_id)
                is_competitor = False
                
                # If not found, try CompetitorSnapshot
                if not snapshot:
                    snapshot = await session.get(CompetitorSnapshot, snapshot_id)
                    is_competitor = True
                    
                if not snapshot:
                    raise ValueError(f"No snapshot found with id {snapshot_id}")
                
                if not snapshot.raw_html:
                    raise ValueError(f"No HTML content found in snapshot {snapshot_id}")
                
                # Parse HTML with BeautifulSoup
                soup = BeautifulSoup(snapshot.raw_html, 'html.parser')
                
                # Find all heading tags (h1-h6)
                headings = []
                position = 0
                for tag in soup.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6']):
                    # Skip empty headings
                    text = tag.get_text(strip=True)
                    if not text:
                        continue
                        
                    # Get heading level from tag name (h1 -> 1, h2 -> 2, etc.)
                    level = int(tag.name[1])
                    
                    # Create heading record using appropriate model
                    if is_competitor:
                        heading = CompetitorHeading(
                            competitor_snapshot_id=snapshot_id,
                            level=level,
                            text=text[:255],  # Truncate to fit in String column
                            position=position
                        )
                    else:
                        heading = SnapshotHeading(
                            snapshot_id=snapshot_id,
                            level=level,
                            text=text[:255],  # Truncate to fit in String column
                            position=position
                        )
                    session.add(heading)
                    headings.append(heading)
                    position += 1
                
                # Update snapshot metadata
                snapshot.page_metadata = {
                    **(snapshot.page_metadata or {}),
                    "heading_extraction_timestamp": datetime.now(UTC).isoformat(),
                    "heading_count": len(headings)
                }
                
                await session.commit()
                logger.info(f"Successfully extracted {len(headings)} headings from {'competitor ' if is_competitor else ''}snapshot {snapshot_id}")
                return f"Successfully extracted {len(headings)} headings from {'competitor ' if is_competitor else ''}snapshot {snapshot_id}"
                
    except Exception as e:
        logger.error(f"Error in heading extraction for snapshot {snapshot_id}: {str(e)}")
        if isinstance(e, Retry):
            raise
        raise Exception(f"Failed to extract headings: {str(e)}")


async def analyze_competitor_content(ctx: Worker, snapshot_id: int) -> str:
    """
    ARQ task to analyze competitor content for various features.
    Stores results in the structured content_analysis JSON field.
    
    Args:
        ctx: ARQ worker context
        snapshot_id: ID of the CompetitorSnapshot to analyze
    
    Returns:
        str: Success/error message
    """
    logger = logging.getLogger(__name__)
    
    try:
        async with async_session() as session:
            async with session.begin():
                # Get the snapshot
                result = await session.execute(
                    select(CompetitorSnapshot)
                    .where(CompetitorSnapshot.id == snapshot_id)
                )
                snapshot = result.scalar_one_or_none()
                
                if not snapshot:
                    raise ValueError(f"Snapshot {snapshot_id} not found")
                
                # Get the competitor page for the URL
                result = await session.execute(
                    select(CompetitorPage)
                    .where(CompetitorPage.id == snapshot.competitor_page_id)
                )
                competitor_page = result.scalar_one_or_none()
                
                if not competitor_page:
                    raise ValueError(f"Competitor page not found for snapshot {snapshot_id}")
                
                try:
                    # Create analyzer instance
                    analyzer = ContentAnalyzer(snapshot.raw_html, competitor_page.url)
                    
                    # Run analyses
                    structured_data = analyzer.analyze_structured_data()
                    visual_elements = analyzer.analyze_visual_elements()
                    cta_positions = analyzer.find_cta_positions()
                    faq_analysis = analyzer.analyze_faqs()
                    
                    # Calculate word count and text/HTML ratio
                    text_content = analyzer.soup.get_text(strip=True)
                    word_count = len(text_content.split())
                    text_html_ratio = len(text_content) / len(snapshot.raw_html) if snapshot.raw_html else None
                    
                    # Count headings
                    heading_counts = {
                        f'h{i}_count': len(analyzer.soup.find_all(f'h{i}'))
                        for i in range(1, 7)
                    }
                    
                    # Extract meta tags
                    meta_tags = {
                        'title': analyzer.soup.title.string if analyzer.soup.title else None,
                        'description': analyzer.soup.find('meta', {'name': 'description'})['content'] if analyzer.soup.find('meta', {'name': 'description'}) else None,
                        'robots': analyzer.soup.find('meta', {'name': 'robots'})['content'] if analyzer.soup.find('meta', {'name': 'robots'}) else None,
                        'canonical': analyzer.soup.find('link', {'rel': 'canonical'})['href'] if analyzer.soup.find('link', {'rel': 'canonical'}) else None
                    }
                    
                    # Count resources
                    resource_counts = {
                        'scripts': len(analyzer.soup.find_all('script')),
                        'stylesheets': len(analyzer.soup.find_all('link', {'rel': 'stylesheet'})),
                        'images': len(analyzer.soup.find_all('img')),
                        'fonts': len(analyzer.soup.find_all('link', {'rel': ['preload', 'stylesheet'], 'as': 'font'}))
                    }
                    
                    # Store all analysis data in the new structured format
                    snapshot.content_analysis = {
                        'version': '1.0',
                        'analyzed_at': datetime.now(UTC).isoformat(),
                        'structured_data': {
                            'schemas_found': structured_data['schemas_found'],
                            'by_type': structured_data['by_type'],
                            'counts': structured_data['counts'],
                            'summary': structured_data['summary']
                        },
                        'content_elements': {
                            'faqs': {
                                'count': faq_analysis['count'],
                                'items': faq_analysis['faqs'],
                                'has_schema_markup': faq_analysis['has_schema_markup']
                            },
                            'images': {
                                'count': visual_elements['images']['count'],
                                'with_alt': visual_elements['images']['with_alt'],
                                'details': visual_elements['images']['details']
                            },
                            'tables': {
                                'count': visual_elements['tables']['count'],
                                'with_headers': len([t for t in visual_elements['tables']['details'] if t['has_header']]),
                                'details': visual_elements['tables']['details']
                            },
                            'links': {
                                'internal_count': visual_elements['links']['internal_count'],
                                'external_count': visual_elements['links']['external_count'],
                                'internal_links': visual_elements['links']['internal_links'],
                                'external_links': visual_elements['links']['external_links']
                            },
                            'ctas': {
                                'count': len(cta_positions),
                                'items': cta_positions,
                                'by_section': {}  # Group CTAs by section if needed
                            }
                        },
                        'seo_metrics': {
                            'text_html_ratio': text_html_ratio,
                            'word_count': word_count,
                            'heading_structure': heading_counts,
                            'keyword_density': {},  # To be filled by keyword analysis
                            'meta_tags': meta_tags
                        },
                        'performance_metrics': {
                            'load_time': None,  # Would need real browser data
                            'page_size': len(snapshot.raw_html),
                            'resource_counts': resource_counts
                        }
                    }
                    
                    snapshot.analysis_status = "completed"
                    snapshot.analyzed_at = datetime.now(UTC)
                    
                    logger.info(f"Successfully analyzed content for snapshot {snapshot_id}")
                    
                    # Log some key metrics
                    logger.info(f"Content Analysis Summary for {competitor_page.url}:")
                    logger.info(f"- Word Count: {word_count}")
                    logger.info(f"- Images: {visual_elements['images']['count']} ({visual_elements['images']['with_alt']} with alt text)")
                    logger.info(f"- Links: {visual_elements['links']['internal_count']} internal, {visual_elements['links']['external_count']} external")
                    logger.info(f"- FAQs: {faq_analysis['count']}")
                    logger.info(f"- CTAs: {len(cta_positions)}")
                    logger.info(f"- Schema.org types: {', '.join(structured_data['schemas_found'])}")
                    
                    return f"Successfully analyzed content for snapshot {snapshot_id}"
                    
                except Exception as e:
                    snapshot.analysis_status = "failed"
                    snapshot.error_message = f"Content analysis failed: {str(e)}"
                    logger.error(f"Error analyzing content for snapshot {snapshot_id}: {str(e)}")
                    raise
                
    except Exception as e:
        logger.error(f"Error in analyze_competitor_content for snapshot {snapshot_id}: {str(e)}")
        raise Retry(defer=RETRY_DELAY)


async def competitor_page_scrape(ctx: Worker, competitor_page_id: int) -> str:
    """
    ARQ task to scrape and analyze a competitor's page.
    Uses FirecrawlService for content scraping and analysis.
    
    Args:
        ctx: ARQ worker context
        competitor_page_id: ID of the CompetitorPage to process
    
    Returns:
        str: Success/error message with snapshot ID if created
    """
    logger = logging.getLogger(__name__)  # Get a new logger instance
    
    try:
        async with async_session() as session:
            async with session.begin():
                # Check if page exists and needs updating
                should_skip, existing_snapshot = await check_snapshot_age(
                    competitor_page_id, session, logger
                )
                
                if should_skip:
                    # If we're skipping, queue analysis for existing snapshot if needed
                    if existing_snapshot and existing_snapshot.analysis_status != "completed":
                        redis = ctx['redis']
                        await redis.enqueue_job(
                            'analyze_competitor_content',
                            existing_snapshot.id,
                            _queue_name='default',
                            _job_id=f"analyze_content_{existing_snapshot.id}"
                        )
                        logger.info(f"Queued analysis for existing snapshot {existing_snapshot.id}")
                    return f"Competitor page {competitor_page_id} snapshot is still fresh|{existing_snapshot.id}"
                
                competitor_page = await session.get(CompetitorPage, competitor_page_id)
                if not competitor_page:
                    raise ValueError(f"CompetitorPage with id {competitor_page_id} not found")
                
                # Use Firecrawl service to scrape the page
                firecrawl_service = FirecrawlService()
                try:
                    # Scrape the page (now async)
                    logger.info(f"Starting scrape for competitor page {competitor_page_id} ({competitor_page.url})")
                    result = await firecrawl_service.scrape_url(competitor_page.url)
                    
                    if not result or not result.get('success'):
                        error_msg = result.get('error', 'Unknown error') if result else 'No result from scraper'
                        raise Exception(f"Failed to scrape {competitor_page.url}: {error_msg}")
                    
                    data = result.get('data', {})
                    if not data:
                        raise Exception(f"No content received for {competitor_page.url}")
                    
                    # Update competitor page metadata if available
                    metadata = data.get('metadata', {})
                    if metadata:
                        competitor_page.page_metadata = {
                            "title": metadata.get('title'),
                            "description": metadata.get('description'),
                            "language": metadata.get('language'),
                            "status_code": metadata.get('statusCode'),
                            "last_crawl": metadata.get('crawlTimestamp') or datetime.now(UTC).isoformat()
                        }
                        competitor_page.is_active = metadata.get('statusCode', 200) < 400
                    
                    # Create snapshot with scraped data
                    now = datetime.now(UTC)
                    snapshot = CompetitorSnapshot(
                        competitor_page_id=competitor_page_id,
                        scraped_at=now,
                        raw_html=data.get('rawHtml', ''),
                        markdown_content=data.get('markdown', ''),
                        content_hash=str(hash(data.get('rawHtml', ''))),
                        status="completed",
                        error_message=None,
                        page_metadata={
                            "links": data.get('links', []),
                            "warnings": data.get('warning'),
                            "llm_extraction": data.get('llm_extraction'),
                            "screenshot": data.get('screenshot'),
                            "additional_screenshots": data.get('actions', {}).get('screenshots', [])
                        },
                        created_at=now,
                        updated_at=now
                    )
                    session.add(snapshot)
                    await session.flush()  # Get the snapshot ID
                    logger.info(f"Successfully created snapshot {snapshot.id} for competitor page {competitor_page_id}")
                    
                    # Queue analysis tasks in parallel
                    redis = ctx['redis']
                    
                    # Queue heading extraction task
                    await redis.enqueue_job(
                        'extract_headings_from_snapshot',
                        snapshot.id,
                        _queue_name='default',
                        _job_id=f"extract_headings_{snapshot.id}"
                    )
                    logger.info(f"Queued heading extraction for snapshot {snapshot.id}")
                    
                    # Queue content analysis task
                    await redis.enqueue_job(
                        'analyze_competitor_content',
                        snapshot.id,
                        _queue_name='default',
                        _job_id=f"analyze_content_{snapshot.id}"
                    )
                    logger.info(f"Queued content analysis for snapshot {snapshot.id}")
                    
                    return f"Successfully created snapshot for competitor page {competitor_page_id}|{snapshot.id}"
                    
                except Exception as e:
                    logger.error(f"Error scraping {competitor_page.url}: {str(e)}")
                    raise Retry(defer=RETRY_DELAY)
                
    except SQLAlchemyError as e:
        logger.error(f"Database error in competitor_page_scrape: {str(e)}")
        raise DatabaseError(f"Database error: {str(e)}")


async def process_brief(ctx: Worker, brief_id: int) -> str:
    """
    Main orchestrator function for processing a brief.
    Steps:
    1. Analyze tracked page if exists
    2. SERP search to get competitor URLs
    3. For each competitor URL, scrape and analyze content
    4. Extract keywords from competitor content
    5. Update brief status on completion
    """
    logger = ctx.get('logger', logging.getLogger(__name__))
    redis = ctx['redis']

    try:
        # Initialize brief status
        async with async_session() as session:
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief {brief_id} not found")
                brief.status = "processing"
                brief.started_at = datetime.now(UTC)
                await session.commit()

        # Step 1: Process tracked page if exists
        logger.info(f"Checking for tracked page in brief {brief_id}")
        async with async_session() as session:
            # Get tracked page
            stmt = select(TrackedPage).where(
                TrackedPage.brief_id == brief_id,
                TrackedPage.is_deleted == False
            )
            result = await session.execute(stmt)
            tracked_page = result.scalar_one_or_none()
            
            if tracked_page:
                logger.info(f"Found tracked page {tracked_page.id} for brief {brief_id}")
                try:
                    # Queue tracked page scraping
                    tracked_page_job = await redis.enqueue_job(
                        "tracked_page_scrape",
                        tracked_page.id,
                        _queue_name='default',
                        _job_id=f"tracked_page_scrape_{tracked_page.id}"
                    )
                    if not tracked_page_job:
                        raise Exception("Failed to enqueue tracked page scraping job")
                    
                    # Wait for tracked page scraping
                    tracked_page_result = await tracked_page_job.result(timeout=180)
                    logger.info(f"Tracked page scraping completed: {tracked_page_result}")
                except asyncio.TimeoutError:
                    logger.error(f"Tracked page scraping timed out for page {tracked_page.id}")
                except Exception as e:
                    logger.error(f"Tracked page scraping failed: {str(e)}")
            else:
                logger.info(f"No tracked page found for brief {brief_id}")

        # Step 2: SERP Search with retries
        logger.info(f"Starting SERP search for brief {brief_id}")
        try:
            # Get Redis connection from context
            redis = ctx.get('redis')
            if not redis:
                redis_settings = RedisSettings(
                    host=settings.REDIS_QUEUE_HOST,
                    port=settings.REDIS_QUEUE_PORT,
                    password=settings.REDIS_QUEUE_PASSWORD if hasattr(settings, 'REDIS_QUEUE_PASSWORD') else None
                )
                redis = await create_pool(redis_settings)
                ctx['redis'] = redis

            # Try to enqueue with retries
            retries = 0
            max_retries = 3
            serp_result = None
            
            while retries < max_retries:
                try:
                    # Generate unique job ID for this attempt
                    job_id = f"serp_search_{brief_id}_{int(datetime.now(UTC).timestamp())}"
                    
                    serp_job = await redis.enqueue_job(
                        "serp_api_search",
                        brief_id,
                        _queue_name='default',
                        _job_id=job_id,
                        _defer_until=datetime.now(UTC) + timedelta(seconds=retries * 2)  # Progressive delay
                    )
                    
                    if serp_job:
                        try:
                            serp_result = await serp_job.result(timeout=120)
                            logger.info(f"SERP search completed for brief {brief_id}: {serp_result}")
                            break
                        except asyncio.TimeoutError:
                            logger.warning(f"SERP search attempt {retries + 1} timed out for brief {brief_id}")
                    else:
                        logger.warning(f"Failed to enqueue SERP job on attempt {retries + 1}")
                    
                except Exception as e:
                    logger.error(f"Error on SERP search attempt {retries + 1}: {str(e)}")
                
                retries += 1
                if retries < max_retries:
                    await asyncio.sleep(2 ** retries)  # Exponential backoff
            
            if not serp_result:
                raise Exception(f"Failed to complete SERP search after {max_retries} attempts")

        except Exception as e:
            logger.error(f"SERP search failed for brief {brief_id}: {str(e)}")
            raise

        # Step 3: Get competitor pages to scrape
        logger.info(f"Starting competitor page scraping for brief {brief_id}")
        scrape_jobs = []
        async with async_session() as session:
            # Get competitor pages from SERP results
            stmt = (
                select(CompetitorPage.id)
                .join(SerpEntry, SerpEntry.competitor_page_id == CompetitorPage.id)
                .join(SerpQuery, SerpQuery.id == SerpEntry.serp_query_id)
                .where(SerpQuery.brief_id == brief_id)
                .distinct()
            )
            result = await session.execute(stmt)
            competitor_ids = [row[0] for row in result.all()]
            
            # Queue scraping jobs
            for competitor_id in competitor_ids:
                job = await redis.enqueue_job(
                    "competitor_page_scrape",
                    competitor_id,
                    _queue_name='default',
                    _job_id=f"competitor_scrape_{competitor_id}"
                )
                if job:
                    scrape_jobs.append(job)
                    logger.info(f"Queued scraping job for competitor {competitor_id}")
                else:
                    logger.error(f"Failed to queue scraping job for competitor {competitor_id}")

        # Wait for all scraping jobs to complete
        for job in scrape_jobs:
            try:
                result = await job.result(timeout=180)
                logger.info(f"Scraping completed: {result}")
            except asyncio.TimeoutError:
                logger.error(f"Scraping timed out for job {job.job_id}")
                continue
            except Exception as e:
                logger.error(f"Scraping failed for job {job.job_id}: {str(e)}")
                continue

        # Step 4: Extract keywords from snapshots
        logger.info(f"Starting keyword extraction for brief {brief_id}")
        async with async_session() as session:
            # First get distinct snapshot IDs with their creation dates
            id_query = (
                select(
                    CompetitorSnapshot.id,
                    CompetitorSnapshot.created_at
                )
                .join(
                    CompetitorPage,
                    CompetitorPage.id == CompetitorSnapshot.competitor_page_id
                )
                .join(
                    SerpEntry,
                    SerpEntry.competitor_page_id == CompetitorPage.id
                )
                .join(
                    SerpQuery,
                    SerpQuery.id == SerpEntry.serp_query_id
                )
                .where(SerpQuery.brief_id == brief_id)
                .order_by(CompetitorSnapshot.created_at.desc())
                .distinct()
            )
            
            result = await session.execute(id_query)
            snapshot_ids = [row[0] for row in result.all()]
            
            # Queue keyword extraction jobs
            keyword_jobs = []
            for snapshot_id in snapshot_ids:
                job = await redis.enqueue_job(
                    "extract_keywords_from_snapshot",
                    snapshot_id,
                    brief_id,
                    source='competitor',
                    _queue_name='default',
                    _job_id=f"keyword_extract_{snapshot_id}"
                )
                if job:
                    keyword_jobs.append(job)
                    logger.info(f"Queued keyword extraction for snapshot {snapshot_id}")
                else:
                    logger.error(f"Failed to queue keyword extraction for snapshot {snapshot_id}")

            # Wait for keyword extraction jobs
            for job in keyword_jobs:
                try:
                    result = await job.result(timeout=180)
                    logger.info(f"Keyword extraction completed: {result}")
                except asyncio.TimeoutError:
                    logger.error(f"Keyword extraction timed out for job {job.job_id}")
                    continue
                except Exception as e:
                    logger.error(f"Keyword extraction failed for job {job.job_id}: {str(e)}")
                    continue

        # Update brief status to completed
        async with async_session() as session:
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if brief:
                    brief.status = "completed"
                    brief.completed_at = datetime.now(UTC)
                    await session.commit()
                    logger.info(f"Brief {brief_id} processing completed successfully")

        return f"Brief {brief_id} processed successfully"

    except Exception as e:
        logger.error(f"Error processing brief {brief_id}: {str(e)}", exc_info=True)
        # Update brief status to failed
        async with async_session() as session:
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if brief:
                    brief.status = "failed"
                    brief.error_message = str(e)
                    brief.completed_at = datetime.now(UTC)
                    await session.commit()
        raise


async def extract_keywords_from_snapshot(ctx: Worker, snapshot_id: int, brief_id: int, source: str = 'competitor') -> str:
    """
    ARQ task to extract keywords from a snapshot using OpenAI.
    
    Args:
        ctx: ARQ worker context
        snapshot_id: ID of the snapshot to process
        brief_id: ID of the associated brief
        source: Source of the snapshot ('competitor' or 'tracked_page')
    
    Returns:
        str: Success/error message
    """
    logger = ctx.get('logger', logging.getLogger(__name__))
    
    try:
        async with async_session() as session:
            async with session.begin():
                # Get the snapshot based on source
                if source == 'competitor':
                    snapshot = await session.get(CompetitorSnapshot, snapshot_id)
                    if not snapshot:
                        raise ValueError(f"CompetitorSnapshot with id {snapshot_id} not found")
                else:
                    snapshot = await session.get(PageSnapshot, snapshot_id)
                    if not snapshot:
                        raise ValueError(f"PageSnapshot with id {snapshot_id} not found")
                
                # Check if keywords have already been extracted
                if (
                    snapshot.page_metadata 
                    and snapshot.page_metadata.get("keyword_extraction_timestamp")
                ):
                    # Check if we have keyword associations
                    if source == 'competitor':
                        stmt = select(CompetitorSnapshotKeyword).where(
                            CompetitorSnapshotKeyword.competitor_snapshot_id == snapshot_id
                        ).limit(1)
                    else:
                        stmt = select(BriefKeyword).where(
                            BriefKeyword.brief_id == brief_id,
                            BriefKeyword.source == 'tracked_page'
                        ).limit(1)
                    
                    result = await session.execute(stmt)
                    has_keywords = result.scalar_one_or_none() is not None
                    
                    if has_keywords:
                        logger.info(f"Keywords already extracted for snapshot {snapshot_id} at {snapshot.page_metadata['keyword_extraction_timestamp']}")
                        return f"Keywords already extracted for snapshot {snapshot_id}"
                
                # Get the brief
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief with id {brief_id} not found")
                
                # Initialize AI service
                ai_service = AIService()
                
                # Prepare request
                request = KeywordExtractionRequest(
                    content=snapshot.markdown_content,
                    language=brief.language.value,
                    max_keywords=20,  # Adjust as needed
                    focus_keyword=brief.focus_keyword
                )
                
                # Extract keywords
                response = await ai_service.extract_keywords(request)
                
                if response.error:
                    logger.error(f"Error extracting keywords: {response.error}")
                    raise Exception(f"AI service error: {response.error}")
                
                # Update snapshot metadata with extraction timestamp
                snapshot.page_metadata = {
                    **(snapshot.page_metadata or {}),
                    "keyword_extraction_timestamp": datetime.now(UTC).isoformat()
                }
                
                # Store keywords in the Keyword table and link them to the snapshot
                for keyword_data in response.keywords:
                    keyword_text = keyword_data["keyword"].strip().lower()  # Normalize keyword text
                    
                    # Check if keyword already exists using select
                    stmt = select(Keyword).where(
                        Keyword.keyword_text == keyword_text,
                        Keyword.language == brief.language.value.lower()  # Normalize language code
                    )
                    result = await session.execute(stmt)
                    keyword = result.scalar_one_or_none()
                    
                    if keyword:
                        # Update existing keyword if the new score is higher
                        if keyword.score is None or keyword_data["relevance_score"] > keyword.score:
                            keyword.score = keyword_data["relevance_score"]
                            keyword.ai_suggested = True
                            keyword.updated_at = datetime.now(UTC)
                            logger.info(f"Updated existing keyword: {keyword_text} with new score: {keyword_data['relevance_score']}")
                    else:
                        try:
                            # Create new keyword if it doesn't exist
                            keyword = Keyword(
                                keyword_text=keyword_text,
                                language=brief.language.value.lower(),  # Normalize language code
                                volume=None,  # Will be updated later with SERP data
                                kd=None,  # Keyword Difficulty, will be updated later
                                score=keyword_data["relevance_score"],
                                suggested=False,
                                ai_suggested=True,
                                competitor_usage=None,  # Will be populated later
                                created_at=datetime.now(UTC),
                                updated_at=datetime.now(UTC)
                            )
                            session.add(keyword)
                            await session.flush()  # Get the keyword ID
                            logger.info(f"Created new keyword: {keyword_text}")
                        except Exception as e:
                            # If we get a unique violation here, try to get the existing keyword again
                            if "unique constraint" in str(e).lower():
                                stmt = select(Keyword).where(
                                    Keyword.keyword_text == keyword_text,
                                    Keyword.language == brief.language.value.lower()
                                )
                                result = await session.execute(stmt)
                                keyword = result.scalar_one_or_none()
                                if not keyword:
                                    raise  # Re-raise if we still can't find it
                            else:
                                raise
                    
                    # Create or update keyword association based on source
                    if source == 'competitor':
                        # Create or update CompetitorSnapshotKeyword link with coverage score
                        stmt = select(CompetitorSnapshotKeyword).where(
                            CompetitorSnapshotKeyword.competitor_snapshot_id == snapshot.id,
                            CompetitorSnapshotKeyword.keyword_id == keyword.id
                        )
                        result = await session.execute(stmt)
                        snapshot_keyword = result.scalar_one_or_none()
                        
                        if not snapshot_keyword:
                            snapshot_keyword = CompetitorSnapshotKeyword(
                                competitor_snapshot_id=snapshot.id,
                                keyword_id=keyword.id,
                                coverage_score=keyword_data["relevance_score"],
                                created_at=datetime.now(UTC),
                                updated_at=datetime.now(UTC)
                            )
                            session.add(snapshot_keyword)
                            logger.info(f"Created new snapshot-keyword link for: {keyword_text}")
                        else:
                            # Update coverage score if needed
                            if keyword_data["relevance_score"] > snapshot_keyword.coverage_score:
                                snapshot_keyword.coverage_score = keyword_data["relevance_score"]
                                snapshot_keyword.updated_at = datetime.now(UTC)
                                logger.info(f"Updated snapshot-keyword score for: {keyword_text}")
                    else:
                        # Create or update BriefKeyword for tracked page
                        stmt = select(BriefKeyword).where(
                            BriefKeyword.brief_id == brief_id,
                            BriefKeyword.keyword_id == keyword.id,
                            BriefKeyword.source == 'tracked_page'
                        )
                        result = await session.execute(stmt)
                        brief_keyword = result.scalar_one_or_none()
                        
                        if not brief_keyword:
                            brief_keyword = BriefKeyword(
                                brief_id=brief_id,
                                keyword_id=keyword.id,
                                source='tracked_page',
                                score=keyword_data["relevance_score"],
                                suggested=True,
                                ai_suggested=True,
                                created_at=datetime.now(UTC),
                                updated_at=datetime.now(UTC)
                            )
                            session.add(brief_keyword)
                            logger.info(f"Created new brief-keyword link for: {keyword_text}")
                        else:
                            # Update score if needed
                            if keyword_data["relevance_score"] > brief_keyword.score:
                                brief_keyword.score = keyword_data["relevance_score"]
                                brief_keyword.updated_at = datetime.now(UTC)
                                logger.info(f"Updated brief-keyword score for: {keyword_text}")
                
                await session.commit()
                return f"Successfully extracted keywords from {source} snapshot {snapshot_id}"
                
    except Exception as e:
        logger.error(f"Error in keyword extraction for snapshot {snapshot_id}: {str(e)}")
        if isinstance(e, Retry):
            raise
        raise Exception(f"Failed to extract keywords: {str(e)}")


async def tracked_page_scrape(ctx: Worker, tracked_page_id: int) -> str:
    """Scrape and analyze a tracked page.
    
    Args:
        ctx: ARQ worker context
        tracked_page_id: ID of the tracked page to analyze
        
    Returns:
        str: Status message
    """
    logger = ctx.get('logger', logging.getLogger(__name__))
    logger.info(f"Starting tracked page scrape for page {tracked_page_id}")
    
    async with async_session() as session:
        try:
            # Get tracked page
            tracked_page = await session.get(TrackedPage, tracked_page_id)
            if not tracked_page:
                raise ValueError(f"Tracked page {tracked_page_id} not found")
            
            # Get scraping service
            scraping_service = ctx.get('scraping_service')
            if not scraping_service:
                raise ValueError("Scraping service not configured")
            
            now = datetime.now(UTC)
            
            # Scrape the page
            try:
                data = await scraping_service.scrape_url(tracked_page.main_url)
                logger.info(f"Successfully scraped page {tracked_page.main_url}")
            except Exception as e:
                logger.error(f"Failed to scrape page {tracked_page.main_url}: {str(e)}")
                # Create failed snapshot
                snapshot = PageSnapshot(
                    tracked_page_id=tracked_page_id,
                    url=tracked_page.main_url,
                    title=tracked_page.title or "",
                    content="",
                    content_hash="",
                    status="failed",
                    error_message=str(e),
                    scraped_at=now,
                    created_at=now,
                    updated_at=now
                )
                session.add(snapshot)
                await session.commit()
                return f"Failed to scrape page: {str(e)}"
            
            # Create successful snapshot
            snapshot = PageSnapshot(
                tracked_page_id=tracked_page_id,
                url=tracked_page.main_url,
                title=data.get('title', tracked_page.title or ""),
                content=data.get('markdown', ''),
                raw_html=data.get('rawHtml', ''),
                markdown_content=data.get('markdown', ''),
                content_hash=str(hash(data.get('rawHtml', ''))),
                status="completed",
                error_message=None,
                page_metadata={
                    "links": data.get('links', []),
                    "warnings": data.get('warning'),
                    "llm_extraction": data.get('llm_extraction'),
                    "screenshot": data.get('screenshot'),
                    "additional_screenshots": data.get('actions', {}).get('screenshots', [])
                },
                scraped_at=now,
                created_at=now,
                updated_at=now
            )
            session.add(snapshot)
            await session.flush()  # Get the snapshot ID
            
            # Queue analysis tasks in parallel
            redis = ctx['redis']
            
            # Queue heading extraction task
            await redis.enqueue_job(
                'extract_headings_from_snapshot',
                snapshot.id,
                _queue_name='default',
                _job_id=f"extract_headings_{snapshot.id}"
            )
            logger.info(f"Queued heading extraction for snapshot {snapshot.id}")
            
            # Queue content analysis task
            await redis.enqueue_job(
                'analyze_page_snapshot',
                snapshot.id,
                _queue_name='default',
                _job_id=f"analyze_snapshot_{snapshot.id}"
            )
            logger.info(f"Queued content analysis for snapshot {snapshot.id}")
            
            # Get brief ID for keyword extraction
            brief = await tracked_page.awaitable_attrs.brief
            if brief:
                # Queue keyword extraction with source=tracked_page
                await redis.enqueue_job(
                    'extract_keywords_from_snapshot',
                    snapshot.id,
                    brief.id,
                    source='tracked_page',
                    _queue_name='default',
                    _job_id=f"keyword_extract_{snapshot.id}"
                )
                logger.info(f"Queued keyword extraction for snapshot {snapshot.id}")
            
            await session.commit()
            return f"Successfully created and queued analysis for snapshot {snapshot.id}"
            
        except Exception as e:
            logger.error(f"Error in tracked_page_scrape: {str(e)}")
            await session.rollback()
            raise

async def analyze_page_snapshot(ctx: Worker, snapshot_id: int) -> str:
    """Analyze a page snapshot's content.
    
    Args:
        ctx: ARQ worker context
        snapshot_id: ID of the snapshot to analyze
        
    Returns:
        str: Status message
    """
    logger = ctx.get('logger', logging.getLogger(__name__))
    logger.info(f"Starting content analysis for snapshot {snapshot_id}")
    
    async with async_session() as session:
        try:
            # Get snapshot
            snapshot = await session.get(PageSnapshot, snapshot_id)
            if not snapshot:
                raise ValueError(f"Snapshot {snapshot_id} not found")
            
            # Get analysis service
            analysis_service = ctx.get('analysis_service')
            if not analysis_service:
                raise ValueError("Analysis service not configured")
            
            now = datetime.now(UTC)
            
            try:
                # Perform content analysis
                analysis_result = await analysis_service.analyze_content(
                    raw_html=snapshot.raw_html,
                    markdown_content=snapshot.markdown_content
                )
                
                # Update snapshot with analysis results
                snapshot.content_analysis = {
                    "version": "1.0",
                    "analyzed_at": now.isoformat(),
                    "structured_data": analysis_result.get('structured_data', {}),
                    "content_elements": analysis_result.get('content_elements', {}),
                    "seo_metrics": analysis_result.get('seo_metrics', {}),
                    "performance_metrics": analysis_result.get('performance_metrics', {})
                }
                snapshot.analyzed_at = now
                snapshot.status = "analyzed"
                
                await session.commit()
                logger.info(f"Successfully analyzed snapshot {snapshot_id}")
                return f"Successfully analyzed snapshot {snapshot_id}"
                
            except Exception as e:
                logger.error(f"Failed to analyze snapshot {snapshot_id}: {str(e)}")
                snapshot.status = "analysis_failed"
                snapshot.error_message = f"Analysis failed: {str(e)}"
                await session.commit()
                return f"Failed to analyze snapshot: {str(e)}"
                
        except Exception as e:
            logger.error(f"Error in analyze_page_snapshot: {str(e)}")
            await session.rollback()
            raise
