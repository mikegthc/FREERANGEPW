"""
Module: competitor_tasks.py
Contains functions:
  - competitor_page_scrape
  - analyze_competitor_content
  - generate_competitor_insights
  - process_competitor_insights
moved from functions.py and older competitor tasks files.
"""

from typing import Optional, List, Dict, Any
import asyncio
from loguru import logger
from sqlalchemy import select
from arq import Worker, Retry
from src.app.core.worker.db import get_db_session
from src.app.core.worker.utils import get_deterministic_job_id, get_tracked_pages, check_snapshot_age, wait_for_job_with_timeout
from src.app.models.seo import PerformanceMetrics
from src.app.models.serp import BriefCompetitor
from src.app.models.tracked_page import TrackedPage
import json
from datetime import datetime, timedelta, UTC
from typing import Dict, List, Optional, Any
from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert as pg_insert
from arq.worker import Worker, Retry
from src.app.core.worker.utils import get_deterministic_job_id
from src.app.models.seo import Brief
from src.app.services.google_service import GoogleService
from src.app.utils import get_secret, extract_domain
from src.app.core.config import settings
from sqlalchemy.dialects.postgresql import insert as pg_insert
from typing import Dict, Any, Optional
from src.app.services.ai_service import AIService, CompetitorInsightRequest
from src.app.services.firecrawl import FirecrawlService
from src.app.core.content_analyzer import ContentAnalyzer
from src.app.models.serp import (
    CompetitorPage,
    CompetitorSnapshot,
    BriefCompetitor
)
from src.app.core.worker.constants import RETRY_DELAY, queue_name, WAIT_TIMEOUT
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from redis.asyncio import Redis
from src.app.core.utils.redis_helpers import update_task_status, safe_hmset, safe_hgetall

async def competitor_page_scrape(ctx: Worker, competitor_page_id: int):
    """
    Scrape a competitor page and create a snapshot.
    
    Args:
        ctx: ARQ worker context
        competitor_page_id: The ID of the competitor page to scrape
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
                            _queue_name=queue_name,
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


async def analyze_competitor_content(ctx: Worker, snapshot_id: int):
    """
    Analyze the content of a competitor snapshot.
    
    Args:
        ctx: ARQ worker context
        snapshot_id: The ID of the competitor snapshot to analyze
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
                    
                    # Safely get values from structured_data
                    def safe_get(obj, key, default=None):
                        if isinstance(obj, dict):
                            return obj.get(key, default)
                        return default
                    
                    # Store all analysis data in the new structured format
                    snapshot.content_analysis = {
                        'version': '1.0',
                        'analyzed_at': datetime.now(UTC).isoformat(),
                        'structured_data': {
                            'schemas_found': safe_get(structured_data, 'schemas_found', []),
                            'by_type': safe_get(structured_data, 'by_type', {}),
                            'counts': safe_get(structured_data, 'counts', {
                                'json_ld': 0,
                                'microdata': 0,
                                'rdfa': 0,
                                'opengraph': 0
                            }),
                            'summary': safe_get(structured_data, 'summary', {
                                'total_schemas': 0,
                                'schema_types': [],
                                'implementation_counts': {}
                            })
                        },
                        'content_elements': {
                            'faqs': {
                                'count': safe_get(faq_analysis, 'count', 0),
                                'items': safe_get(faq_analysis, 'faqs', []),
                                'has_schema_markup': safe_get(faq_analysis, 'has_schema_markup', False)
                            },
                            'images': {
                                'count': safe_get(visual_elements, 'images', {}).get('count', 0),
                                'with_alt': safe_get(visual_elements, 'images', {}).get('with_alt', 0),
                                'details': safe_get(visual_elements, 'images', {}).get('details', [])
                            },
                            'tables': {
                                'count': safe_get(visual_elements, 'tables', {}).get('count', 0),
                                'with_headers': len([t for t in safe_get(visual_elements, 'tables', {}).get('details', []) if t.get('has_header', False)]),
                                'details': safe_get(visual_elements, 'tables', {}).get('details', [])
                            },
                            'links': {
                                'internal_count': safe_get(visual_elements, 'links', {}).get('internal_count', 0),
                                'external_count': safe_get(visual_elements, 'links', {}).get('external_count', 0),
                                'internal_links': safe_get(visual_elements, 'links', {}).get('internal_links', []),
                                'external_links': safe_get(visual_elements, 'links', {}).get('external_links', [])
                            },
                            'ctas': {
                                'count': len(cta_positions) if isinstance(cta_positions, list) else 0,
                                'items': cta_positions if isinstance(cta_positions, list) else [],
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
                            'page_size': len(snapshot.raw_html) if snapshot.raw_html else 0,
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
                            'version': '1.0',
                            'analyzed_at': datetime.now(UTC).isoformat(),
                            'error': str(e),
                            'structured_data': {
                                'schemas_found': [],
                                'by_type': {},
                                'counts': {
                                    'json_ld': 0,
                                    'microdata': 0,
                                    'rdfa': 0,
                                    'opengraph': 0
                                },
                                'summary': {
                                    'total_schemas': 0,
                                    'schema_types': [],
                                    'implementation_counts': {}
                                }
                            },
                            'content_elements': {
                                'faqs': {'count': 0, 'items': [], 'has_schema_markup': False},
                                'images': {'count': 0, 'with_alt': 0, 'details': []},
                                'tables': {'count': 0, 'with_headers': 0, 'details': []},
                                'links': {
                                    'internal_count': 0,
                                    'external_count': 0,
                                    'internal_links': [],
                                    'external_links': []
                                },
                                'ctas': {'count': 0, 'items': [], 'by_section': {}}
                            },
                            'seo_metrics': {
                                'text_html_ratio': None,
                                'word_count': None,
                                'heading_structure': {
                                    'h1_count': 0, 'h2_count': 0, 'h3_count': 0,
                                    'h4_count': 0, 'h5_count': 0, 'h6_count': 0
                                },
                                'keyword_density': {},
                                'meta_tags': {'title': None, 'description': None, 'robots': None, 'canonical': None}
                            },
                            'performance_metrics': {
                                'load_time': None,
                                'page_size': len(snapshot.raw_html) if snapshot.raw_html else 0,
                                'resource_counts': {'scripts': 0, 'stylesheets': 0, 'images': 0, 'fonts': 0}
                            }
                        }
                    except Exception as inner_e:
                        logger.error(f"Error creating fallback content analysis: {str(inner_e)}")
                    
                    raise Exception(f"Error in analyze_competitor_content for snapshot {snapshot_id}: {str(e)}")
                
    except Exception as e:
        logger.error(f"Error in analyze_competitor_content for snapshot {snapshot_id}: {str(e)}")
        raise Retry(defer=RETRY_DELAY)


async def generate_competitor_ai_insights(ctx: Worker, brief_competitor_id: int):
    """
    Generate AI insights for a competitor.
    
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
                query = select(CompetitorSnapshot).where(
                    CompetitorSnapshot.competitor_page_id == competitor_page.id
                ).order_by(CompetitorSnapshot.created_at.desc()).limit(1)
                
                result = await db.execute(query)
                snapshot = result.scalar_one_or_none()
                
                if not snapshot:
                    logger.error(f"No snapshot found for competitor page {competitor_page.id}")
                    return f"Error: No snapshot found for competitor page {competitor_page.id}"
                
                # Debug logging
                logger.debug(f"Snapshot found: id={snapshot.id}, has_markdown_content={hasattr(snapshot, 'markdown_content')}")
                if hasattr(snapshot, 'markdown_content'):
                    content_length = len(snapshot.markdown_content) if snapshot.markdown_content else 0
                    logger.debug(f"Markdown content length: {content_length} chars")
                
                # Check if content is empty
                content = snapshot.markdown_content if hasattr(snapshot, 'markdown_content') and snapshot.markdown_content else None
                if not content or len(content.strip()) == 0:
                    error_msg = f"Empty content for competitor page {competitor_page.id}, unable to generate insights"
                    logger.warning(error_msg)
                    
                    # Update brief competitor with error status
                    brief_competitor.ai_insights = {
                        "error": error_msg,
                        "status": "failed",
                        "timestamp": str(datetime.now(UTC).timestamp())
                    }
                    
                    return f"Warning: {error_msg}"
                
                # Generate AI insights
                from src.app.core.config import settings
                ai_service = AIService(mock=settings.MOCK_API)
                
                # Get the brief to use its language
                brief = await db.get(Brief, brief_competitor.brief_id)
                if not brief:
                    logger.error(f"Brief {brief_competitor.brief_id} not found")
                    return f"Error: Brief {brief_competitor.brief_id} not found"
                
                # Use the brief's language instead of the competitor's language
                language = str(brief.language.value) if hasattr(brief, 'language') and brief.language else "en"
                
                # Add detailed logging about the language
                if hasattr(brief, 'language') and brief.language:
                    logger.info(f"Using language '{language}' from brief (language code: {brief.language.name})")
                else:
                    logger.warning(f"Brief has no language set, defaulting to 'en'")
                
                logger.debug(f"Creating request with: url={competitor_page.url}, domain={competitor_page.domain}, content_length={len(content)}, language={language}")
                
                request = CompetitorInsightRequest(
                    url=competitor_page.url,
                    domain=competitor_page.domain,
                    content=content,
                    language=language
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

async def process_competitors_for_graph(redis: Redis, brief_id: int) -> Dict[str, Any]:
    """
    Process competitors for a brief using graph-based approach.
    
    Args:
        redis: Redis client
        brief_id: ID of the brief
        
    Returns:
        Dict[str, Any]: Results for each competitor
    """
    logger.info(f"Processing competitors for brief {brief_id}")
    
    # Initialize task key for tracking progress
    task_key = f"task:brief_{brief_id}:competitor_processing"
    try:
        # Check if key exists before deleting to avoid creating a "none" type key
        exists = await redis.exists(task_key)
        if exists:
            logger.info(f"Deleting existing task key: {task_key}")
            await redis.delete(task_key)
            # Small delay to ensure deletion propagates in Redis
            await asyncio.sleep(0.1)
            
        # Initialize task status
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=0,
            task_name="competitor_scraping"
        )
        await redis.expire(task_key, 86400)  # 24 hours TTL
    except Exception as e:
        logger.error(f"Error initializing Redis task key: {str(e)}")
    
    # Get competitors using optimized DB pattern
    competitors = []
    
    try:
        async with optimized_transaction_pattern() as session:
            # Step 1: Query data with a short transaction
            async with session.begin():
                stmt = (
                    select(CompetitorPage)
                    .join(BriefCompetitor)
                    .where(BriefCompetitor.brief_id == brief_id)
                )
                result = await session.execute(stmt)
                competitors = result.scalars().all()
                
                # Update progress to 10%
                try:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="running",
                        progress=10,
                        task_name="competitor_scraping"
                    )
                except Exception as redis_error:
                    logger.error(f"Redis error updating progress: {str(redis_error)}")
    except Exception as e:
        logger.error(f"Error querying competitors for brief {brief_id}: {str(e)}")
        try:
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="error",
                progress=0,
                task_name="competitor_scraping",
                metadata={
                    "error": f"Database error: {str(e)}",
                    "end_time": str(datetime.now(UTC).timestamp())
                }
            )
        except Exception:
            pass
        return {"status": "error", "message": f"Database error: {str(e)}"}
    
    if not competitors:
        logger.warning(f"No competitors found for brief {brief_id}")
        try:
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="completed",
                progress=100,
                task_name="competitor_scraping",
                metadata={
                    "message": "No competitors found",
                    "end_time": str(datetime.now(UTC).timestamp())
                }
            )
        except Exception:
            pass
        return {"status": "no_competitors", "brief_id": brief_id}
    
    # Update progress - found competitors
    try:
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=20,
            task_name="competitor_scraping",
            metadata={"total_competitors": str(len(competitors))}
        )
    except Exception as redis_error:
        logger.error(f"Redis error updating progress: {str(redis_error)}")
    
    # Process each competitor
    results = {}
    completed = 0
    failed = 0
    skipped = 0
    
    # Process competitors with a concurrency limit
    max_concurrent = min(5, len(competitors))  # Maximum 5 concurrent scrapes
    semaphore = asyncio.Semaphore(max_concurrent)
    
    async def process_competitor(competitor):
        nonlocal completed, failed, skipped
        
        # Use semaphore to limit concurrency
        async with semaphore:
            # Generate a deterministic job ID
            job_id = get_deterministic_job_id("competitor_scrape", competitor.id, f"brief_{brief_id}")
            
            # Enqueue job with circuit breaker pattern
            try:
                job = await redis.enqueue_job(
                    "competitor_page_scrape",
                    competitor.id,
                    _queue_name=queue_name,
                    _job_id=job_id
                )
                
                if job is None:
                    logger.info(f"Competitor job for competitor {competitor.id} already in queue or running")
                    job_key = f"arq:job:{job_id}"
                    job_exists = await redis.exists(job_key)
                    
                    if job_exists:
                        # Check job status
                        job_info = await redis.hgetall(job_key)
                        status = job_info.get(b'status', b'').decode('utf-8') if job_info else 'unknown'
                        
                        if status == 'complete':
                            completed += 1
                            results[f"competitor_{competitor.id}"] = {"status": "completed", "competitor_id": competitor.id}
                        elif status == 'failed':
                            failed += 1
                            results[f"competitor_{competitor.id}"] = {"status": "failed", "competitor_id": competitor.id}
                        else:
                            skipped += 1
                            results[f"competitor_{competitor.id}"] = {"status": "job_already_in_queue", "competitor_id": competitor.id}
                    else:
                        skipped += 1
                        results[f"competitor_{competitor.id}"] = {"status": "job_already_in_queue", "competitor_id": competitor.id}
                else:
                    # Wait for job with timeout and proper error handling
                    try:
                        result = await wait_for_job_with_timeout(job, WAIT_TIMEOUT)
                        
                        # Check if result contains error indicators
                        if isinstance(result, str) and "error" in result.lower():
                            logger.warning(f"Job completed with error for competitor {competitor.id}: {result}")
                            failed += 1
                            results[f"competitor_{competitor.id}"] = {"status": "error", "message": result, "competitor_id": competitor.id}
                        elif isinstance(result, str) and "failed to scrape" in result.lower():
                            logger.warning(f"Scraping failed for competitor {competitor.id}: {result}")
                            failed += 1
                            results[f"competitor_{competitor.id}"] = {"status": "scrape_failed", "message": result, "competitor_id": competitor.id}
                        else:
                            logger.info(f"Successfully processed competitor {competitor.id}")
                            completed += 1
                            # Extract snapshot_id if available in the result
                            snapshot_id = None
                            if isinstance(result, str) and "|" in result:
                                result_parts = result.split("|")
                                if len(result_parts) > 1:
                                    try:
                                        snapshot_id = int(result_parts[1])
                                    except ValueError:
                                        pass
                            
                            results[f"competitor_{competitor.id}"] = {
                                "status": "completed", 
                                "competitor_id": competitor.id,
                                "snapshot_id": snapshot_id,
                                "message": result
                            }
                            
                            # If we got a snapshot ID, queue insights generation
                            if snapshot_id:
                                # Find the brief_competitor_id
                                try:
                                    async with get_db_session() as insight_session:
                                        stmt = select(BriefCompetitor.id).where(
                                            BriefCompetitor.brief_id == brief_id,
                                            BriefCompetitor.competitor_page_id == competitor.id
                                        )
                                        result = await insight_session.execute(stmt)
                                        brief_competitor_id = result.scalar_one_or_none()
                                        
                                        if brief_competitor_id:
                                            # Queue insights generation
                                            insight_job_id = get_deterministic_job_id("competitor_insights", brief_competitor_id)
                                            insight_job = await redis.enqueue_job(
                                                "generate_competitor_ai_insights",
                                                brief_competitor_id,
                                                _queue_name=queue_name,
                                                _job_id=insight_job_id
                                            )
                                            logger.info(f"Queued insights generation for competitor {competitor.id} (brief_competitor_id={brief_competitor_id})")
                                        else:
                                            logger.warning(f"Could not find brief_competitor_id for brief {brief_id} and competitor {competitor.id}")
                                except Exception as insight_error:
                                    logger.error(f"Error queueing insights generation: {str(insight_error)}")
                    except asyncio.TimeoutError:
                        logger.warning(f"Timeout waiting for competitor job {job_id}")
                        failed += 1
                        results[f"competitor_{competitor.id}"] = {"status": "timeout", "competitor_id": competitor.id}
                    except Exception as e:
                        logger.error(f"Error waiting for competitor job {job_id}: {str(e)}")
                        failed += 1
                        results[f"competitor_{competitor.id}"] = {"status": "error", "message": str(e), "competitor_id": competitor.id}
            except Exception as e:
                logger.error(f"Failed to queue competitor {competitor.id}: {str(e)}")
                failed += 1
                results[f"competitor_{competitor.id}"] = {"status": "error", "message": str(e), "competitor_id": competitor.id}
            
            # Update progress after each competitor
            try:
                progress = int(20 + (completed + failed + skipped) * 70 / len(competitors))
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=min(progress, 90),
                    task_name="competitor_scraping",
                    metadata={
                        "completed": str(completed),
                        "failed": str(failed),
                        "skipped": str(skipped)
                    }
                )
            except Exception as redis_error:
                logger.error(f"Redis error updating progress: {str(redis_error)}")
    
    # Process all competitors concurrently with controlled concurrency
    tasks = [process_competitor(competitor) for competitor in competitors]
    await asyncio.gather(*tasks)
    
    # Update progress to 100%
    try:
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="completed",
            progress=100,
            task_name="competitor_scraping",
            metadata={
                "end_time": str(datetime.now(UTC).timestamp()),
                "completed": str(completed),
                "failed": str(failed),
                "skipped": str(skipped),
                "total": str(len(competitors))
            }
        )
    except Exception as redis_error:
        logger.error(f"Redis error updating final status: {str(redis_error)}")
    
    # Update brief metadata with competitor processing status
    try:
        async with optimized_transaction_pattern() as session:
            # Step 1: Query with short transaction
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if not brief:
                    logger.error(f"Brief {brief_id} not found when updating competitor status")
            
            if brief:
                # Step 2: Prepare data - Handle case where brief_metadata might be a string
                existing_metadata = {}
                if brief.brief_metadata:
                    if isinstance(brief.brief_metadata, dict):
                        existing_metadata = brief.brief_metadata
                    elif isinstance(brief.brief_metadata, str):
                        # Try to parse it as JSON if it's a string
                        try:
                            existing_metadata = json.loads(brief.brief_metadata)
                        except json.JSONDecodeError:
                            logger.error(f"Failed to parse brief_metadata as JSON: {brief.brief_metadata}")
                    else:
                        logger.error(f"Unexpected brief_metadata type: {type(brief.brief_metadata)}")
                
                metadata = {
                    **existing_metadata,
                    "competitor_processing_completed_at": datetime.now(UTC).isoformat(),
                    "competitor_processing_stats": {
                        "total": len(competitors),
                        "completed": completed,
                        "failed": failed,
                        "skipped": skipped
                    },
                    "competitor_processing_results": {
                        competitor_id: results[competitor_id]["status"] if isinstance(results[competitor_id], dict) else "unknown"
                        for competitor_id in results
                    }
                }
                
                # Step 3: Update with new transaction
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if brief:
                        brief.brief_metadata = metadata
    except Exception as e:
        logger.error(f"Error updating brief metadata for competitor processing: {str(e)}")
    
    return {
        "status": "completed",
        "stats": {
            "total": len(competitors),
            "completed": completed,
            "failed": failed,
            "skipped": skipped
        },
        "results": results
    }

