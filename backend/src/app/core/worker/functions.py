import asyncio
from urllib.parse import urlparse
from datetime import datetime, UTC, timedelta
from typing import Optional, Dict, Any, List
import json
import httpx
from bs4 import BeautifulSoup
from loguru import logger
import re

import uvloop
from arq.worker import Worker, Retry
from arq.connections import RedisSettings, create_pool
from serpapi import GoogleSearch
from sqlalchemy import select, insert, case, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.dialects.postgresql import insert as pg_insert
import numpy as np

from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.models.seo import Brief, BriefSection, Keyword, TrackedPage, PageSnapshot, SnapshotHeading, BriefKeyword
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
from src.app.services.ai_service import AIService, KeywordExtractionRequest, KeywordGenerationRequest, KeywordEmbeddingRequest, ContentAnalysisRequest, KeywordIntentRequest
from src.app.services.serp_service import SerpService, SerpApiRequest, SerpApiKeywordRequest, SerpApiKeywordResponse
from src.app.services.semrush_service import SemrushService, SemrushKeywordRequest, SemrushKeywordResponse, SemrushKeywordDataRequest
from src.app.core.content_analyzer import ContentAnalyzer
from src.app.core.worker.db import get_db_session
from src.app.core.worker.task_chain import BriefTaskChain
from src.app.core.worker.progress import JobProgress

asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())

def get_deterministic_job_id(job_type: str, entity_id: int, additional_context: str = "") -> str:
    """
    Generate a deterministic job ID that will be the same regardless of when it's created.
    This ensures jobs are only enqueued once until they complete.
    
    Args:
        job_type: Type of job (e.g., 'analyze_content', 'extract_headings')
        entity_id: ID of the entity being processed (e.g., snapshot_id)
        additional_context: Optional string to further specify the job context
        
    Returns:
        A consistent job ID string
    """
    if additional_context:
        return f"{job_type}_{entity_id}_{additional_context}"
    return f"{job_type}_{entity_id}"

# Constants for retries and timeouts
MAX_RETRIES = 3
RETRY_DELAY = 10  # seconds
HTTP_TIMEOUT = 30.0  # seconds
DB_TRANSACTION_TIMEOUT = 10.0  # seconds
JOB_TIMEOUT = 600  # Match ARQ's default
WAIT_TIMEOUT = JOB_TIMEOUT // 2  # Half the job timeout for waiting on results
queue_name = 'arq:queue'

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
        default=5,  # Increased to ensure we catch more competitors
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
    
    # Initialize Redis connection using ARQ's built-in functionality with improved error handling
    try:
        redis_settings = RedisSettings(
            host=settings.REDIS_QUEUE_HOST,
            port=settings.REDIS_QUEUE_PORT,
            password=settings.REDIS_PASSWORD if hasattr(settings, 'REDIS_PASSWORD') and settings.REDIS_PASSWORD else None,
            conn_timeout=5,  # Increase connection timeout
            conn_retries=10,  # Increase retry attempts
            conn_retry_delay=1,  # Delay between retries
            retry_on_timeout=True  # Retry on timeout errors
        )
        logger.info(f"Connecting to Redis at {settings.REDIS_QUEUE_HOST}:{settings.REDIS_QUEUE_PORT}")
        ctx['redis'] = await create_pool(redis_settings)
        logger.info("Successfully connected to Redis")
    except Exception as e:
        logger.error(f"Failed to connect to Redis: {str(e)}")
        raise
        
    ctx['logger'] = logger


async def shutdown(ctx: Worker) -> None:
    """Clean up worker resources."""
    logger.info("Worker shutting down")
    if 'http_client' in ctx:
        await ctx['http_client'].aclose()
    if 'redis' in ctx:
        try:
            await ctx['redis'].aclose()
            logger.info("Redis connection closed successfully")
        except Exception as e:
            logger.error(f"Error closing Redis connection: {str(e)}")
    logger.success("✨ Worker shutdown complete")


def extract_domain(url: str) -> str:
    """Simple helper to extract a domain from a URL."""
    parsed_uri = urlparse(url)
    return parsed_uri.netloc


async def serp_api_search(ctx: Worker, brief_id: int) -> str:
    """
    ARQ task to perform a SERPAPI search for a Brief.
    Uses the brief's focus_keyword with country (gl) and language (hl) to query SERPAPI.
    """
    logger.info(f"Starting SERP search [brief_id={brief_id}]")
    
    try:
        async with get_db_session() as session:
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
                        raise Retry(RETRY_DELAY)

                    # Validate response structure
                    if not response.raw_data:
                        logger.error("Missing raw_data in SERP API response")
                        raise ValueError("Invalid SERP API response format")

                    # Get organic results with fallback
                    organic_results = response.organic_results or []
                    if not organic_results:
                        logger.warning(f"No organic results found for brief {brief_id}")
                        return f"No organic results found for brief {brief_id}"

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
                    competitors_created = []  # Track competitors that were created
                    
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
                        
                        # Add to created competitors list
                        competitors_created.append(competitor.id)

                        # Create BriefCompetitor relationship directly
                        await brief.add_competitor(
                            competitor_page=competitor,
                            is_primary=(i <= 3),  # Top 3 results are primary competitors
                            source="serp"
                        )

                        # Update competitor rank
                        await brief.update_competitor_rank(competitor.id, i)

                        # Create SERP entry for historical tracking
                        serp_entry = SerpEntry(
                            serp_query_id=serp_query.id,
                            url=competitor_url,
                            domain=extract_domain(competitor_url),
                            rank=i,
                            snippet=result.get("snippet") or None,
                            created_at=datetime.now(UTC),
                            updated_at=datetime.now(UTC)
                        )
                        session.add(serp_entry)
                        entries_created += 1
                        logger.info(f"Created SERP entry for URL {competitor_url} at rank {i}")

                    # Update brief status to completed after SERP processing
                    brief.status = "completed"
                    brief.brief_metadata = {
                        **(brief.brief_metadata or {}),
                        "serp_results": entries_created,
                        "completed_at": datetime.now(UTC).isoformat(),
                        "processing_time": (datetime.now(UTC) - brief.created_at).total_seconds()
                    }

                    await session.commit()
                    
                    # REMOVED: No longer queue competitor page scraping jobs here
                    # Let process_brief handle all job orchestration
                    
                    logger.info(f"Successfully created {entries_created} SERP entries for brief {brief_id}")
                    return f"SERP search completed for Brief ID: {brief_id}. Created {entries_created} entries."
                    
                except Exception as e:
                    await serp_service.close()
                    if isinstance(e, Retry):
                        raise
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
    logger_instance: Any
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
    existing_snapshot = result.scalar_one_or_none()  # Get the actual snapshot object
    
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
    logger.info(f"Starting heading extraction [snapshot_id={snapshot_id}]")
    
    try:
        async with get_db_session() as session:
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
                now = datetime.now(UTC)
                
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
                            position=position,
                            created_at=now,
                            updated_at=now,
                            is_deleted=False
                        )
                    else:
                        heading = SnapshotHeading(
                            snapshot_id=snapshot_id,
                            level=level,
                            text=text[:255],  # Truncate to fit in String column
                            position=position,
                            created_at=now,
                            updated_at=now,
                            is_deleted=False
                        )
                    session.add(heading)
                    headings.append(heading)
                    position += 1
                
                # Update snapshot metadata
                snapshot.page_metadata = {
                    **(snapshot.page_metadata or {}),
                    "heading_extraction_timestamp": now.isoformat(),
                    "heading_count": len(headings),
                    "heading_structure": "\n".join([
                        f"H{h.level}: {h.text}" for h in sorted(headings, key=lambda x: x.position)
                    ])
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
    logger.info(f"Starting content analysis [snapshot_id={snapshot_id}]")
    
    try:
        async with get_db_session() as session:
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
    We rely on an external concurrency semaphore in process_brief to limit parallel runs.
    
    Args:
        ctx: ARQ worker context
        competitor_page_id: ID of the CompetitorPage to process
    
    Returns:
        str: Success/error message with snapshot ID if created
        
    Raises:
        Retry: When a retryable error occurs (network issues, timeouts)
        ValueError: When the competitor page doesn't exist
        Exception: For other non-retryable errors
    """
    logger.info(f"🔍 Starting competitor page scrape [competitor_page_id={competitor_page_id}]")
    
    try:
        async with get_db_session() as session:
            async with session.begin():
                # Check if page exists and needs updating
                should_skip, existing_snapshot = await check_snapshot_age(
                    competitor_page_id, session, logger
                )
                
                if should_skip:
                    if existing_snapshot and existing_snapshot.analysis_status != "completed":
                        redis = ctx['redis']
                        # Use unique job ID for analysis
                        job_id = f"analyze_content_{existing_snapshot.id}_{int(datetime.now(UTC).timestamp())}"
                        await redis.enqueue_job(
                            'analyze_competitor_content',
                            existing_snapshot.id,
                            _queue_name='arq:queue',
                            _job_id=job_id
                        )
                        logger.info(f"Queued analysis for existing snapshot [snapshot_id={existing_snapshot.id}, job_id={job_id}]")
                    return f"Competitor page {competitor_page_id} snapshot is still fresh|{existing_snapshot.id}"
                
                competitor_page = await session.get(CompetitorPage, competitor_page_id)
                if not competitor_page:
                    raise ValueError(f"CompetitorPage with id {competitor_page_id} not found")
                
                # Use Firecrawl service to scrape the page
                firecrawl_service = FirecrawlService()
                now = datetime.now(UTC)
                
                try:
                    response = await firecrawl_service.scrape_url(competitor_page.url)
                    if not response or not response.get('success'):
                        error_msg = response.get('error', 'Unknown scraping error') if response else 'Empty response'
                        logger.error(f"❌ Failed to scrape page {competitor_page.url}: {error_msg}")
                        
                        # Create failed snapshot
                        snapshot = CompetitorSnapshot(
                            competitor_page_id=competitor_page_id,
                            scraped_at=now,
                            raw_html='',
                            markdown_content='',
                            content_hash='',
                            status="failed",
                            error_message=error_msg,
                            page_metadata={
                                "error": error_msg,
                                "scraped_at": now.isoformat()
                            },
                            created_at=now,
                            updated_at=now
                        )
                        session.add(snapshot)
                        await session.flush()
                        return f"Failed to scrape competitor page {competitor_page_id}: {error_msg}|{snapshot.id}"
                    
                    data = response.get('data', {})
                    raw_html = data.get('rawHtml', '')
                    markdown = data.get('markdown', '')
                    
                    if not raw_html:
                        error_msg = "Empty HTML content in response"
                        logger.error(f"❌ {error_msg} for {competitor_page.url}")
                        raise Retry(f"Empty content from {competitor_page.url}")
                    
                    logger.info(f"Successfully scraped page {competitor_page.url}")
                    
                    # Create snapshot with successful scrape data
                    snapshot = CompetitorSnapshot(
                        competitor_page_id=competitor_page_id,
                        scraped_at=now,
                        raw_html=raw_html,
                        markdown_content=markdown,
                        content_hash=str(hash(raw_html)),
                        status="completed",
                        error_message=None,
                        page_metadata={
                            "links": data.get('links', []),
                            "warnings": data.get('warning'),
                            "llm_extraction": data.get('llm_extraction'),
                            "screenshot": data.get('screenshot'),
                            "additional_screenshots": data.get('actions', {}).get('screenshots', []),
                            "metadata": data.get('metadata', {}),
                            "scraped_at": now.isoformat()
                        },
                        created_at=now,
                        updated_at=now
                    )
                    session.add(snapshot)
                    await session.flush()  # Get the snapshot ID
                    
                    # Update competitor page metadata
                    competitor_page.page_metadata = {
                        **(competitor_page.page_metadata or {}),
                        "last_scrape": {
                            "timestamp": now.isoformat(),
                            "status": "success",
                            "snapshot_id": snapshot.id
                        }
                    }
                    
                    # Queue analysis tasks with unique job IDs
                    redis = ctx['redis']
                    queue_name = 'arq:queue'  # Use consistent queue name
                    
                    # Queue heading extraction task
                    heading_job_id = get_deterministic_job_id("extract_headings", snapshot.id)
                    heading_job = await redis.enqueue_job(
                        'extract_headings_from_snapshot',
                        snapshot.id,
                        _queue_name=queue_name,
                        _job_id=heading_job_id
                    )
                    if heading_job:
                        logger.info(f"Queued heading extraction [snapshot_id={snapshot.id}, job_id={heading_job_id}]")
                    else:
                        logger.info(f"Heading extraction already queued for snapshot {snapshot.id}")
                    
                    # Queue content analysis task
                    analysis_job_id = get_deterministic_job_id("analyze_content", snapshot.id)
                    analysis_job = await redis.enqueue_job(
                        'analyze_competitor_content',
                        snapshot.id,
                        _queue_name=queue_name,
                        _job_id=analysis_job_id
                    )
                    if analysis_job:
                        logger.info(f"Queued content analysis [snapshot_id={snapshot.id}, job_id={analysis_job_id}]")
                    else:
                        logger.info(f"Content analysis already queued for snapshot {snapshot.id}")
                    
                    return f"Successfully created snapshot for competitor page {competitor_page_id}|{snapshot.id}"
                    
                except (httpx.ReadTimeout, httpx.ConnectTimeout) as e:
                    logger.warning(f"⚠️ Timeout scraping [url={competitor_page.url}]: {str(e)}")
                    raise Retry(f"Timeout scraping {competitor_page.url}")
                except httpx.NetworkError as e:
                    logger.warning(f"⚠️ Network error scraping [url={competitor_page.url}]: {str(e)}")
                    raise Retry(f"Network error scraping {competitor_page.url}")
                except Exception as e:
                    logger.exception(f"❌ Scraping failed [url={competitor_page.url}]: {str(e)}")
                    raise
                
    except (httpx.ReadTimeout, httpx.ConnectTimeout, httpx.NetworkError) as e:
        logger.warning(f"⚠️ Retryable error in competitor page scrape [competitor_page_id={competitor_page_id}]: {str(e)}")
        raise Retry(str(e))
    except Exception as e:
        logger.exception(f"❌ Error in competitor page scrape [competitor_page_id={competitor_page_id}]: {str(e)}")
        raise


async def get_tracked_pages(brief_id: int) -> List[TrackedPage]:
    """
    Get all active tracked pages for a brief.
    
    Args:
        brief_id: ID of the brief to get tracked pages for
        
    Returns:
        List of TrackedPage objects
    """
    logger.info(f"Fetching tracked pages for brief {brief_id}")
    
    async with get_db_session() as session:
        stmt = (
            select(TrackedPage)
            .where(
                TrackedPage.brief_id == brief_id,
                TrackedPage.is_deleted == False
            )
            .order_by(TrackedPage.created_at.desc())
        )
        result = await session.execute(stmt)
        tracked_pages = result.scalars().all()
        
        logger.info(f"Found {len(tracked_pages)} tracked pages for brief {brief_id}")
        return tracked_pages


async def calculate_progress(task_chain: BriefTaskChain, redis) -> int:
    """
    Calculate the progress percentage from the task chain data in Redis.
    
    Args:
        task_chain: The task chain object
        redis: Redis client
        
    Returns:
        int: Progress percentage (0-100)
    """
    try:
        # Get the task chain data from Redis
        task_chain_data = await task_chain.get_task_chain(redis)
        
        # Get the tasks dictionary
        tasks = task_chain_data.get("tasks", {})
        
        # Calculate progress
        if not tasks:
            return 0
            
        completed = sum(1 for done in tasks.values() if done)
        total = len(tasks)
        
        # Calculate percentage
        progress = int((completed / total) * 100) if total > 0 else 0
        
        return progress
    except Exception as e:
        logger.error(f"Error calculating progress: {str(e)}")
        return 0


async def process_brief(ctx: Worker, brief_id: int) -> str:
    """
    ARQ task to process a brief, including:
    1. Scraping tracked pages associated with the brief
    2. Performing SERP search for competitor pages
    3. Scraping competitor pages
    4. Analyzing competitor content
    5. Extracting keywords from competitor content
    
    This function is the central orchestrator for the entire brief processing workflow.
    It schedules and coordinates all jobs, ensuring they are executed in the correct order
    and handles error cases appropriately.
    
    Args:
        ctx: ARQ worker context
        brief_id: ID of the brief to process
        
    Returns:
        String message indicating the final status of the brief processing
    """
    logger.info(f"🚀 Starting brief processing [brief_id={brief_id}]")
    
    # Debug Redis connection
    logger.info(f"Redis connection in context: {ctx.get('redis', 'Not found')}")
    logger.info(f"Context keys: {list(ctx.keys())}")
    
    task_chain = BriefTaskChain(brief_id)
    job_id = ctx.get('job_id')
    
    # Initialize progress tracker
    progress = JobProgress(ctx['redis'])
    
    # Store the Redis connection for reuse
    redis = ctx['redis']
    
    # Define task step descriptions for better UX
    task_descriptions = {
        "initializing": "Setting up the brief processing",
        "tracked_pages": {
            "main": "Processing target pages",
            "steps": {
                "fetch": "Fetching website content",
                "parse": "Parsing HTML content",
                "analyze": "Analyzing page structure"
            }
        },
        "serp_search": {
            "main": "Searching for competitors",
            "steps": {
                "query": "Building search queries",
                "request": "Sending search requests",
                "parse": "Parsing search results"
            }
        },
        "competitor_scraping": {
            "main": "Scraping competitor websites",
            "steps": {
                "fetch": "Downloading competitor content",
                "parse": "Extracting competitor data",
                "analyze": "Analyzing competitor structure"
            }
        },
        "content_analysis": {
            "main": "Analyzing content quality",
            "steps": {
                "extract": "Extracting meaningful content",
                "analyze": "Analyzing content patterns",
                "score": "Scoring content quality"
            }
        },
        "keyword_extraction": {
            "main": "Finding relevant keywords",
            "steps": {
                "extract": "Extracting potential keywords",
                "rank": "Ranking keywords by relevance",
                "group": "Grouping similar keywords"
            }
        }
    }
    
    # Check Redis connection and reconnect if needed
    try:
        # Test Redis connection with a ping
        ping_result = await redis.ping()
        logger.info(f"Redis ping result: {ping_result}")
        if not ping_result:
            logger.warning("Redis ping failed, attempting to reconnect")
            # Reconnect logic would go here if needed
    except Exception as e:
        logger.error(f"Redis connection error: {str(e)}")
        # Try to reconnect to Redis
        try:
            redis_settings = RedisSettings(
                host=settings.REDIS_QUEUE_HOST,
                port=settings.REDIS_QUEUE_PORT,
                password=settings.REDIS_PASSWORD if hasattr(settings, 'REDIS_PASSWORD') and settings.REDIS_PASSWORD else None,
                conn_timeout=5,
                conn_retries=10,
                conn_retry_delay=1,
                retry_on_timeout=True
            )
            logger.info(f"Reconnecting to Redis at {settings.REDIS_QUEUE_HOST}:{settings.REDIS_QUEUE_PORT}")
            ctx['redis'] = await create_pool(redis_settings)
            redis = ctx['redis']
            logger.info("Successfully reconnected to Redis")
        except Exception as reconnect_error:
            logger.error(f"Failed to reconnect to Redis: {str(reconnect_error)}")
    
    # Define the queue name to use consistently
    logger.info(f"Using queue name: {queue_name}")
    
    try:
        # Update initial progress in Redis
        try:
            await progress.update_progress(
                job_id=job_id,
                step="initializing",
                status="in_progress",
                message="Starting brief processing",
                details={
                    "progress": 0,
                    "brief_id": brief_id,
                    "errors": []
                }
            )
        except Exception as e:
            logger.error(f"Failed to update progress: {str(e)}")
        
        async with get_db_session() as session:
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief {brief_id} not found")
                
                # Initialize processing state with task chain
                brief.status = "processing"
                brief.brief_metadata = {
                    **(brief.brief_metadata or {}),
                    "task_chain": await task_chain.to_dict(redis),
                    "processing_started_at": datetime.now(UTC).isoformat()
                }
                await session.commit()
                logger.info("Brief status updated to processing with task chain initialized")

        # Process tracked pages with proper tracking
        await task_chain.set_current_task(redis, 'tracked_pages')
        
        # Update progress in Redis
        try:
            await progress.update_progress(
                job_id=job_id,
                step="tracked_pages",
                status="in_progress",
                message="Processing tracked pages",
                details={
                    "progress": await calculate_progress(task_chain, redis),
                    "brief_id": brief_id,
                    "errors": (await task_chain.get_task_chain(redis)).get("errors", [])
                }
            )
        except Exception as e:
            logger.error(f"Failed to update progress: {str(e)}")
        
        tracked_pages = await get_tracked_pages(brief_id)
        tracked_page_tasks = []
        
        for tracked_page in tracked_pages:
            logger.info(f"Processing tracked page [tracked_page_id={tracked_page.id}]")
            try:
                # Safely enqueue job with retry logic
                max_retries = 3
                retry_count = 0
                job = None
                job_already_queued = False  # Flag to track if job is already in queue
                
                while retry_count < max_retries and job is None and not job_already_queued:
                    try:
                        # Generate a deterministic job ID
                        tracked_page_job_id = get_deterministic_job_id("tracked_page", tracked_page.id, f"brief_{brief_id}")
                        
                        # Use the stored Redis connection directly
                        job = await redis.enqueue_job(
                            "tracked_page_scrape",
                            tracked_page.id,
                            _queue_name=queue_name,  # Use consistent queue name
                            _job_id=tracked_page_job_id
                        )
                        
                        if job is None:
                            # This is not an error - it means the job is already in the queue
                            logger.info(f"Tracked page job for page {tracked_page.id} already in queue or running")
                            # We still need to track this job for completion
                            tracked_page_tasks.append(True)  # Just add a placeholder to indicate we're tracking this
                            job_already_queued = True  # Set flag to indicate job is already queued
                            break  # No need to retry
                        else:
                            logger.info(f"Successfully enqueued job for tracked page {tracked_page.id}")
                            tracked_page_tasks.append(job)
                    except Exception as enqueue_error:
                        retry_count += 1
                        logger.error(f"Error enqueueing job (attempt {retry_count}/{max_retries}): {str(enqueue_error)}")
                        await asyncio.sleep(1)  # Short delay before retry
                
                if job is None and not job_already_queued:
                    error_msg = f"Failed to enqueue tracked page scraping for {tracked_page.id} after {max_retries} attempts"
                    logger.error(error_msg)
                    await task_chain.add_error(redis, 'tracked_pages', error_msg)
            except Exception as e:
                error_msg = f"Failed to queue tracked page {tracked_page.id}: {str(e)}"
                logger.error(error_msg)
                await task_chain.add_error(redis, 'tracked_pages', error_msg)

        # Wait for tracked pages to complete
        if tracked_page_tasks:
            # Filter out None values and handle placeholder values (True)
            valid_jobs = [job for job in tracked_page_tasks if isinstance(job, object) and not isinstance(job, bool)]
            if valid_jobs:
                tracked_results = await asyncio.gather(*[job.result() for job in valid_jobs], return_exceptions=True)
                
                if any(isinstance(result, Exception) for result in tracked_results):
                    failed_pages = [
                        str(result) for result in tracked_results 
                        if isinstance(result, Exception)
                    ]
                    error_msg = f"Some tracked pages failed: {', '.join(failed_pages)}"
                    await task_chain.add_error(redis, 'tracked_pages', error_msg)
                    logger.error(error_msg)
                else:
                    await task_chain.mark_task_complete(redis, 'tracked_pages')
                    logger.info("All tracked pages processed successfully")
            else:
                # All jobs were None or placeholders
                logger.warning("No valid tracked page jobs to process")
                await task_chain.mark_task_complete(redis, 'tracked_pages')
        else:
            await task_chain.mark_task_complete(redis, 'tracked_pages')
            logger.info("No tracked pages to process")

        # Update task chain state in database
        async with get_db_session() as session:
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                brief.brief_metadata["task_chain"] = await task_chain.to_dict(redis)
                await session.commit()

        # Start SERP search
        await task_chain.set_current_task(redis, 'serp_search')
        logger.info(f"Starting SERP search [brief_id={brief_id}]")
        
        # Update progress in Redis
        try:
            await progress.update_progress(
                job_id=job_id,
                step="serp_search",
                status="in_progress",
                message="Searching for competitors in search results",
                details={
                    "progress": await calculate_progress(task_chain, redis),
                    "brief_id": brief_id,
                    "errors": (await task_chain.get_task_chain(redis)).get("errors", [])
                }
            )
        except Exception as e:
            logger.error(f"Failed to update progress: {str(e)}")
        
        try:
            # Safely enqueue SERP job with retry logic
            max_retries = 3
            retry_count = 0
            serp_job = None
            job_already_queued = False  # Flag to track if job is already in queue
            
            while retry_count < max_retries and serp_job is None and not job_already_queued:
                try:
                    # Generate a deterministic job ID
                    serp_job_id = get_deterministic_job_id("serp_search", brief_id)
                    
                    serp_job = await redis.enqueue_job(
                        "serp_api_search",
                        brief_id,
                        _queue_name=queue_name,  # Use consistent queue name
                        _job_id=serp_job_id
                    )
                    
                    if serp_job is None:
                        # This is not an error - it means the job is already in the queue
                        logger.info(f"SERP search job for brief {brief_id} already in queue or running")
                        # We'll need to wait for it to complete
                        serp_job = True  # Just use a placeholder to indicate we're tracking this
                        job_already_queued = True  # Set flag to indicate job is already queued
                        break  # No need to retry
                    else:
                        logger.info(f"Successfully enqueued SERP job for brief {brief_id}")
                except Exception as enqueue_error:
                    retry_count += 1
                    logger.error(f"Error enqueueing SERP job (attempt {retry_count}/{max_retries}): {str(enqueue_error)}")
                    await asyncio.sleep(1)  # Short delay before retry
            
            # Check if job was successfully enqueued
            if serp_job is None and not job_already_queued:
                error_msg = f"Failed to enqueue SERP search job after {max_retries} attempts"
                logger.error(error_msg)
                await task_chain.add_error(redis, 'serp_search', error_msg)
                
                # Update progress in Redis with error
                try:
                    await progress.update_progress(
                        job_id=job_id,
                        step="serp_search",
                        status="failed",
                        message=f"Failed to start SERP search: {error_msg}",
                        details={
                            "progress": await calculate_progress(task_chain, redis),
                            "brief_id": brief_id,
                            "errors": (await task_chain.get_task_chain(redis)).get("errors", [])
                        }
                    )
                except Exception as e:
                    logger.error(f"Failed to update progress: {str(e)}")
                
                # Continue with other tasks instead of failing completely
                await task_chain.mark_task_complete(redis, 'serp_search')
                logger.warning("Skipping SERP search due to enqueuing failure, continuing with other tasks")
            else:
                try:
                    # Wait for SERP search to complete
                    if isinstance(serp_job, bool):
                        # This is a placeholder for a job that was already in the queue
                        # We can't wait for its result, so we'll just mark the task as complete
                        logger.info("SERP search was already running, marking task as complete")
                        await task_chain.mark_task_complete(redis, 'serp_search')
                    else:
                        serp_result = await serp_job.result(timeout=WAIT_TIMEOUT)
                        await task_chain.mark_task_complete(redis, 'serp_search')
                        logger.info(f"SERP search completed: {serp_result}")
                    logger.info(f"Process brief will now handle competitor scraping as the central orchestrator")
                except Exception as e:
                    error_msg = f"SERP search job failed: {str(e)}"
                    logger.error(error_msg)
                    await task_chain.add_error(redis, 'serp_search', error_msg)
                    
                    # Update progress in Redis with error
                    try:
                        await progress.update_progress(
                            job_id=job_id,
                            step="serp_search",
                            status="failed",
                            message=f"SERP search failed: {error_msg}",
                            details={
                                "progress": await calculate_progress(task_chain, redis),
                                "brief_id": brief_id,
                                "errors": (await task_chain.get_task_chain(redis)).get("errors", [])
                            }
                        )
                    except Exception as e:
                        logger.error(f"Failed to update progress: {str(e)}")
                    
                    # Continue with other tasks instead of failing completely
                    await task_chain.mark_task_complete(redis, 'serp_search')
                    logger.warning("SERP search failed, but continuing with other tasks")
            
            # Queue competitor scraping
            await task_chain.set_current_task(redis, 'competitor_scraping')
            
            # Update progress in Redis
            try:
                await progress.update_progress(
                    job_id=job_id,
                    step="competitor_scraping",
                    status="in_progress",
                    message="Scraping competitor content",
                    details={
                        "progress": await calculate_progress(task_chain, redis),
                        "brief_id": brief_id,
                        "errors": (await task_chain.get_task_chain(redis)).get("errors", [])
                    }
                )
            except Exception as e:
                logger.error(f"Failed to update progress: {str(e)}")
            
            # Get competitor pages from SERP results
            async with get_db_session() as session:
                stmt = (
                    select(CompetitorPage)
                    .join(BriefCompetitor)
                    .where(BriefCompetitor.brief_id == brief_id)
                )
                result = await session.execute(stmt)
                competitors = result.scalars().all()
                
                logger.info(f"Found {len(competitors)} competitors to process for brief {brief_id}")
                
                competitor_tasks = []
                for competitor in competitors:
                    try:
                        # Safely enqueue competitor job with retry logic
                        max_retries = 3
                        retry_count = 0
                        job = None
                        job_already_queued = False  # Flag to track if job is already in queue
                        
                        while retry_count < max_retries and job is None and not job_already_queued:
                            try:
                                # Generate a deterministic job ID
                                competitor_job_id = get_deterministic_job_id("competitor_scrape", competitor.id, f"brief_{brief_id}")
                                
                                job = await redis.enqueue_job(
                                    'competitor_page_scrape',
                                    competitor.id,
                                    _queue_name=queue_name,  # Use consistent queue name
                                    _job_id=competitor_job_id
                                )
                                
                                if job is None:
                                    # This is not an error - it means the job is already in the queue
                                    logger.info(f"Competitor scraping job for competitor {competitor.id} already in queue or running")
                                    # We still need to track this job for completion
                                    competitor_tasks.append(True)  # Just add a placeholder to indicate we're tracking this
                                    job_already_queued = True  # Set flag to indicate job is already queued
                                    break  # No need to retry
                                else:
                                    logger.info(f"Successfully enqueued job for competitor {competitor.id}")
                                    competitor_tasks.append(job)
                            except Exception as enqueue_error:
                                retry_count += 1
                                logger.error(f"Error enqueueing competitor job (attempt {retry_count}/{max_retries}): {str(enqueue_error)}")
                                await asyncio.sleep(1)  # Short delay before retry
                        
                        if job is None and not job_already_queued:
                            error_msg = f"Failed to enqueue competitor scraping for {competitor.id} after {max_retries} attempts"
                            logger.error(error_msg)
                            await task_chain.add_error(redis, 'competitor_scraping', error_msg)
                    except Exception as e:
                        error_msg = f"Failed to queue competitor {competitor.id}: {str(e)}"
                        logger.error(error_msg)
                        await task_chain.add_error(redis, 'competitor_scraping', error_msg)

                # Wait for competitor scraping to complete
                if competitor_tasks:
                    # Filter out None values and handle placeholder values (True)
                    valid_jobs = [job for job in competitor_tasks if isinstance(job, object) and not isinstance(job, bool)]
                    if valid_jobs:
                        competitor_results = await asyncio.gather(*[job.result() for job in valid_jobs], return_exceptions=True)
                        
                        if any(isinstance(result, Exception) for result in competitor_results):
                            failed_competitors = [
                                str(result) for result in competitor_results 
                                if isinstance(result, Exception)
                            ]
                            error_msg = f"Some competitor scraping failed: {', '.join(failed_competitors)}"
                            await task_chain.add_error(redis, 'competitor_scraping', error_msg)
                            logger.error(error_msg)
                        else:
                            await task_chain.mark_task_complete(redis, 'competitor_scraping')
                            logger.info("All competitors scraped successfully")
                    else:
                        # All jobs were None or placeholders
                        logger.warning("No valid competitor jobs to process")
                        await task_chain.mark_task_complete(redis, 'competitor_scraping')
                else:
                    await task_chain.mark_task_complete(redis, 'competitor_scraping')
                    logger.info("No competitors to scrape")

                # Start content analysis
                await task_chain.set_current_task(redis, 'content_analysis')
                
                # Update progress in Redis
                try:
                    await progress.update_progress(
                        job_id=job_id,
                        step="content_analysis",
                        status="in_progress",
                        message="Analyzing content and extracting insights",
                        details={
                            "progress": await calculate_progress(task_chain, redis),
                            "brief_id": brief_id,
                            "errors": (await task_chain.get_task_chain(redis)).get("errors", [])
                        }
                    )
                except Exception as e:
                    logger.error(f"Failed to update progress: {str(e)}")
                
                analysis_tasks = []
                
                # Analyze competitor content - FIX: Query for actual snapshot IDs first
                for competitor in competitors:
                    try:
                        # Get the latest snapshot for this competitor page
                        snapshot_query = (
                            select(CompetitorSnapshot)
                            .where(CompetitorSnapshot.competitor_page_id == competitor.id)
                            .order_by(CompetitorSnapshot.scraped_at.desc())
                            .limit(1)
                        )
                        snapshot_result = await session.execute(snapshot_query)
                        snapshot = snapshot_result.scalar_one_or_none()
                        
                        if not snapshot:
                            logger.warning(f"No snapshot found for competitor page {competitor.id}, skipping analysis")
                            continue
                            
                        logger.info(f"Found snapshot {snapshot.id} for competitor page {competitor.id}")
                        
                        # Safely enqueue analysis job with retry logic
                        max_retries = 3
                        retry_count = 0
                        job = None
                        job_already_queued = False  # Flag to track if job is already in queue
                        
                        while retry_count < max_retries and job is None and not job_already_queued:
                            try:
                                # Generate a deterministic job ID
                                analysis_job_id = get_deterministic_job_id("analyze_content", snapshot.id)
                                
                                job = await redis.enqueue_job(
                                    'analyze_competitor_content',
                                    snapshot.id,  # Use the actual snapshot ID, not competitor.id
                                    _queue_name=queue_name,  # Use consistent queue name
                                    _job_id=analysis_job_id
                                )
                                
                                if job is None:
                                    # This is not an error - it means the job is already in the queue
                                    logger.info(f"Analysis job for snapshot {snapshot.id} already in queue or running")
                                    # We still need to track this job for completion
                                    analysis_tasks.append(True)  # Just add a placeholder to indicate we're tracking this
                                    job_already_queued = True  # Set flag to indicate job is already queued
                                    break  # No need to retry
                                else:
                                    logger.info(f"Successfully enqueued analysis job for snapshot {snapshot.id} (competitor {competitor.id})")
                                    analysis_tasks.append(job)
                            except Exception as enqueue_error:
                                retry_count += 1
                                logger.error(f"Error enqueueing analysis job (attempt {retry_count}/{max_retries}): {str(enqueue_error)}")
                                await asyncio.sleep(1)  # Short delay before retry
                        
                        if job is None and not job_already_queued:
                            error_msg = f"Failed to enqueue content analysis for snapshot {snapshot.id} (competitor {competitor.id}) after {max_retries} attempts"
                            logger.error(error_msg)
                            await task_chain.add_error(redis, 'content_analysis', error_msg)
                    except Exception as e:
                        error_msg = f"Failed to queue analysis for competitor {competitor.id}: {str(e)}"
                        logger.error(error_msg)
                        await task_chain.add_error(redis, 'content_analysis', error_msg)

                # Wait for content analysis to complete
                if analysis_tasks:
                    # Filter out None values and handle placeholder values (True)
                    valid_jobs = [job for job in analysis_tasks if isinstance(job, object) and not isinstance(job, bool)]
                    placeholder_jobs = [job for job in analysis_tasks if isinstance(job, bool)]
                    
                    if valid_jobs:
                        analysis_results = await asyncio.gather(*[job.result() for job in valid_jobs], return_exceptions=True)
                        
                        if any(isinstance(result, Exception) for result in analysis_results):
                            failed_analysis = [
                                str(result) for result in analysis_results 
                                if isinstance(result, Exception)
                            ]
                            error_msg = f"Some content analysis failed: {', '.join(failed_analysis)}"
                            await task_chain.add_error(redis, 'content_analysis', error_msg)
                            logger.error(error_msg)
                        else:
                            await task_chain.mark_task_complete(redis, 'content_analysis')
                            logger.info("All content analysis completed successfully")
                    else:
                        # All jobs were None or placeholders
                        if placeholder_jobs:
                            logger.info(f"All {len(placeholder_jobs)} content analysis jobs were already in queue - marking task as complete")
                        else:
                            logger.warning("No valid analysis jobs to process")
                        await task_chain.mark_task_complete(redis, 'content_analysis')
                else:
                    await task_chain.mark_task_complete(redis, 'content_analysis')
                    logger.info("No content to analyze")

                # Start keyword extraction
                await task_chain.set_current_task(redis, 'keyword_extraction')
                
                # Update progress in Redis
                try:
                    await progress.update_progress(
                        job_id=job_id,
                        step="keyword_extraction",
                        status="in_progress",
                        message="Extracting and analyzing keywords",
                        details={
                            "progress": await calculate_progress(task_chain, redis),
                            "brief_id": brief_id,
                            "errors": (await task_chain.get_task_chain(redis)).get("errors", [])
                        }
                    )
                except Exception as e:
                    logger.error(f"Failed to update progress: {str(e)}")
                
                try:
                    keyword_job_id = get_deterministic_job_id("full_keyword_extraction", brief_id)
                    job = await redis.enqueue_job(
                        'extract_keywords',
                        brief_id,
                        _queue_name=queue_name,  # Use consistent queue name
                        _job_id=keyword_job_id
                    )

                    if job is None:
                        logger.warning(f"Failed to enqueue keyword extraction job for brief {brief_id}")
                    else:
                        result = await job.result()
                        if isinstance(result, Exception):
                            await task_chain.add_error(redis, 'keyword_extraction', str(result))
                            logger.error(result)
                        else:
                            await task_chain.mark_task_complete(redis, 'keyword_extraction')
                            logger.info("Keyword extraction completed successfully")
                except Exception as e:
                    error_msg = f"Failed to queue keyword extraction for competitor {competitor.id}: {str(e)}"
                    logger.error(error_msg)
                    await task_chain.add_error(redis, 'keyword_extraction', error_msg)
                            
                # keyword_tasks = []
                # # FIX: Query for actual snapshot IDs first for keyword extraction
                # for competitor in competitors:
                #     try:
                #         # Get the latest snapshot for this competitor page
                #         snapshot_query = (
                #             select(CompetitorSnapshot)
                #             .where(CompetitorSnapshot.competitor_page_id == competitor.id)
                #             .order_by(CompetitorSnapshot.scraped_at.desc())
                #             .limit(1)
                #         )
                #         snapshot_result = await session.execute(snapshot_query)
                #         snapshot = snapshot_result.scalar_one_or_none()
                        
                #         if not snapshot:
                #             logger.warning(f"No snapshot found for competitor page {competitor.id}, skipping keyword extraction")
                #             continue
                            
                #         logger.info(f"Found snapshot {snapshot.id} for competitor page {competitor.id} for keyword extraction")
                        
                #         # Safely enqueue keyword extraction job with retry logic
                #         max_retries = 3
                #         retry_count = 0
                #         job = None
                #         job_already_queued = False  # Flag to track if job is already in queue
                        
                #         while retry_count < max_retries and job is None and not job_already_queued:
                #             try:
                #                 # Generate a deterministic job ID
                #                 keyword_job_id = get_deterministic_job_id("extract_keywords", snapshot.id, f"brief_{brief_id}")
                                
                #                 job = await redis.enqueue_job(
                #                     'extract_keywords_from_snapshot',
                #                     snapshot.id,  # Use the actual snapshot ID, not competitor.id
                #                     brief_id,
                #                     'competitor',
                #                     _queue_name=queue_name,  # Use consistent queue name
                #                     _job_id=keyword_job_id
                #                 )
                                
                #                 if job is None:
                #                     # This is not an error - it means the job is already in the queue
                #                     logger.info(f"Keyword extraction job for snapshot {snapshot.id} already in queue or running")
                #                     # We still need to track this job for completion
                #                     keyword_tasks.append(True)  # Just add a placeholder to indicate we're tracking this
                #                     job_already_queued = True  # Set flag to indicate job is already queued
                #                     break  # No need to retry
                #                 else:
                #                     logger.info(f"Successfully enqueued keyword extraction job for snapshot {snapshot.id} (competitor {competitor.id})")
                #                     keyword_tasks.append(job)
                #             except Exception as enqueue_error:
                #                 retry_count += 1
                #                 logger.error(f"Error enqueueing keyword extraction job (attempt {retry_count}/{max_retries}): {str(enqueue_error)}")
                #                 await asyncio.sleep(1)  # Short delay before retry
                        
                #         if job is None and not job_already_queued:
                #             error_msg = f"Failed to enqueue keyword extraction for snapshot {snapshot.id} (competitor {competitor.id}) after {max_retries} attempts"
                #             logger.error(error_msg)
                #             await task_chain.add_error(redis, 'keyword_extraction', error_msg)
                #     except Exception as e:
                #         error_msg = f"Failed to queue keyword extraction for competitor {competitor.id}: {str(e)}"
                #         logger.error(error_msg)
                #         await task_chain.add_error(redis, 'keyword_extraction', error_msg)

                # # Wait for keyword extraction to complete
                # if keyword_tasks:
                #     # Filter out None values and handle placeholder values (True)
                #     valid_jobs = [job for job in keyword_tasks if isinstance(job, object) and not isinstance(job, bool)]
                #     placeholder_jobs = [job for job in keyword_tasks if isinstance(job, bool)]
                    
                #     if valid_jobs:
                #         keyword_results = await asyncio.gather(*[job.result() for job in valid_jobs], return_exceptions=True)
                        
                #         if any(isinstance(result, Exception) for result in keyword_results):
                #             failed_extractions = [
                #                 str(result) for result in keyword_results 
                #                 if isinstance(result, Exception)
                #             ]
                #             error_msg = f"Some keyword extractions failed: {', '.join(failed_extractions)}"
                #             await task_chain.add_error(redis, 'keyword_extraction', error_msg)
                #             logger.error(error_msg)
                #         else:
                #             await task_chain.mark_task_complete(redis, 'keyword_extraction')
                #             logger.info("All keyword extractions completed successfully")
                #     else:
                #         # All jobs were None or placeholders
                #         if placeholder_jobs:
                #             logger.info(f"All {len(placeholder_jobs)} keyword extraction jobs were already in queue - marking task as complete")
                #         else:
                #             logger.warning("No valid keyword extraction jobs to process")
                #         await task_chain.mark_task_complete(redis, 'keyword_extraction')
                # else:
                #     logger.info("No keywords to extract")
                #     await task_chain.mark_task_complete(redis, 'keyword_extraction')

                # Update final status based on task chain state
                brief.brief_metadata["task_chain"] = await task_chain.to_dict(redis)
                
                # Get task chain data
                task_chain_data = await task_chain.get_task_chain(redis)
                tasks = task_chain_data.get("tasks", {})
                errors = task_chain_data.get("errors", [])
                
                # Check if all tasks are complete (regardless of errors)
                all_tasks_complete = all(tasks.values()) if tasks else False
                
                if all_tasks_complete:
                    # If there are errors, but they're not critical, still mark as completed
                    # We'll store the errors in metadata for reference
                    if errors:
                        logger.warning(f"Brief {brief_id} completed with non-critical errors: {errors}")
                        brief.status = "completed_with_warnings"
                        brief.completed_at = datetime.now(UTC)
                        brief.brief_metadata["completed_at"] = brief.completed_at.isoformat()
                        brief.brief_metadata["warnings"] = errors
                        
                        # First commit the database changes
                        await session.commit()
                        
                        # Then update final progress in Redis
                        try:
                            await progress.update_progress(
                                job_id=job_id,
                                step="completed_with_warnings",
                                status="completed",
                                message="Brief processing completed with warnings",
                                details={
                                    "progress": 100,
                                    "brief_id": brief_id,
                                    "warnings": errors,
                                    "completed_at": brief.completed_at.isoformat()
                                }
                            )
                            
                            # Explicitly clean up any sub-jobs that might still be in Redis
                            # This ensures they can be reprocessed if needed
                            for task_id in task_chain.get_all_task_ids():
                                try:
                                    # Handle task IDs with different formats
                                    if '_' in task_id:
                                        parts = task_id.split('_')
                                        if len(parts) >= 2 and parts[-1].isdigit():
                                            # Format: task_type_entity_id
                                            task_type = '_'.join(parts[:-1])
                                            entity_id = int(parts[-1])
                                            task_job_id = get_deterministic_job_id(task_type, entity_id)
                                        else:
                                            # Just use the task_id as is
                                            task_job_id = task_id
                                    else:
                                        # Just use the task_id as is
                                        task_job_id = task_id
                                        
                                    # Remove job result to allow reprocessing
                                    result_key = f"arq:result:{task_job_id}"
                                    await redis.delete(result_key)
                                    logger.info(f"Cleaned up result for task {task_id}: {task_job_id}")
                                except Exception as e:
                                    logger.warning(f"Failed to clean up task {task_id}: {str(e)}")
                        except Exception as e:
                            logger.error(f"Failed to update progress: {str(e)}")
                    else:
                        # No errors, mark as fully completed
                        brief.status = "completed"
                        brief.completed_at = datetime.now(UTC)
                        brief.brief_metadata["completed_at"] = brief.completed_at.isoformat()
                        
                        # First commit the database changes
                        await session.commit()
                        
                        # Then update final progress in Redis
                        try:
                            await progress.update_progress(
                                job_id=job_id,
                                step="completed",
                                status="completed",
                                message="Brief processing completed successfully",
                                details={
                                    "progress": 100,
                                    "brief_id": brief_id,
                                    "completed_at": brief.completed_at.isoformat()
                                }
                            )
                            
                            # Explicitly clean up any sub-jobs that might still be in Redis
                            # This ensures they can be reprocessed if needed
                            for task_id in task_chain.get_all_task_ids():
                                try:
                                    # Handle task IDs with different formats
                                    if '_' in task_id:
                                        parts = task_id.split('_')
                                        if len(parts) >= 2 and parts[-1].isdigit():
                                            # Format: task_type_entity_id
                                            task_type = '_'.join(parts[:-1])
                                            entity_id = int(parts[-1])
                                            task_job_id = get_deterministic_job_id(task_type, entity_id)
                                        else:
                                            # Just use the task_id as is
                                            task_job_id = task_id
                                    else:
                                        # Just use the task_id as is
                                        task_job_id = task_id
                                        
                                    # Remove job result to allow reprocessing
                                    result_key = f"arq:result:{task_job_id}"
                                    await redis.delete(result_key)
                                    logger.info(f"Cleaned up result for task {task_id}: {task_job_id}")
                                except Exception as e:
                                    logger.warning(f"Failed to clean up task {task_id}: {str(e)}")
                        except Exception as e:
                            logger.error(f"Failed to update progress: {str(e)}")
                else:
                    # If there are errors, mark as failed
                    if errors:
                        brief.status = "failed"
                        brief.brief_metadata["error_message"] = errors[0].get("error")
                        
                        # First commit the database changes
                        await session.commit()
                        
                        # Then update final progress in Redis with error
                        try:
                            await progress.update_progress(
                                job_id=job_id,
                                step="failed",
                                status="failed",
                                message=f"Brief processing failed: {brief.brief_metadata['error_message']}",
                                details={
                                    "progress": await calculate_progress(task_chain, redis),
                                    "brief_id": brief_id,
                                    "errors": errors
                                }
                            )
                            
                            # Explicitly clean up any sub-jobs that might still be in Redis
                            # This ensures they can be reprocessed if needed
                            for task_id in task_chain.get_all_task_ids():
                                try:
                                    # Handle task IDs with different formats
                                    if '_' in task_id:
                                        parts = task_id.split('_')
                                        if len(parts) >= 2 and parts[-1].isdigit():
                                            # Format: task_type_entity_id
                                            task_type = '_'.join(parts[:-1])
                                            entity_id = int(parts[-1])
                                            task_job_id = get_deterministic_job_id(task_type, entity_id)
                                        else:
                                            # Just use the task_id as is
                                            task_job_id = task_id
                                    else:
                                        # Just use the task_id as is
                                        task_job_id = task_id
                                        
                                    # Remove job result to allow reprocessing
                                    result_key = f"arq:result:{task_job_id}"
                                    await redis.delete(result_key)
                                    logger.info(f"Cleaned up result for task {task_id}: {task_job_id}")
                                except Exception as e:
                                    logger.warning(f"Failed to clean up task {task_id}: {str(e)}")
                        except Exception as e:
                            logger.error(f"Failed to update progress: {str(e)}")
                    else:
                        # No errors but not all tasks complete - this is an unexpected state
                        logger.error(f"Brief {brief_id} in unexpected state: Not all tasks complete but no errors recorded")
                        brief.status = "failed"
                        brief.brief_metadata["error_message"] = "Brief processing incomplete with no specific errors"
                        
                        # Commit the database changes
                        await session.commit()
                
                # Remove the duplicate commit here since we've moved it up into each condition
                # await session.commit()
                
                return f"Brief {brief_id} processing completed with status: {brief.status}"

        except Exception as e:
            error_msg = f"SERP search failed: {str(e)}"
            logger.error(error_msg)
            await task_chain.add_error(redis, 'serp_search', error_msg)
            
            async with get_db_session() as session:
                brief = await session.get(Brief, brief_id)
                brief.status = "failed"
                brief.brief_metadata["task_chain"] = await task_chain.to_dict(redis)
                brief.brief_metadata["error"] = error_msg
                brief.brief_metadata["failed_at"] = datetime.now(UTC).isoformat()
                await session.commit()
            
            raise

    except Exception as e:
        error_msg = f"Brief processing failed: {str(e)}"
        logger.error(error_msg)
        
        # Update progress in Redis with error
        try:
            # Handle the case where task_chain is None
            progress_value = 0
            errors = []
            if task_chain:
                try:
                    progress_value = await calculate_progress(task_chain, redis)
                    errors = (await task_chain.get_task_chain(redis)).get("errors", [])
                except Exception as calc_error:
                    logger.error(f"Error getting task chain data: {str(calc_error)}")
            
            await progress.update_progress(
                job_id=job_id,
                step="error",
                status="failed",
                message=error_msg,
                details={
                    "progress": progress_value,
                    "brief_id": brief_id,
                    "errors": errors or [{"task": "process_brief", "error": str(e), "timestamp": datetime.now(UTC).isoformat()}]
                }
            )
        except Exception as e:
            logger.error(f"Failed to update error status: {str(e)}")
        
        # Update brief status in database
        try:
            async with get_db_session() as session:
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if brief:
                        brief.status = "failed"
                        brief.brief_metadata = {
                            **(brief.brief_metadata or {}),
                            "error_message": error_msg,
                            "failed_at": datetime.now(UTC).isoformat()
                        }
                        await session.commit()
        except Exception as db_error:
            logger.error(f"Failed to update brief status: {str(db_error)}")
        
        raise


async def extract_keywords_from_snapshot(ctx: Worker, snapshot_id: int, brief_id: int, source: str = 'competitor') -> str:
    """Extract keywords from a snapshot using OpenAI."""
    log = logger.bind(snapshot_id=snapshot_id, brief_id=brief_id, source=source)
    log.info("Starting keyword extraction")
    
    try:
        async with get_db_session() as session:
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
                    log.info(f"Keywords already extracted for snapshot {snapshot_id} at {snapshot.page_metadata['keyword_extraction_timestamp']}")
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
                log.error(f"Error extracting keywords: {response.error}")
                raise Exception(f"AI service error: {response.error}")
            
            # Update snapshot metadata with extraction timestamp
            snapshot.page_metadata = {
                **(snapshot.page_metadata or {}),
                "keyword_extraction_timestamp": datetime.now(UTC).isoformat()
            }
            
            # Store keywords in the Keyword table and link them to the snapshot
            for keyword_data in response.keywords:
                keyword_text = keyword_data["keyword"].strip().lower()  # Normalize keyword text
                
                try:
                    # Use PostgreSQL-specific insert with ON CONFLICT
                    stmt = (
                        pg_insert(Keyword)
                        .values(
                            keyword_text=keyword_text,
                            language=brief.language.value.lower(),
                            created_at=datetime.now(UTC),
                            is_deleted=False
                        )
                        .on_conflict_do_nothing(
                            index_elements=['keyword_text']
                        )
                        .returning(Keyword.id)
                    )
                    result = await session.execute(stmt)
                    keyword_id = result.scalar_one_or_none()
                    
                    # If keyword_id is None, it means the keyword already exists, so get its ID
                    if keyword_id is None:
                        stmt = select(Keyword.id).where(Keyword.keyword_text == keyword_text)
                        result = await session.execute(stmt)
                        keyword_id = result.scalar_one()
                    
                    # Create snapshot-keyword link if not exists
                    if source == 'competitor':
                        snapshot_keyword_stmt = (
                            pg_insert(CompetitorSnapshotKeyword)
                            .values(
                                competitor_snapshot_id=snapshot.id,
                                keyword_id=keyword_id,
                                coverage_score=keyword_data["relevance_score"],
                                created_at=datetime.now(UTC),
                                updated_at=datetime.now(UTC),
                                is_deleted=False
                            )
                            .on_conflict_do_nothing(
                                constraint='uq_competitor_snapshot_keyword'
                            )
                        )
                        await session.execute(snapshot_keyword_stmt)
                    
                    # Create brief-keyword link if not exists
                    brief_keyword_stmt = (
                        pg_insert(BriefKeyword)
                        .values(
                            brief_id=brief_id,
                            keyword_id=keyword_id,
                            score=keyword_data["relevance_score"],
                            suggested=True,
                            ai_suggested=True,
                            is_primary=False,
                            created_at=datetime.now(UTC),
                            updated_at=datetime.now(UTC),
                            is_deleted=False
                        )
                        .on_conflict_do_update(
                            index_elements=['brief_id', 'keyword_id'],
                            set_=dict(
                                score=keyword_data["relevance_score"],
                                suggested=True,
                                ai_suggested=True,
                                updated_at=datetime.now(UTC)
                            )
                        )
                    )
                    await session.execute(brief_keyword_stmt)
                    
                except Exception as e:
                    logger.error(f"Error processing keyword '{keyword_text}': {str(e)}")
                    continue
            
            await session.commit()
            return f"Successfully extracted keywords from {source} snapshot {snapshot_id}"
            
    except Exception as e:
        log.error(f"Error in keyword extraction: {str(e)}")
        if isinstance(e, Retry):
            raise
        raise Exception(f"Failed to extract keywords: {str(e)}")

async def get_google_autocomplete_suggestions(ctx: Worker, brief_id: int) -> list[str]:
    """Get autocomplete suggestions for a query.
    
    Args:
        ctx: ARQ worker context
        brief_id: ID of the associated brief
    Returns:
        SerpApiKeywordResponse
    """
    logger.info(f"Getting autocomplete suggestions for: {brief_id}")
    try:
        async with async_session() as session:
            brief = await session.get(Brief, brief_id)
            if not brief:
                raise ValueError(f"Brief with id {brief_id} not found")
            service = ctx.get('serp_service')
            if not service:
                raise ValueError("SERP service not configured")
            # async with session.begin():
            request = SerpApiKeywordRequest(
                query=brief.focus_keyword,
                gl=brief.country.value,
                hl=brief.language.value,
                google_domain="google.com",
            )
            response = await service.get_autocomplete_suggestions(request)
            if response.error:
                logger.error(f"Error getting autocomplete suggestions: {response.error}")
                raise Exception(f"SERP API error: {response.error}")
            
            keyword_ids = []
            for keyword_data in response.keywords:
                keyword_text = keyword_data.strip().lower()

                stmt = select(Keyword).where(
                    Keyword.keyword_text == keyword_text,
                    Keyword.language == brief.language.value.lower()
                )
                result = await session.execute(stmt)
                keyword = result.scalar_one_or_none()
                if not keyword:
                    try:
                        keyword = Keyword(
                            keyword_text=keyword_text,
                            language=brief.language.value.lower(),
                            volume=None,
                            kd=None,
                            score=None,
                            suggested=False,
                            ai_suggested=False,
                            competitor_usage=None,
                            created_at=datetime.now(UTC),
                            updated_at=datetime.now(UTC)
                        )
                        session.add(keyword)
                        await session.flush()
                        logger.info(f"Created new keyword: {keyword_text}")
                    except Exception as e:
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
                # Create or update BriefKeyword for tracked page
                stmt = select(BriefKeyword).where(
                    BriefKeyword.brief_id == brief_id,
                    BriefKeyword.keyword_id == keyword.id,
                )
                result = await session.execute(stmt)
                brief_keyword = result.scalar_one_or_none()
                
                if not brief_keyword:
                    brief_keyword = BriefKeyword(
                        brief_id=brief_id,
                        keyword_id=keyword.id,
                        suggested=True,
                        ai_suggested=True,
                        created_at=datetime.now(UTC),
                        updated_at=datetime.now(UTC)
                    )
                    session.add(brief_keyword)
                    logger.info(f"Created new brief-keyword link for: {keyword_text}")
                keyword_ids.append(keyword.id)
                
            await session.commit()
            return keyword_ids
    except Exception as e:
        logger.error(f"Error getting autocomplete suggestions: {str(e)}")
        raise

async def generate_keywords_from_seed(ctx: Worker, brief_id: int, seed_keyword_id: int) -> str:
    """Generate keywords from a seed list.
    
    Args:
        ctx: ARQ worker context
        brief_id: Brief ID
        seed_keyword_id: Seed keyword ID
    Returns:
        str: Status message
    """

    logger.info(f"Generating keywords from seed: {seed_keyword_id}")
    try:
        async with async_session() as session:
            brief = await session.get(Brief, brief_id)
            if not brief:
                raise ValueError(f"Brief not found: {brief_id}")
            language = brief.language.value.lower()
            seed_keyword = await session.get(Keyword, seed_keyword_id)
            if not seed_keyword:
                raise ValueError(f"Seed keyword not found: {seed_keyword_id}")
            result = await session.execute(
                select(BriefKeyword.intent)
                .where(
                    BriefKeyword.brief_id == brief_id,
                    BriefKeyword.is_primary.is_(True)
                )
            )
            intent = result.scalar_one_or_none()
            if not intent:
                intent = "1"
                logger.warning(f"Intent not found for focus keyword")
            service = ctx.get('ai_service')
            if not service:
                raise ValueError("AI service not configured")
            
            response = await service.generate_keywords_from_seed(KeywordGenerationRequest(
                seed_keyword=seed_keyword.keyword_text,
                language=language,
                keyword_intent=intent
            ))
            if response.error:
                logger.error(f"Error generating keywords from seed: {response.error}")
                raise Retry(defer=RETRY_DELAY)
            for keyword_data in response.keywords:
                keyword_text = keyword_data["keyword"].strip().lower()
                stmt = select(Keyword).where(
                    Keyword.keyword_text == keyword_text,
                    Keyword.language == language
                )
                result = await session.execute(stmt)
                keyword = result.scalar_one_or_none()
                if not keyword:
                    try:
                        keyword = Keyword(
                            keyword_text=keyword_text,
                            language=language,
                            volume=None,
                            kd=None,
                            score=None,
                            suggested=False,
                            ai_suggested=False,
                            competitor_usage=None,
                            created_at=datetime.now(UTC),
                            updated_at=datetime.now(UTC)
                        )
                        session.add(keyword)
                        await session.flush()
                        logger.info(f"Created new keyword: {keyword_text}")
                    except Exception as e:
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
                stmt = select(BriefKeyword).where(
                    BriefKeyword.brief_id == brief_id,
                    BriefKeyword.keyword_id == keyword.id,
                )
                result = await session.execute(stmt)
                brief_keyword = result.scalar_one_or_none()
                
                if not brief_keyword:
                    brief_keyword = BriefKeyword(
                        brief_id=brief_id,
                        keyword_id=keyword.id,
                        intent=keyword_data["intent"],
                        suggested=True,
                        ai_suggested=True,
                        created_at=datetime.now(UTC),
                        updated_at=datetime.now(UTC)
                    )
                    session.add(brief_keyword)
                    logger.info(f"Created new brief-keyword link for: {keyword_text}")                    
            return f"Successfully generated keywords from seed: {seed_keyword_id}"
    except Exception as e:
        logger.error(f"Error generating keywords from seed: {str(e)}")
        raise

async def extract_keywords(ctx: Worker, brief_id: int) -> str:
    """Extract keywords from a brief.
    
    Args:
        ctx: ARQ worker context
        brief_id: ID of the brief
    Returns:
        str: Status message
    """
    logger.info(f"Extracting keywords for brief: {brief_id}")
    redis = ctx['redis']

    try:
        async with get_db_session() as session:
            # step 0: create primary keyword
            # get focus keyword from brief
            brief = await session.get(Brief, brief_id)
            if not brief:
                raise ValueError(f"Brief {brief_id} not found")
            if not brief.focus_keyword:
                raise ValueError(f"No focus keyword found for brief {brief_id}")
            
            stmt = select(BriefKeyword).where(
                BriefKeyword.brief_id == brief_id,
                BriefKeyword.is_primary == True
            )
            
            result = await session.execute(stmt)
            focus_keyword = result.scalar_one_or_none()
            if not focus_keyword:
                logger.info("Focus keyword not added to the keyword tables, adding")
                stmt = select(Keyword).where(
                    Keyword.keyword_text == brief.focus_keyword,
                    Keyword.language == brief.language.value.lower(),
                )
                result = await session.execute(stmt)
                db_keyword = result.scalar_one_or_none()
                if not db_keyword:
                    db_keyword = Keyword(
                        keyword_text=brief.focus_keyword,
                        language=brief.language.value.lower(),
                    )
                    session.add(db_keyword)
                    await session.commit()
                
                # check if briefkeyword exists but without primary flag:
                stmt = select(BriefKeyword).where(
                    BriefKeyword.brief_id == brief_id,
                    BriefKeyword.keyword_id == db_keyword.id,
                )
                result = await session.execute(stmt)
                focus_keyword = result.scalar_one_or_none()
                if focus_keyword:
                    focus_keyword.is_primary = True
                    session.add(focus_keyword)
                    await session.commit()
                else:
                    focus_keyword = BriefKeyword(
                        brief_id=brief_id,
                        keyword_id=db_keyword.id,
                        is_primary=True,
                    )
                    session.add(focus_keyword)
                    await session.commit()
            # step 1: queue jobs for extracting keywords from competitor snapshots

            stmt = (
                select(CompetitorPage)
                .join(BriefCompetitor)
                .where(BriefCompetitor.brief_id == brief_id)
            )
            result = await session.execute(stmt)
            competitors = result.scalars().all()
            logger.info(f"Found {len(competitors)} competitors to extract keywords from for brief {brief_id}")
            keyword_jobs = []
            for competitor in competitors:
                try:
                    # Get the latest snapshot for this competitor page
                    snapshot_query = (
                        select(CompetitorSnapshot)
                        .where(CompetitorSnapshot.competitor_page_id == competitor.id)
                        .order_by(CompetitorSnapshot.scraped_at.desc())
                        .limit(1)
                    )
                    snapshot_result = await session.execute(snapshot_query)
                    snapshot = snapshot_result.scalar_one_or_none()
                    
                    if not snapshot:
                        logger.warning(f"No snapshot found for competitor page {competitor.id}, skipping keyword extraction")
                        continue
                        
                    logger.info(f"Found snapshot {snapshot.id} for competitor page {competitor.id} for keyword extraction")
                    
                    # Safely enqueue keyword extraction job with retry logic
                    max_retries = 3
                    retry_count = 0
                    job = None
                    job_already_queued = False  # Flag to track if job is already in queue
                    
                    while retry_count < max_retries and job is None and not job_already_queued:
                        try:
                            # Generate a deterministic job ID
                            keyword_job_id = get_deterministic_job_id("extract_keywords", snapshot.id, f"brief_{brief_id}")
                            
                            job = await redis.enqueue_job(
                                'extract_keywords_from_snapshot',
                                snapshot.id,  # Use the actual snapshot ID, not competitor.id
                                brief_id,
                                'competitor',
                                _queue_name=queue_name,  # Use consistent queue name
                                _job_id=keyword_job_id
                            )
                            
                            if job is None:
                                # This is not an error - it means the job is already in the queue
                                logger.info(f"Keyword extraction job for snapshot {snapshot.id} already in queue or running")
                                # We still need to track this job for completion
                                keyword_jobs.append(True)  # Just add a placeholder to indicate we're tracking this
                                job_already_queued = True  # Set flag to indicate job is already queued
                                break  # No need to retry
                            else:
                                logger.info(f"Successfully enqueued keyword extraction job for snapshot {snapshot.id} (competitor {competitor.id})")
                                keyword_jobs.append(job)
                        except Exception as enqueue_error:
                            retry_count += 1
                            logger.error(f"Error enqueueing keyword extraction job (attempt {retry_count}/{max_retries}): {str(enqueue_error)}")
                            await asyncio.sleep(1)  # Short delay before retry
                    
                    if job is None and not job_already_queued:
                        error_msg = f"Failed to enqueue keyword extraction for snapshot {snapshot.id} (competitor {competitor.id}) after {max_retries} attempts"
                        logger.error(error_msg)
                except Exception as e:
                    error_msg = f"Failed to queue keyword extraction for competitor {competitor.id}: {str(e)}"
                    logger.error(error_msg)
            # step 2: queue job for getting related keywords from semrush
            job = await redis.enqueue_job(
                "get_related_keywords_semrush",
                brief_id,
                _queue_name=queue_name,
                _job_id=f"related_keywords_semrush_{brief_id}"
            )
            if job:
                keyword_jobs.append(job)
                logger.info(f"Queued job for getting related keywords from semrush: {brief_id}")
            else:
                logger.error(f"Failed to queue job for getting related keywords")
            # step 3: queue job for getting google autocomplete suggestions and wait for it to finish
            job = await redis.enqueue_job(
                "get_google_autocomplete_suggestions",
                brief_id,
                _queue_name=queue_name,
                _job_id=f"google_autocomplete_suggestions_{brief_id}"
            )
            if job:
                logger.info(f"Queued job for getting google autocomplete suggestions: {job}")
                autocomplete_keyword_ids = await job.result(timeout=180)
            else:
                logger.error(f"Failed to queue job for getting google autocomplete suggestions")
            # step 4: queue job for generating keywords from seed (input from step 3)
            for keyword_id in autocomplete_keyword_ids:
                job = await redis.enqueue_job(
                    "generate_keywords_from_seed",
                    brief_id,
                    keyword_id,
                    _queue_name=queue_name,
                    _job_id=f"generate_keywords_{brief_id}_{keyword_id}"
                )
                if job:
                    keyword_jobs.append(job)
                    logger.info(f"Queued job for generating keyword: {keyword_id}")
                else:
                    logger.error(f"Failed to queue job for generating keyword: {keyword_id}")
            # step 5: wait for all jobs to finish
            for job in keyword_jobs:
                if not isinstance(job, bool):
                    await job.result(timeout=180)
            # step 6: queue job for getting keyword data from semrush
            kw_query = (
                select(Keyword.id)
                .join(BriefKeyword, Keyword.id == BriefKeyword.keyword_id)
                .where(
                    BriefKeyword.brief_id == brief_id,
                    or_(
                        BriefKeyword.volume==None,
                        BriefKeyword.kd==None,
                        BriefKeyword.score==None
                    )
                ).distinct()
            )
            kw_results = await session.execute(kw_query)
            keyword_ids = [row[0] for row in kw_results.all()]

            keyword_data_jobs = []
            job = await redis.enqueue_job(
                "get_keyword_data_from_semrush",
                brief_id,
                keyword_ids,
                _queue_name=queue_name,
                _job_id=f"get_keyword_data_from_semrush_{brief_id}"
            )
            if job:
                keyword_data_jobs.append(job)
                logger.info(f"Queued job for getting keyword data: {job}")
            else:
                logger.error(f"Failed to queue job for getting keyword data")
            # step 7: queue job for getting keyword embeddings from openai
            kw_query = (
                select(Keyword.id)
                .join(BriefKeyword, Keyword.id == BriefKeyword.keyword_id)
                .where(
                    BriefKeyword.brief_id == brief_id,
                    BriefKeyword.cosine_similarity==None
                ).distinct()
            )
            kw_results = await session.execute(kw_query)
            keyword_ids = [row[0] for row in kw_results.all()]
            brief = await session.get(Brief, brief_id)
            focus_keyword = brief.focus_keyword
            job = await redis.enqueue_job(
                "get_keyword_embeddings",
                brief_id,
                keyword_ids,
                _queue_name=queue_name,
                _job_id=f"get_keyword_data_{brief_id}"
            )
            if job:
                keyword_data_jobs.append(job)
                logger.info(f"Queued job for getting keyword embeddings: {job}")
            else:
                logger.error(f"Failed to queue job for getting keyword embeddings")            
            # step 8: get missing keyword intent
            kw_query = (
                select(Keyword.id)
                .join(BriefKeyword, Keyword.id == BriefKeyword.keyword_id)
                .where(
                    BriefKeyword.brief_id == brief_id,
                    BriefKeyword.intent==None,
                ).distinct()
            )
            kw_results = await session.execute(kw_query)
            keyword_ids = [row[0] for row in kw_results.all()]
            job = await redis.enqueue_job(
                "get_keyword_intents",
                brief_id,
                keyword_ids,
                _queue_name=queue_name,
                _job_id=f"get_keyword_intents_{brief_id}"
            )
            if job:
                keyword_data_jobs.append(job)
                logger.info(f"Queued job for getting keyword intents: {job}")
            else:
                logger.error(f"Failed to queue job for getting keyword intents")  
            # step 9: calculate keyword usage and gap
            job = await redis.enqueue_job(
                "calculate_competitor_usage_and_gap",
                brief_id,
                _queue_name=queue_name,
                _job_id=f"calculate_competitor_usage_and_gap_{brief_id}"
            )
            if job:
                keyword_data_jobs.append(job)
                logger.info(f"Queued job for calculating competitor usage and gap: {job}")
            else:
                logger.error(f"Failed to queue job for calculating competitor usage and gap")
            # step 10: wait for steps 6-9 to finish
            for job in keyword_data_jobs:
                await job.result(timeout=180)
            # step 11: score keywords
            kw_query = (
                select(Keyword.id)
                .join(BriefKeyword, Keyword.id == BriefKeyword.keyword_id)
                .where(
                    BriefKeyword.brief_id == brief_id,
                    BriefKeyword.score==None
                ).distinct()
            )
            kw_results = await session.execute(kw_query)
            keyword_ids = [row[0] for row in kw_results.all()]
            job = await redis.enqueue_job(
                "score_keywords",
                brief_id,
                _queue_name=queue_name,
                _job_id=f"score_keywords_{brief_id}"
            )
            if job:
                logger.info(f"Queued job for scoring keywords: {job}")
                await job.result(timeout=180)
            else:
                logger.error(f"Failed to queue job for scoring keywords")
            return "✅ Successfully extracted keywords"
    except Exception as e:
        logger.error(f"Error in keyword extraction for brief {brief_id}: {str(e)}")
        if isinstance(e, Retry):
            raise


async def get_related_keywords_semrush(ctx: Worker, brief_id: int) -> str:
    """Get related keywords from Semrush
    Args:
        ctx: ARQ worker context
        brief_id: ID of the associated brief
    Returns:
        str: Status message
    """

    logger.info(f"Getting semrush related keywords for brief {brief_id}")
    async with async_session() as session:
        try:
            # Get brief
            brief = await session.get(Brief, brief_id)
            if not brief:
                raise ValueError(f"Brief {brief_id} not found")
        
            # Get semrush service
            semrush_service = ctx.get('semrush_service')
            if not semrush_service:
                semrush_service= SemrushService(worker_ctx=ctx)
                logger.info("Semrush service not configured")
        
            # Get related keywords
            logger.info(f"Getting semrush related keywords for brief {brief_id} and keyword {brief.focus_keyword}")
            request = SemrushKeywordRequest(
                keyword=brief.focus_keyword,
                database=brief.country.value.lower()
            )
            related_keywords = await semrush_service.get_related_keywords(request)
            if related_keywords.error:
                logger.error(f"Error getting semrush related keywords for brief {brief_id}: {related_keywords.error}")
                raise Exception(f"Semrush API error: {related_keywords.error}")
            # Store related keywords in database
            for keyword in related_keywords.data:
                keyword_text = keyword["keyword"]
                stmt = select(Keyword).where(
                    Keyword.keyword_text == keyword_text,
                    Keyword.is_deleted == False,
                    Keyword.language == brief.language.value.lower()
                )
                result = await session.execute(stmt)
                db_keyword = result.scalar_one_or_none()
                if not db_keyword:
                    try:
                        db_keyword = Keyword(
                            keyword_text=keyword_text,
                            language=brief.language.value.lower(),
                            volume=keyword["volume"],
                            kd=keyword["kd"],
                            created_at=datetime.now(UTC),
                            updated_at=datetime.now(UTC)
                        )
                        session.add(db_keyword)
                        await session.flush()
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
                else:
                    db_keyword.volume = keyword["volume"]
                    db_keyword.kd = keyword["kd"]
                    db_keyword.updated_at = datetime.now(UTC)
                    logger.info(f"Updated keyword: {keyword_text}")
                
                # Create or update BriefKeyword for tracked page
                stmt = select(BriefKeyword).where(
                    BriefKeyword.brief_id == brief_id,
                    BriefKeyword.keyword_id == db_keyword.id,
                )
                result = await session.execute(stmt)
                brief_keyword = result.scalar_one_or_none()
                
                if not brief_keyword:
                    brief_keyword = BriefKeyword(
                        brief_id=brief_id,
                        keyword_id=db_keyword.id,
                        volume=keyword["volume"],
                        kd=keyword["kd"],
                        intent=keyword["intents"],
                        created_at=datetime.now(UTC),
                        updated_at=datetime.now(UTC)
                    )
                    session.add(brief_keyword)
                    logger.info(f"Created new brief-keyword link for: {keyword_text}")
                else:
                    brief_keyword.volume = keyword["volume"]
                    brief_keyword.kd = keyword["kd"]
                    brief_keyword.intent = keyword["intents"]
                    logger.info(f"Updated brief-keyword link for: {keyword_text}")
                    
                # Commit changes
            await session.commit()
            logger.info(f"Stored semrush related keywords for brief {brief_id}")
            return f"Stored semrush related keywords for brief {brief_id}"
        except SQLAlchemyError as e:
            logger.error(f"Error storing semrush related keywords for brief {brief_id}: {str(e)}")
            raise
        except Exception as e:
            logger.error(f"Error getting semrush related keywords for brief {brief_id}: {str(e)}")
            raise
    
async def get_keyword_data_from_semrush(ctx: Worker, brief_id: int, keyword_ids: list[Any]) -> str:
    """get keyword data from semrush
    Args:
        ctx: ARQ worker context
        brief_id: ID of the associated brief
        keyword_ids: IDs of the keywords to get data for
    Returns:
        str: Status message
    """

    logger.info(f"Getting keyword data for brief {brief_id} and keywords {keyword_ids}")
    try:
        async with async_session() as session:
            brief = await session.get(Brief, brief_id)
            if not brief:
                logger.info(f"No brief found for ID {brief_id}")
                raise ValueError(f"No brief found for ID {brief_id}")
            
            # get keywords from db
            stmt = select(Keyword).filter(Keyword.id.in_(keyword_ids))
            result = await session.execute(stmt)
            keywords = result.scalars().all()
            if not keywords:
                logger.info(f"No keywords found for brief {brief_id} and keywords {keyword_ids}")
                raise ValueError(f"No keywords found for brief {brief_id} and keywords {keyword_ids}")
            request = SemrushKeywordDataRequest(
                keywords=[keyword.keyword_text for keyword in keywords],
                database=brief.country.value.lower()
            )
            semrush_service = ctx.get('semrush_service')
            if not semrush_service:
                raise ValueError("Semrush service not configured")
            response = await semrush_service.get_keyword_data(request)
            if not response:
                logger.info(f"No keyword data found for brief {brief_id} and keywords {keyword_ids}")
                raise ValueError(f"No keyword data found for brief {brief_id} and keywords {keyword_ids}")
            if response.error:
                logger.error(f"Error getting keyword data for brief {brief_id}: {response.error}")
                raise Exception(f"Semrush API error: {response.error}")
            # store keyword data in db
            for keyword in response.data:
                keyword_text = keyword["keyword"]
                stmt = (
                    select(Keyword)
                    .join(BriefKeyword, Keyword.id == BriefKeyword.keyword_id)
                    .where(
                        BriefKeyword.brief_id == brief_id,
                        Keyword.keyword_text == keyword_text,
                    )
                )
                result = await session.execute(stmt)
                db_keyword = result.scalar_one_or_none()
                if not db_keyword:
                    raise ValueError(f"Keyword {keyword_text} not found")
                db_keyword.volume = keyword["volume"]
                db_keyword.kd = keyword["kd"]

                stmt = (
                    select(BriefKeyword)
                    .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                    .where(
                        BriefKeyword.brief_id == brief_id,
                        Keyword.keyword_text == keyword_text,
                    )
                )
                result = await session.execute(stmt)
                db_brief_keyword = result.scalar_one_or_none()
                if not db_brief_keyword:
                    raise ValueError(f"Keyword {keyword_text} not found")
                db_brief_keyword.volume = keyword["volume"]
                db_brief_keyword.kd = keyword["kd"]
                db_brief_keyword.intent = keyword["intents"]
            await session.commit()
            logger.info(f"Stored keyword data for brief {brief_id}")
            return f"Stored keyword data for brief {brief_id}"
    except SQLAlchemyError as e:
        logger.error(f"Error getting keyword data for brief {brief_id}: {str(e)}")
        raise
    except Exception as e:
        logger.error(f"Error getting keyword data for brief {brief_id}: {str(e)}")
        raise
    return "ok"

async def get_keyword_embeddings(ctx: Worker, brief_id: int, keyword_ids: list[Any]) -> str:
    """get keyword embeddings from openai
    Args:
        ctx: ARQ worker context
        brief_id: ID of the associated brief
        keyword_ids: IDs of the keywords to get embeddings for
    Returns:
        str: Status message
    """

    logger.info(f"Getting keyword embeddings for brief {brief_id} and keywords {keyword_ids}")
    try:
        async with async_session() as session:
            # get brief
            stmt = select(Brief).where(Brief.id == brief_id)
            result = await session.execute(stmt)
            brief = result.scalar_one_or_none()
            if not brief:
                raise ValueError(f"Brief {brief_id} not found")
            focus_keyword = brief.focus_keyword
            # get keywords from db
            stmt = select(Keyword).filter(Keyword.id.in_(keyword_ids))
            result = await session.execute(stmt)
            keywords = result.scalars().all()
            if not keywords:
                logger.info(f"No keywords found for brief {brief_id} and keywords {keyword_ids}")
                raise ValueError(f"No keywords found for brief {brief_id} and keywords {keyword_ids}")
            
            request = KeywordEmbeddingRequest(
                keywords=[keyword.keyword_text for keyword in keywords],
                focus_keyword=focus_keyword
            )
            ai_service = ctx.get('ai_service')
            if not ai_service:
                raise ValueError("AI service not configured")
            response = await ai_service.get_keyword_embeddings(request)
            if not response:
                logger.info(f"No keyword data found for brief {brief_id} and keywords {keyword_ids}")
                raise ValueError(f"No keyword data found for brief {brief_id} and keywords {keyword_ids}")
            if response.error:
                logger.error(f"Error getting keyword data for brief {brief_id}: {response.error}")
                raise Exception(f"AI API error: {response.error}")
            # store keyword data in db
            for keyword_id, similarity_score in zip(keyword_ids, response.similarity_scores):
                stmt = (
                    select(BriefKeyword)
                    .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                    .where(
                        BriefKeyword.brief_id == brief_id,
                        Keyword.id == keyword_id,
                    )
                )
                result = await session.execute(stmt)
                db_keyword = result.scalar_one_or_none()
                if not db_keyword:
                    raise ValueError(f"Keyword {keyword_id} not found")
                db_keyword.cosine_similarity = similarity_score
            await session.commit()
            logger.info(f"Stored keyword data for brief {brief_id}")
            return f"Stored keyword data for brief {brief_id}"
    except SQLAlchemyError as e:
        logger.error(f"Error getting keyword data for brief {brief_id}: {str(e)}")
        raise
    except Exception as e:
        logger.error(f"Error getting keyword data for brief {brief_id}: {str(e)}")
        raise

async def get_keyword_intents(ctx: Worker, brief_id: int, keyword_ids: list[Any]) -> str:
    """get keyword intents from openai
    Args:
        ctx: ARQ worker context
        brief_id: ID of the associated brief
        keyword_ids: IDs of the keywords to get intents for
    Returns:
        str: Status message
    """

    logger.info(f"Getting keyword embeddings for brief {brief_id} and keywords {keyword_ids}")
    try:
        async with async_session() as session:
            # get brief
            stmt = select(Brief).where(Brief.id == brief_id)
            result = await session.execute(stmt)
            brief = result.scalar_one_or_none()
            if not brief:
                raise ValueError(f"Brief {brief_id} not found")
            language = brief.language.value
            # get keywords from db
            stmt = select(Keyword).filter(Keyword.id.in_(keyword_ids))
            result = await session.execute(stmt)
            keywords = result.scalars().all()
            if not keywords:
                logger.info(f"No keywords found for brief {brief_id} and keywords {keyword_ids}")
                raise ValueError(f"No keywords found for brief {brief_id} and keywords {keyword_ids}")
            
            request = KeywordIntentRequest(
                keywords=[keyword.keyword_text for keyword in keywords],
                language=language
            )
            ai_service = ctx.get('ai_service')
            if not ai_service:
                raise ValueError("AI service not configured")
            response = await ai_service.get_keyword_intents(request)
            if not response:
                logger.info(f"No keyword intent found for brief {brief_id} and keywords {keyword_ids}")
                raise ValueError(f"No keyword intent found for brief {brief_id} and keywords {keyword_ids}")
            if response.error:
                logger.error(f"Error getting keyword intent for brief {brief_id}: {response.error}")
                raise Exception(f"AI API error: {response.error}")
            # store keyword data in db
            for keyword_id, intents in zip(keyword_ids, response.intents):
                stmt = (
                    select(BriefKeyword)
                    .where(
                        BriefKeyword.brief_id == brief_id,
                        BriefKeyword.keyword_id == keyword_id,
                    )
                )
                result = await session.execute(stmt)
                db_keyword = result.scalar_one_or_none()
                if not db_keyword:
                    raise ValueError(f"Keyword {keyword_id} not found")
                db_keyword.intent = intents
            await session.commit()
            logger.info(f"Stored keyword intents for brief {brief_id}")
            return f"Stored keyword intents for brief {brief_id}"
    except SQLAlchemyError as e:
        logger.error(f"Error getting keyword intents for brief {brief_id}: {str(e)}")
        raise
    except Exception as e:
        logger.error(f"Error getting keyword intents for brief {brief_id}: {str(e)}")
        raise

async def tracked_page_scrape(ctx: Worker, tracked_page_id: int) -> str:
    """Scrape and analyze a tracked page."""
    logger.info(f"Starting tracked page scrape [tracked_page_id={tracked_page_id}]")
    
    async with get_db_session() as session:
        try:
            # Get tracked page
            tracked_page = await session.get(TrackedPage, tracked_page_id)
            if not tracked_page:
                raise ValueError(f"Tracked page {tracked_page_id} not found")
            
            # Initialize scraping service
            scraping_service = FirecrawlService()
            
            now = datetime.now(UTC)
            
            # Scrape the page
            try:
                response = await scraping_service.scrape_url(tracked_page.main_url)
                if not response.get('success'):
                    raise Exception(response.get('error', 'Unknown scraping error'))
                
                data = response.get('data', {})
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
                title=data.get('metadata', {}).get('title', tracked_page.title or ""),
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
            queue_name = 'arq:queue'  # Use consistent queue name
            
            # Queue heading extraction task
            heading_job_id = get_deterministic_job_id("extract_headings", snapshot.id)
            heading_job = await redis.enqueue_job(
                'extract_headings_from_snapshot',
                snapshot.id,
                _queue_name=queue_name,
                _job_id=heading_job_id
            )
            if heading_job:
                logger.info(f"Queued heading extraction for snapshot {snapshot.id}")
            else:
                logger.info(f"Heading extraction already queued for snapshot {snapshot.id}")
            
            # Queue content analysis task
            analysis_job_id = get_deterministic_job_id("analyze_snapshot", snapshot.id)
            analysis_job = await redis.enqueue_job(
                'analyze_page_snapshot',
                snapshot.id,
                _queue_name=queue_name,
                _job_id=analysis_job_id
            )
            if analysis_job:
                logger.info(f"Queued content analysis for snapshot {snapshot.id}")
            else:
                logger.info(f"Content analysis already queued for snapshot {snapshot.id}")
            
            # Get brief ID for keyword extraction
            brief = await tracked_page.awaitable_attrs.brief
            if brief:
                # Queue keyword extraction with source=tracked_page
                keyword_job_id = get_deterministic_job_id("extract_keywords", snapshot.id, f"brief_{brief.id}")
                keyword_job = await redis.enqueue_job(
                    'extract_keywords_from_snapshot',
                    snapshot.id,
                    brief.id,
                    source='tracked_page',
                    _queue_name=queue_name,
                    _job_id=keyword_job_id
                )
                if keyword_job:
                    logger.info(f"Queued keyword extraction for snapshot {snapshot.id}")
                else:
                    logger.info(f"Keyword extraction already queued for snapshot {snapshot.id}")
            
            await session.commit()
            return f"Successfully created and queued analysis for snapshot {snapshot.id}"
            
        except Exception as e:
            logger.error(f"Error in tracked_page_scrape: {str(e)}")
            await session.rollback()
            raise

async def analyze_page_snapshot(ctx: Worker, snapshot_id: int) -> str:
    """Analyze a page snapshot's content."""
    logger.info(f"Starting content analysis [snapshot_id={snapshot_id}]")
    
    async with get_db_session() as session:
        try:
            # Get snapshot
            snapshot = await session.get(PageSnapshot, snapshot_id)
            if not snapshot:
                raise ValueError(f"Snapshot {snapshot_id} not found")
            
            now = datetime.now(UTC)
            
            try:
                # Create analyzer instance
                analyzer = ContentAnalyzer(snapshot.raw_html, snapshot.url)
                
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
                    'analyzed_at': now.isoformat(),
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
                
                snapshot.analyzed_at = now
                snapshot.status = "analyzed"
                
                await session.commit()
                logger.info(f"Successfully analyzed snapshot {snapshot_id}")
                
                # Log some key metrics
                logger.info(f"Content Analysis Summary for {snapshot.url}:")
                logger.info(f"- Word Count: {word_count}")
                logger.info(f"- Images: {visual_elements['images']['count']} ({visual_elements['images']['with_alt']} with alt text)")
                logger.info(f"- Links: {visual_elements['links']['internal_count']} internal, {visual_elements['links']['external_count']} external")
                logger.info(f"- FAQs: {faq_analysis['count']}")
                logger.info(f"- CTAs: {len(cta_positions)}")
                logger.info(f"- Schema.org types: {', '.join(structured_data['schemas_found'])}")
                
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

async def score_keywords(ctx: Worker, brief_id: int) -> str:
    """Score keywords
    Args:
        ctx: ARQ worker context
        brief_id: ID of the brief
    Returns:
        str: Status message
    """

    logger.info(f"Scoring keywords for brief {brief_id}")
    try:
        async with async_session() as session:
            # get brief
            stmt = select(Brief).where(Brief.id == brief_id)
            result = await session.execute(stmt)
            brief = result.scalar_one_or_none()
            if not brief:
                raise ValueError(f"Brief {brief_id} not found")
            stmt = select(BriefKeyword).where(BriefKeyword.brief_id == brief_id, BriefKeyword.is_primary == True)
            result = await session.execute(stmt)
            primary_keyword = result.scalar_one_or_none()
            if not primary_keyword:
                raise ValueError(f"No primary keyword found for brief {brief_id}")
                primary_intent = None
            else:
                primary_intent = primary_keyword.intent

            # get keywords
            stmt = select(BriefKeyword).where(BriefKeyword.brief_id == brief_id)
            result = await session.execute(stmt)
            keywords = result.scalars().all()
            if not keywords:
                logger.info(f"No keywords found for brief {brief_id}")
                raise ValueError(f"No keywords found for brief {brief_id}")
            for keyword in keywords:
                if primary_intent and keyword.intent:
                    intent_score = any(intent in keyword.intent for intent in primary_intent)
                else:
                    intent_score = 0
                volume_score = keyword.volume if keyword.volume else 0
                volume_score = np.log(volume_score + 1)/6
                cosine_similarity_score = max(keyword.cosine_similarity - 0.4, 0)/0.6
                gap = any(keyword.competitor_usage["competitor_usage"]) and keyword.competitor_usage["domestic_usage"]==0
                score = np.dot([intent_score, volume_score, cosine_similarity_score, gap], settings.KEYWORD_SCORING_WEIGHTS)
                keyword.score = score
            await session.commit()
            logger.info(f"Scored keywords for brief {brief_id}")
            return f"Scored keywords for brief {brief_id}"
    except SQLAlchemyError as e:
        logger.error(f"Error scoring keywords for brief {brief_id}: {str(e)}")
        raise
    except Exception as e:
        logger.error(f"Error scoring keywords for brief {brief_id}: {str(e)}")
        raise

async def calculate_competitor_usage_and_gap(ctx: Worker, brief_id: int) -> str:
    """Calculate competitor usage and gap for all keywords
    Args:
        ctx: ARQ worker context
        brief_id: ID of the associated brief
    Returns:
        str: Status message
    """
    logger.info(f"Calculating competitor usage and gap for brief {brief_id}")
    try:
        async with get_db_session() as session:
            # get keywords
            stmt = (
                select(BriefKeyword, Keyword.keyword_text)
                .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                .where(BriefKeyword.brief_id == brief_id, BriefKeyword.competitor_usage.is_(None))
            )
            result = await session.execute(stmt)
            keywords = result.all()
            if not keywords:
                logger.info(f"No keywords found for brief {brief_id}")
                raise ValueError(f"No keywords found for brief {brief_id}")
            # get competitor ids 
            stmt = (
                select(CompetitorPage.id)
                .join(BriefCompetitor)
                .where(BriefCompetitor.brief_id == brief_id)
            )
            result = await session.execute(stmt)
            competitor_ids = result.scalars().all()
            # get competitor snapshots
            stmt = (
                select(CompetitorSnapshot)
                .where(CompetitorSnapshot.competitor_page_id.in_(competitor_ids))
                .distinct(CompetitorSnapshot.competitor_page_id)
                .order_by(CompetitorSnapshot.competitor_page_id, CompetitorSnapshot.scraped_at.desc())
                )
            result = await session.execute(stmt)
            competitors = result.scalars().all()
            if not competitors:
                logger.info(f"No competitors found for brief {brief_id}")
                raise ValueError(f"No competitors found for brief {brief_id}")
            
            #get tracked page snapshot
            stmt = (
                select(PageSnapshot)
                .join(
                    TrackedPage,
                    PageSnapshot.tracked_page_id == TrackedPage.id
                    )
                .where(TrackedPage.brief_id == brief_id)
            )
            result = await session.execute(stmt)
            tracked_snapshot = result.scalar_one_or_none()
            if not tracked_snapshot:
                logger.info(f"No tracked page snapshot found for brief {brief_id}")
                raise ValueError(f"No tracked page snapshot found for brief {brief_id}")
            for brief_keyword, keyword_text in keywords:
                pattern = re.compile(f"\b{keyword_text}\b", re.IGNORECASE)
                values = [len(re.findall(pattern, competitor.markdown_content)) for competitor in competitors]
                brief_keyword.competitor_usage = {"competitor_usage": values, "domestic_usage": len(re.findall(pattern, tracked_snapshot.markdown_content))}
            await session.commit()
            return "✅ Successfully calculated competitor usage and gap"
    except Exception as e:
        logger.exception(f"Error calculating competitor usage and gap for brief {brief_id}: {e}")
        raise