"""
Module: tracked_page_tasks.py
Contains functions:
  - tracked_page_scrape
  - generate_tracked_page_ai_insights
  - process_tracked_page_insights
moved from functions.py and relevant older tasks modules.
"""

from datetime import datetime, UTC
from typing import Dict, Any, Optional
import json
from arq import Worker
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from loguru import logger
from sqlalchemy.orm import selectinload
from src.app.core.worker.db import get_db_session
from src.app.models.tracked_page import TrackedPage
from src.app.models.seo import PageSnapshot
from src.app.core.config import settings
from src.app.services.ai_service import AIService, TrackedPageInsightRequest, AIInsightResponse
from typing import Optional, List, Dict, Any
import asyncio
from src.app.core.worker.task_chain import BriefTaskChain
from src.app.core.worker.utils import get_deterministic_job_id, get_tracked_pages
from src.app.models.seo import PerformanceMetrics
from src.app.models.serp import BriefCompetitor
from urllib.parse import urlparse
from datetime import datetime, UTC, timedelta
from typing import Optional, Dict, Any, List
import httpx
from bs4 import BeautifulSoup
import re
from src.app.models.enums import LanguageEnum
import uvloop
from arq.worker import Worker, Retry
from arq.connections import RedisSettings, create_pool
from serpapi import GoogleSearch
from sqlalchemy import select, insert, case, and_, or_
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.dialects.postgresql import insert as pg_insert
import numpy as np
from src.app.core.db.database import async_session
from src.app.models.seo import Brief, BriefSection, Keyword, TrackedPage, PageSnapshot, SnapshotHeading, BriefKeyword, SectionTemplate, Placement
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
from src.app.core.worker.progress import JobProgress
from src.app.core.worker.utils import get_deterministic_job_id, get_job_timeouts, get_tracked_pages
from src.app.core.worker.constants import queue_name, WAIT_TIMEOUT

async def tracked_page_scrape(ctx: Worker, tracked_page_id: int) -> str:
    """
    Scrape a tracked page and create a snapshot.
    
    Args:
        ctx: ARQ worker context
        tracked_page_id: The ID of the tracked page to scrape
    """
    logger.info(f"Starting tracked page scrape [tracked_page_id={tracked_page_id}]")
    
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

async def process_tracked_page_insights(ctx: Worker, brief_id: int, redis, task_chain: BriefTaskChain, queue_name: str, wait_timeout: int) -> str:
    """
    Process AI insights for tracked pages.
    
    Args:
        ctx: ARQ worker context
        brief_id: The ID of the brief to process
        redis: Redis connection
        task_chain: BriefTaskChain instance
        queue_name: Queue name to use for jobs
        wait_timeout: Timeout for waiting on job results
    """
    await task_chain.set_current_task(redis, 'tracked_page_ai_insights')
    try:
        # Get tracked pages for the brief
        tracked_pages = await get_tracked_pages(brief_id)
        
        if tracked_pages:
            # Process each tracked page
            for tracked_page in tracked_pages:
                try:
                    # Generate a deterministic job ID
                    tracked_page_job_id = get_deterministic_job_id("tracked_page_insights", tracked_page.id)
                    
                    # Enqueue job for tracked page insights
                    tracked_page_job = await redis.enqueue_job(
                        'generate_tracked_page_ai_insights',
                        tracked_page.id,
                        _queue_name=queue_name,
                        _job_id=tracked_page_job_id
                    )
                    
                    if tracked_page_job is not None:
                        try:
                            # Wait for the job to complete
                            tracked_page_result = await tracked_page_job.result(timeout=wait_timeout)
                            logger.info(f"Tracked page AI insights completed: {tracked_page_result}")
                        except asyncio.TimeoutError:
                            logger.warning(f"Timeout waiting for tracked page insights for page {tracked_page.id}")
                        except Exception as result_error:
                            logger.error(f"Error getting result for tracked page insights job: {str(result_error)}")
                except Exception as e:
                    error_msg = f"Tracked page AI insights failed for page {tracked_page.id}: {str(e)}"
                    logger.error(error_msg)
                    await task_chain.add_error(redis, 'tracked_page_ai_insights', error_msg)
            
            await task_chain.mark_task_complete(redis, 'tracked_page_ai_insights')
        else:
            logger.info(f"No tracked pages found for brief {brief_id}")
            await task_chain.mark_task_complete(redis, 'tracked_page_ai_insights')
    except Exception as e:
        error_msg = f"Tracked page AI insights failed: {str(e)}"
        logger.error(error_msg)
        await task_chain.add_error(redis, 'tracked_page_ai_insights', error_msg)
        # Continue with other tasks
        await task_chain.mark_task_complete(redis, 'tracked_page_ai_insights')

