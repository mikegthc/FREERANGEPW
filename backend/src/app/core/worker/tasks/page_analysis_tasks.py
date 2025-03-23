"""
Module: page_analysis_tasks.py
Contains functions:
  - extract_headings_from_snapshot
  - analyze_page_snapshot
moved from functions.py and analyze_page_snapshot.py.
"""

import asyncio
from urllib.parse import urlparse
from datetime import datetime, UTC, timedelta
from typing import Optional, Dict, Any, List
import json
import httpx
from bs4 import BeautifulSoup
from loguru import logger
import re
from src.app.models.enums import LanguageEnum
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
from src.app.core.worker.tasks.content_analyzer_tasks import ContentAnalyzer
from src.app.core.worker.db import get_db_session
from src.app.core.worker.task_chain import BriefTaskChain
from src.app.core.worker.progress import JobProgress
from src.app.core.worker.utils import get_deterministic_job_id, get_job_timeouts, get_tracked_pages, wait_for_job_with_timeout
from datetime import datetime, UTC
from typing import Dict, Any, Optional
from arq import Worker
from sqlalchemy import select
from src.app.models.seo import PageSnapshot
from src.app.core.worker.utils import get_deterministic_job_id
from redis.asyncio import Redis
from src.app.core.worker.constants import queue_name, WAIT_TIMEOUT
from src.app.core.utils.db_optimization import optimized_transaction_pattern

async def extract_headings_from_snapshot(ctx: Worker, snapshot_id: int) -> str:
    # Original extract_headings_from_snapshot from functions.py (Line 577)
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


async def analyze_page_snapshot(ctx: Worker, snapshot_id: int) -> str:
    # Original analyze_page_snapshot from analyze_page_snapshot.py (Line 17)
    logger.info(f"Starting content analysis [snapshot_id={snapshot_id}]")
    
    try:
        async with get_db_session() as session:
            try:
                # Get snapshot
                snapshot = await session.get(PageSnapshot, snapshot_id)
                if not snapshot:
                    logger.error(f"Snapshot {snapshot_id} not found")
                    return f"Error: Snapshot {snapshot_id} not found"
                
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
                    
                    try:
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
                    except Exception as commit_error:
                        logger.error(f"Failed to commit analysis results: {str(commit_error)}")
                        await session.rollback()
                        return f"Failed to commit analysis results: {str(commit_error)}"
                    
                except Exception as analysis_error:
                    logger.error(f"Failed to analyze snapshot {snapshot_id}: {str(analysis_error)}")
                    try:
                        snapshot.status = "analysis_failed"
                        snapshot.error_message = f"Analysis failed: {str(analysis_error)}"
                        await session.commit()
                    except Exception as commit_error:
                        logger.error(f"Failed to update snapshot status: {str(commit_error)}")
                        await session.rollback()
                    return f"Failed to analyze snapshot: {str(analysis_error)}"
                    
            except Exception as session_error:
                logger.error(f"Error in analyze_page_snapshot session: {str(session_error)}")
                await session.rollback()
                return f"Error in analyze_page_snapshot: {str(session_error)}"
                
    except Exception as outer_error:
        logger.error(f"Critical error in analyze_page_snapshot: {str(outer_error)}")
        return f"Critical error in analyze_page_snapshot: {str(outer_error)}"

async def process_content_analysis_for_graph(redis: Redis, brief_id: int) -> Dict[str, Any]:
    """
    Process content analysis for a brief using graph-based approach.
    
    Args:
        redis: Redis client
        brief_id: ID of the brief
        
    Returns:
        Dict[str, Any]: Results of content analysis
    """
    logger.info(f"Processing content analysis for brief {brief_id}")
    
    # Get competitors with snapshots using optimized DB access
    snapshots = []
    
    try:
        async with optimized_transaction_pattern() as session:
            # Step 1: Query with short transaction
            async with session.begin():
                # Get competitor snapshots
                stmt = (
                    select(CompetitorSnapshot)
                    .join(CompetitorPage)
                    .join(BriefCompetitor)
                    .where(BriefCompetitor.brief_id == brief_id)
                    .order_by(CompetitorSnapshot.scraped_at.desc())
                )
                result = await session.execute(stmt)
                all_snapshots = result.scalars().all()
                
                # Get unique snapshots (latest for each competitor)
                unique_snapshots = {}
                for snapshot in all_snapshots:
                    if snapshot.competitor_page_id not in unique_snapshots:
                        unique_snapshots[snapshot.competitor_page_id] = snapshot
                
                snapshots = list(unique_snapshots.values())
    except Exception as e:
        logger.error(f"Error querying snapshots for brief {brief_id}: {str(e)}")
        return {"status": "error", "message": f"Database error: {str(e)}"}
    
    if not snapshots:
        logger.warning(f"No competitor snapshots found for brief {brief_id}")
        return {"status": "no_snapshots", "brief_id": brief_id}
    
    # Process each snapshot for content analysis
    results = {}
    for snapshot in snapshots:
        # Generate a deterministic job ID
        job_id = get_deterministic_job_id("analyze_content", snapshot.id)
        
        # Enqueue job with proper error handling
        try:
            job = await redis.enqueue_job(
                "analyze_competitor_content",
                snapshot.id,
                _queue_name=queue_name,
                _job_id=job_id
            )
            
            if job is None:
                logger.info(f"Content analysis job for snapshot {snapshot.id} already in queue or running")
                results[f"analyze_content_{snapshot.id}"] = {"status": "job_already_in_queue", "snapshot_id": snapshot.id}
            else:
                # Wait for job with timeout
                try:
                    result = await wait_for_job_with_timeout(job, WAIT_TIMEOUT)
                    results[f"analyze_content_{snapshot.id}"] = result if result else {"status": "completed", "snapshot_id": snapshot.id}
                except asyncio.TimeoutError:
                    logger.warning(f"Timeout waiting for content analysis job {job_id}")
                    results[f"analyze_content_{snapshot.id}"] = {"status": "timeout", "snapshot_id": snapshot.id}
                except Exception as e:
                    logger.error(f"Error waiting for content analysis job {job_id}: {str(e)}")
                    results[f"analyze_content_{snapshot.id}"] = {"status": "error", "message": str(e), "snapshot_id": snapshot.id}
        except Exception as e:
            logger.error(f"Failed to queue content analysis for snapshot {snapshot.id}: {str(e)}")
            results[f"analyze_content_{snapshot.id}"] = {"status": "error", "message": str(e), "snapshot_id": snapshot.id}
    
    # Update brief metadata with content analysis status
    try:
        async with optimized_transaction_pattern() as session:
            # Step 1: Query with short transaction
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if not brief:
                    logger.error(f"Brief {brief_id} not found when updating content analysis status")
            
            if brief:
                # Step 2: Prepare data
                metadata = {
                    **(brief.brief_metadata or {}),
                    "content_analysis_completed_at": datetime.now(UTC).isoformat(),
                    "content_analysis_count": len(snapshots),
                    "content_analysis_results": {
                        f"snapshot_{snapshot_id}": status if isinstance(status, str) else status.get("status", "unknown")
                        for snapshot_id, status in results.items()
                    }
                }
                
                # Step 3: Update with new transaction
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if brief:
                        brief.brief_metadata = metadata
    except Exception as e:
        logger.error(f"Error updating brief metadata for content analysis: {str(e)}")
    
    return results