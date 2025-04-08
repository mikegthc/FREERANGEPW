"""
Module: tracked_page_tasks.py
Contains functions:
  - tracked_page_scrape
  - generate_tracked_page_ai_insights
  - process_tracked_page_insights
moved from functions.py and relevant older tasks modules.
"""

import asyncio
import json
import re
from datetime import datetime, UTC, timedelta
from typing import Dict, Any, List, Optional
from urllib.parse import urlparse

import httpx
import uvloop
from arq import Worker
from arq.worker import Worker, Retry
from arq.connections import RedisSettings, create_pool
from bs4 import BeautifulSoup
from firecrawl import FirecrawlApp
from loguru import logger
from pydantic import BaseModel, Field, field_validator
from redis.asyncio import Redis
from serpapi import GoogleSearch
from sqlalchemy import select, insert, case, and_, or_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.app.core.config import settings
from src.app.core.worker.tasks.unified_page_analysis import ContentAnalyzer
from src.app.core.db.database import async_session
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.worker.constants import queue_name, WAIT_TIMEOUT
from src.app.core.worker.db import get_db_session
from src.app.core.worker.progress import JobProgress
from src.app.core.worker.utils import (
    get_deterministic_job_id,
    get_tracked_pages,
    get_job_timeouts,
    wait_for_job_with_timeout
)
from src.app.models.enums import LanguageEnum
from src.app.models.seo import (
    Brief,
    BriefKeyword,
    BriefSection,
    Keyword,
    PageSnapshot,
    Placement,
    SectionTemplate,
    SnapshotHeading,
    TrackedPage
)
from src.app.models.serp import (
    BriefCompetitor,
    CompetitorHeading,
    CompetitorPage,
    CompetitorSnapshot,
    CompetitorSnapshotKeyword,
    SerpEntry,
    SerpQuery
)
from src.app.services.ai_service import (
    AIService,
    AIInsightResponse,
    ContentAnalysisRequest,
    KeywordEmbeddingRequest,
    KeywordExtractionRequest,
    KeywordGenerationRequest,
    KeywordIntentRequest,
    TrackedPageInsightRequest
)
from src.app.services.firecrawl import FirecrawlService
from src.app.services.semrush_service import (
    SemrushService,
    SemrushKeywordDataRequest,
    SemrushKeywordRequest,
    SemrushKeywordResponse
)
from src.app.services.serp_service import (
    SerpService,
    SerpApiKeywordRequest,
    SerpApiKeywordResponse,
    SerpApiRequest
)

async def tracked_page_scrape(ctx: Worker, tracked_page_id: int, force: bool = False) -> str:
    """
    Scrape a tracked page and store the results.
    
    Args:
        ctx: ARQ worker context
        tracked_page_id: ID of the tracked page to scrape
        force: If True, force reprocessing even if already done
        
    Returns:
        str: Result message
    """
    logger.info(f"Scraping tracked page {tracked_page_id} with force={force}")
    
    try:
        async with get_db_session() as session:
            try:
                # Get tracked page
                tracked_page = await session.get(TrackedPage, tracked_page_id)
                if not tracked_page:
                    logger.error(f"Tracked page {tracked_page_id} not found")
                    return f"Error: Tracked page {tracked_page_id} not found"
                
                # Initialize scraping service
                scraping_service = FirecrawlService()
                
                now = datetime.now(UTC)
                
                # Get brief country and language if available
                country = None
                language = None
                if tracked_page.brief_id:
                    # Get the associated brief to access country and language
                    brief_result = await session.execute(
                        select(Brief).where(Brief.id == tracked_page.brief_id)
                    )
                    brief = brief_result.scalar_one_or_none()
                    if brief:
                        # Use country and language objects directly
                        country = brief.country
                        language = brief.language
                        logger.info(f"Using brief country: {country.name if hasattr(country, 'name') else country} and language: {language.name if hasattr(language, 'name') else language} for page scraping")
                
                # Scrape the page
                try:
                    response = await scraping_service.scrape_url(
                        tracked_page.main_url,
                        origin_country=country,
                        language=language
                    )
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
                        page_metadata={},  # Ensure page_metadata is never null for failed snapshots
                        content_analysis={  # Ensure content_analysis is never null
                            "version": "1.0",
                            "analyzed_at": None,
                            "structured_data": {
                                "schemas_found": [],
                                "by_type": {},
                                "counts": {
                                    "json_ld": 0,
                                    "microdata": 0,
                                    "rdfa": 0
                                },
                                "summary": ""
                            },
                            "content_elements": {
                                "faqs": {
                                    "count": 0,
                                    "items": [],
                                    "has_schema_markup": False
                                },
                                "images": {
                                    "count": 0,
                                    "with_alt": 0,
                                    "details": []
                                },
                                "tables": {
                                    "count": 0,
                                    "with_headers": 0,
                                    "details": []
                                },
                                "links": {
                                    "internal_count": 0,
                                    "external_count": 0,
                                    "internal_links": [],
                                    "external_links": []
                                },
                                "ctas": {
                                    "count": 0,
                                    "items": [],
                                    "by_section": {}
                                }
                            },
                            "seo_metrics": {
                                "text_html_ratio": None,
                                "word_count": 0,
                                "heading_structure": {
                                    "h1_count": 0,
                                    "h2_count": 0,
                                    "h3_count": 0,
                                    "h4_count": 0,
                                    "h5_count": 0,
                                    "h6_count": 0
                                },
                                "keyword_density": {},
                                "meta_tags": {
                                    "title": None,
                                    "description": None,
                                    "robots": None,
                                    "canonical": None
                                }
                            },
                            "performance_metrics": {
                                "load_time": None,
                                "page_size": None,
                                "resource_counts": {
                                    "scripts": 0,
                                    "stylesheets": 0,
                                    "images": 0,
                                    "fonts": 0
                                }
                            }
                        },
                        scraped_at=now,
                        created_at=now,
                        updated_at=now
                    )
                    try:
                        session.add(snapshot)
                        await session.commit()
                        logger.info(f"Created failed snapshot for {tracked_page.main_url}")
                    except Exception as db_error:
                        logger.error(f"Failed to save failed snapshot: {str(db_error)}")
                        await session.rollback()
                    return f"Failed to scrape page: {str(e)}"
                
                # Create successful snapshot
                try:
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
                        } if data else {},  # Ensure page_metadata is never null
                        scraped_at=now,
                        created_at=now,
                        updated_at=now
                    )
                    session.add(snapshot)
                    await session.flush()  # Get the snapshot ID
                    logger.info(f"Created successful snapshot for {tracked_page.main_url}")
                except Exception as snapshot_error:
                    logger.error(f"Failed to create snapshot: {str(snapshot_error)}")
                    return f"Failed to create snapshot: {str(snapshot_error)}"
                
                # Queue analysis tasks in parallel
                try:
                    redis = ctx['redis']
                    
                    # Queue unified analysis task - handles both content analysis and heading extraction
                    analysis_job_id = get_deterministic_job_id("analyze_snapshot", snapshot.id)
                    analysis_job = await redis.enqueue_job(
                        'analyze_snapshot',
                        snapshot.id,
                        _queue_name=queue_name,
                        _job_id=analysis_job_id
                    )
                    if analysis_job:
                        logger.info(f"Queued unified snapshot analysis for snapshot {snapshot.id}")
                    else:
                        logger.info(f"Unified snapshot analysis already queued for snapshot {snapshot.id}")
                    
                except Exception as queue_error:
                    logger.error(f"Failed to queue analysis tasks: {str(queue_error)}")
                    # Continue processing even if queueing fails
                
                try:
                    await session.commit()
                    return f"Successfully created and queued analysis for snapshot {snapshot.id}"
                except Exception as commit_error:
                    logger.error(f"Failed to commit changes: {str(commit_error)}")
                    await session.rollback()
                    return f"Failed to commit changes: {str(commit_error)}"
                    
            except Exception as session_error:
                logger.error(f"Error in tracked_page_scrape session: {str(session_error)}")
                await session.rollback()
                return f"Error in tracked page scrape: {str(session_error)}"
                
    except Exception as outer_error:
        logger.error(f"Critical error in tracked_page_scrape: {str(outer_error)}")
        return f"Critical error in tracked page scrape: {str(outer_error)}"

async def generate_tracked_page_ai_insights(ctx: Worker, tracked_page_id: int) -> str:
    """
    Generate AI insights for a tracked page.
    
    Args:
        ctx: ARQ worker context
        tracked_page_id: The ID of the tracked page to generate insights for
    """
    logger.info(f"Starting AI insights generation for tracked page [tracked_page_id={tracked_page_id}]")
    
    try:
        async with get_db_session() as db:
            # Wrap the entire database operation in a transaction
            async with db.begin():
                # Get tracked page
                tracked_page = await db.get(TrackedPage, tracked_page_id)
                if not tracked_page:
                    logger.error(f"Tracked page {tracked_page_id} not found")
                    return f"Error: Tracked page {tracked_page_id} not found"
                
                # Get the latest snapshot
                stmt = select(PageSnapshot).where(
                    PageSnapshot.tracked_page_id == tracked_page_id
                ).order_by(PageSnapshot.scraped_at.desc()).options(selectinload(PageSnapshot.headings)).limit(1)
                result = await db.execute(stmt)
                latest_snapshot = result.scalar_one_or_none()
                
                if not latest_snapshot:
                    logger.error(f"No snapshot found for tracked page {tracked_page_id}")
                    return f"Error: No snapshot found for tracked page {tracked_page_id}"
                
                # Debug logging
                logger.debug(f"Snapshot found: id={latest_snapshot.id}, has_markdown_content={hasattr(latest_snapshot, 'markdown_content')}")
                
                # Safely get markdown content length
                markdown_content = getattr(latest_snapshot, 'markdown_content', None)
                content_length = len(markdown_content) if markdown_content else 0
                logger.debug(f"Markdown content length: {content_length} chars")
                
                # Collect technical SEO data
                tech_data = {}
                content_analysis = latest_snapshot.content_analysis
                # Include page meta data - safely handle None values
                title = tracked_page.title or latest_snapshot.title or ""
                description = tracked_page.description or content_analysis.get('seo_metrics', {}).get('meta_tags', {}).get('description', "")
                canonical_url = content_analysis.get('seo_metrics', {}).get('meta_tags', {}).get('canonical', None)
                
                tech_data["meta"] = {
                    "title_length": len(title),
                    "description_length": len(description),
                    "has_canonical": canonical_url is not None,
                    "canonical_url": canonical_url,
                }
                
                # Include structured data if available - safely handle potential None values
                structured_data = content_analysis.get('structured_data', {})
                if structured_data:
                    if isinstance(structured_data, str):
                        try:
                            structured_data = json.loads(structured_data)
                            tech_data["structured_data_types"] = list(structured_data.keys()) if isinstance(structured_data, dict) else []
                        except json.JSONDecodeError:
                            tech_data["structured_data_types"] = []
                    else:
                        tech_data["structured_data_types"] = list(structured_data.get('by_type', {}).keys()) if isinstance(structured_data, dict) else []
                else:
                    tech_data["structured_data_types"] = []
                
                headings = content_analysis.get('seo_metrics', {}).get('heading_structure', {})

                if any(headings.values()):
                    tech_data["headings"] = headings
                else:                
                    stmt = select(SnapshotHeading).where(
                        SnapshotHeading.snapshot_id == latest_snapshot.id
                    ).order_by(SnapshotHeading.position)
                    result = await db.execute(stmt)
                    headings = result.scalars().all()
                    if headings:
                        heading_counts = {
                            "h1": 0, "h2": 0, "h3": 0, "h4": 0, "h5": 0, "h6": 0
                        }
                        
                        for heading in headings:
                            if heading and heading.level in heading_counts:
                                heading_counts[heading.level] += 1
                        
                        tech_data["headings"] = heading_counts
                    else:
                        tech_data["headings"] = {
                            "h1": 0, "h2": 0, "h3": 0, "h4": 0, "h5": 0, "h6": 0
                        }
                
                # Include image data - safely handle None values
                images = content_analysis.get("content_elements", {}).get("images", {})
                if images:
                    tech_data["images"] = {
                        "total_images": images.get("count", 0),
                        "missing_alt": images.get("count", 0) - images.get("with_alt", 0)
                    }
                else:
                    tech_data["images"] = {
                        "total_images": 0,
                        "missing_alt": 0
                    }
                
                # Include link data - safely handle None values
                links = content_analysis.get("content_elements", {}).get("links", {})
                if links:
                    tech_data["links"] = {
                        "total_links": links.get("internal_count", 0) + links.get("external_count", 0),
                        "internal_links": links.get("internal_count", 0),
                        "external_links": links.get("external_count", 0)
                    }
                else:
                    tech_data["links"] = {
                        "total_links": 0,
                        "internal_links": 0,
                        "external_links": 0
                    }
                
                # Also include basic page type and status for compatibility with test script
                page_type = getattr(tracked_page, 'page_type', None)
                status = getattr(tracked_page, 'status', None)
                
                if page_type:
                    tech_data["page_type"] = str(page_type.value)
                if status:
                    tech_data["status"] = str(status.value)
                
                logger.debug(f"Tech data: {tech_data}")
                
                # Generate AI insights
                ai_service = AIService(mock=settings.MOCK_API)
                
                # Prepare request parameters - safely handle None values
                content = markdown_content or ""
                language = str(tracked_page.language.value) if getattr(tracked_page, 'language', None) else "en"
                
                logger.debug(f"Creating request with: url={tracked_page.main_url}, title_length={len(title)}, content_length={len(content)}, language={language}")
                
                # Make sure content is never empty to satisfy validation requirements
                if not content.strip():
                    content = "[No content available]"
                    logger.warning(f"No content available for tracked page {tracked_page_id}, using placeholder text")
                
                # Create request
                request = TrackedPageInsightRequest(
                    url=tracked_page.main_url or "",
                    title=title,
                    description=description,
                    content=content,
                    tech_data=tech_data,
                    language=language
                )
                
                try:
                    # Call AI service
                    response = await ai_service.generate_tracked_page_insights(request)
                    
                    if not response:
                        logger.error("AI service returned None response")
                        return "Error: AI service returned None response"
                    
                    if getattr(response, 'error', None):
                        logger.error(f"AI service error: {response.error}")
                        return f"Error: AI service failed: {response.error}"
                    
                    # Update tracked page with AI insights
                    tracked_page.ai_insights = getattr(response, 'insights', None)
                    # No need for explicit commit here as it will be done by the transaction context manager
                    
                    logger.info(f"Successfully generated AI insights for tracked page {tracked_page_id}")
                    return f"Successfully generated AI insights for tracked page {tracked_page_id}"
                    
                except Exception as ai_error:
                    logger.error(f"Error generating AI insights: {str(ai_error)}")
                    return f"Error generating AI insights: {str(ai_error)}"
                
    except Exception as e:
        logger.error(f"Error in generate_tracked_page_ai_insights: {str(e)}")
        return f"Error in generate_tracked_page_ai_insights: {str(e)}"

async def process_tracked_pages_for_graph(redis: Redis, brief_id: int, force: bool = False) -> Dict[str, Any]:
    """
    Process tracked pages for a brief using graph-based approach.
    
    Args:
        redis: Redis client
        brief_id: ID of the brief
        force: If True, will force reprocessing even if already done
        
    Returns:
        Dict[str, Any]: Results for each tracked page
    """
    logger.info(f"Processing tracked pages for brief {brief_id} with force={force}")
    
    # Get tracked pages using optimized DB access
    tracked_pages = []
    async with optimized_transaction_pattern() as session:
        # Query with short transaction
        async with session.begin():
            stmt = (
                select(TrackedPage)
                .where(TrackedPage.brief_id == brief_id)
            )
            result = await session.execute(stmt)
            tracked_pages = result.scalars().all()
    
    if not tracked_pages:
        logger.warning(f"No tracked pages found for brief {brief_id}")
        return {"status": "no_tracked_pages", "brief_id": brief_id}
    
    # Process each tracked page
    results = {}
    for tracked_page in tracked_pages:
        # Generate a deterministic job ID
        job_id = get_deterministic_job_id("tracked_page", tracked_page.id, f"brief_{brief_id}")
        
        # If force is true, check and delete existing job first
        if force:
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
        
        # Enqueue job with proper error handling
        try:
            job = await redis.enqueue_job(
                "tracked_page_scrape",
                tracked_page.id,
                force=force,  # Pass force parameter to the job
                _queue_name=queue_name,
                _job_id=job_id
            )
            
            if job is None:
                logger.info(f"Tracked page job for page {tracked_page.id} already in queue or running")
                results[f"tracked_page_{tracked_page.id}"] = {"status": "job_already_in_queue", "tracked_page_id": tracked_page.id}
            else:
                logger.info(f"Queued tracked page job for page {tracked_page.id}")
                
                # Wait for job with timeout
                try:
                    result = await wait_for_job_with_timeout(job, WAIT_TIMEOUT)
                    results[f"tracked_page_{tracked_page.id}"] = result if result else {"status": "completed", "tracked_page_id": tracked_page.id}
                except asyncio.TimeoutError:
                    logger.warning(f"Timeout waiting for tracked page job {job_id}")
                    results[f"tracked_page_{tracked_page.id}"] = {"status": "timeout", "tracked_page_id": tracked_page.id}
                except Exception as e:
                    logger.error(f"Error waiting for tracked page job {job_id}: {str(e)}")
                    results[f"tracked_page_{tracked_page.id}"] = {"status": "error", "message": str(e), "tracked_page_id": tracked_page.id}
        except Exception as e:
            logger.error(f"Failed to queue tracked page {tracked_page.id}: {str(e)}")
            results[f"tracked_page_{tracked_page.id}"] = {"status": "error", "message": str(e), "tracked_page_id": tracked_page.id}
    
    # Update brief metadata with tracked page processing status
    try:
        async with optimized_transaction_pattern() as session:
            # Step 1: Query with short transaction
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if not brief:
                    logger.error(f"Brief {brief_id} not found when updating tracked page status")
            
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
                    "tracked_page_processing_completed_at": datetime.now(UTC).isoformat(),
                    "tracked_page_processing_count": len(tracked_pages),
                    "tracked_page_processing_results": {
                        page_id: status.get("status", "unknown") if isinstance(status, dict) else "unknown"
                        for page_id, status in results.items()
                    }
                }
                
                # Step 3: Update with new transaction
                async with session.begin():
                    # Refresh the brief
                    brief = await session.get(Brief, brief_id)
                    if brief:
                        brief.brief_metadata = metadata
    except Exception as e:
        logger.error(f"Error updating brief metadata for tracked page processing: {str(e)}")
    
    return results

