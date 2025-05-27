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
from src.app.utils import extract_domain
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
from src.app.core.worker.tasks.unified_page_analysis import ContentAnalyzer
from src.app.core.worker.db import get_db_session
from src.app.core.worker.progress import JobProgress
from src.app.core.worker.utils import get_deterministic_job_id, get_job_timeouts, get_tracked_pages, wait_for_job_with_timeout
from src.app.core.worker.exceptions import NetworkError, DatabaseError, ValidationError
from src.app.core.worker.constants import RETRY_DELAY, queue_name, WAIT_TIMEOUT
from redis.asyncio import Redis
from src.app.core.utils.db_optimization import optimized_transaction_pattern

async def serp_api_search(ctx, brief_id, force: bool = False):
    """
    Search for SERP results for a brief.
    
    Args:
        ctx: ARQ worker context
        brief_id: ID of the brief to search for
        force: If True, force reprocessing even if already done
        
    Returns:
        str: Result message
    """
    logger.info(f"Searching SERP API for brief {brief_id} with force={force}")
    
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
                    google_domain=SerpApiRequest.get_google_domain(brief.country.value)
                )

                # Temporarily override the num_results to a higher value to find the tracked page
                # We'll still only process the top 5 as competitors
                serp_request_dict = serp_request.to_params()
                serp_request_dict["num"] = 50  # Increase to 50 to have a better chance of finding the tracked page

                # Get the tracked page URL if available
                tracked_page_query = select(TrackedPage).where(
                    TrackedPage.brief_id == brief_id,
                    TrackedPage.is_deleted == False
                ).limit(1)
                tracked_page_result = await session.execute(tracked_page_query)
                tracked_page = tracked_page_result.scalar_one_or_none()
                tracked_page_url = tracked_page.main_url if tracked_page else None
                
                # Use SERP service for API call
                serp_service = SerpService(worker_ctx=ctx)
                try:
                    logger.info(f"Performing SERP search for brief {brief_id} with query: {brief.focus_keyword}")
                    # Pass the modified request dictionary with increased num_results
                    response = await serp_service.search(serp_request_dict)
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

                    # Find the tracked page's position in the results if available
                    tracked_page_position = None
                    if tracked_page_url:
                        for i, result in enumerate(organic_results, start=1):
                            result_url = result.get("link", "")
                            # Check if the tracked page URL is in the result URL
                            # We use 'in' instead of exact match to handle variations like www vs non-www, trailing slashes, etc.
                            if tracked_page_url in result_url or result_url in tracked_page_url:
                                tracked_page_position = i
                                logger.info(f"Found tracked page {tracked_page_url} at position {i} in SERP results")
                                break
                        
                        if tracked_page_position is None:
                            logger.info(f"Tracked page {tracked_page_url} not found in the top 50 SERP results")
                            tracked_page_position = 51
                    else:
                        logger.error(f"tracked page url not found for brief {brief_id}")
                    # Create records
                    logger.info(f"Found {len(organic_results)} organic results for brief {brief_id}")
                    
                    #process top 30 results for their snippets
                    top_organic_results = organic_results[:30]
                    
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
                    
                    #only process top 5 results as competitors
                    logger.info(f"Processing top 5 results as competitors")
                    for i, result in enumerate(top_organic_results[:5], start=1):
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
                            is_primary=(i <= min(tracked_page_position, 5)),  # Top 5 results higher than main url are primary competitors
                            source="serp"
                        )

                        # Update competitor rank
                        await brief.update_competitor_rank(competitor.id, i)
                    
                    # Create SERP entries for top organic results
                    for i, result in enumerate(top_organic_results, start=1):
                        result_url = result.get("link")
                        # Create SERP entry for historical tracking
                        serp_entry = SerpEntry(
                            serp_query_id=serp_query.id,
                            url=result_url,
                            domain=extract_domain(result_url),
                            rank=i,
                            snippet=result.get("snippet") or None,
                            title=result.get("title") or None,
                            created_at=datetime.now(UTC),
                            updated_at=datetime.now(UTC)
                        )
                        session.add(serp_entry)
                        entries_created += 1
                        logger.info(f"Created SERP entry for URL {result_url} at rank {i}")

                    # Update brief status to completed after SERP processing
                    brief.brief_metadata = {
                        **(brief.brief_metadata or {}),
                        "serp_results": entries_created,
                        "completed_at": datetime.now(UTC).isoformat(),
                        "processing_time": (datetime.now(UTC) - brief.created_at).total_seconds(),
                        "tracked_page_rank": tracked_page_position,  # Store the tracked page's position
                        "tracked_page_url": tracked_page_url,  # Store the tracked page URL for reference
                        "serp_date": datetime.now(UTC).isoformat()  # Store the date of the SERP search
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

async def process_serp_search_for_graph(redis: Redis, brief_id: int, force: bool = False) -> Dict[str, Any]:
    """
    Process SERP search for a brief using graph-based approach.
    
    Args:
        redis: Redis client
        brief_id: ID of the brief
        force: If True, will force reprocessing even if already done
        
    Returns:
        Dict[str, Any]: SERP search results
    """
    logger.info(f"Processing SERP search for brief {brief_id} with force={force}")
    
    # Generate a deterministic job ID
    job_id = get_deterministic_job_id("serp_search", brief_id)
    
    # Enqueue job with circuit breaker protection
    try:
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
        
        job = await redis.enqueue_job(
            "serp_api_search",
            brief_id,
            force=force,  # Pass force parameter to the job
            _queue_name=queue_name,
            _job_id=job_id
        )
        
        if job is None:
            logger.info(f"SERP search job for brief {brief_id} already in queue or running")
            return {"status": "job_already_in_queue", "brief_id": brief_id}
        
        # Wait for job with timeout
        result = await wait_for_job_with_timeout(job, WAIT_TIMEOUT, 
                                                {"status": "timeout", "brief_id": brief_id})
        
        # Update brief metadata with SERP search status
        try:
            async with optimized_transaction_pattern() as session:
                # Step 1: Query brief with short transaction
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if not brief:
                        logger.error(f"Brief {brief_id} not found when updating SERP status")
                        return result
                
                # Step 2: Prepare metadata (without holding locks)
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
                    "serp_search_completed_at": datetime.now(UTC).isoformat(),
                    "serp_search_results": result if isinstance(result, dict) else {"status": "error", "message": str(result)}
                }
                
                if isinstance(result, dict) and "competitor_count" in result:
                    metadata["serp_search_competitor_count"] = result["competitor_count"]
                
                # Step 3: Update with new transaction
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if brief:
                        brief.brief_metadata = metadata
        except Exception as e:
            logger.error(f"Error updating brief metadata for SERP search: {str(e)}")
        
        return result
        
    except Exception as e:
        logger.error(f"Error in SERP search for brief {brief_id}: {str(e)}")
        return {"status": "error", "message": str(e), "brief_id": brief_id}


