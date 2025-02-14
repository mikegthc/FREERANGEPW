import asyncio
import logging
from urllib.parse import urlparse
from datetime import datetime, UTC, timedelta
from typing import Optional
import json

import uvloop
from arq.worker import Worker
from serpapi import GoogleSearch
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.models.seo import Brief
from src.app.models.serp import SerpQuery, SerpEntry, CompetitorPage, CompetitorSnapshot
from firecrawl import FirecrawlApp
from src.app.services.firecrawl import FirecrawlService

asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")


# -------- background tasks --------
async def sample_background_task(ctx: Worker, name: str) -> str:
    await asyncio.sleep(5)
    return f"Task {name} is complete!"


# -------- base functions --------
async def startup(ctx: Worker) -> None:
    """Initialize worker context with shared resources."""
    logging.info("Worker Started")
    # Create a shared httpx client for the worker
    from httpx import AsyncClient
    ctx['http_client'] = AsyncClient()


async def shutdown(ctx: Worker) -> None:
    """Clean up worker resources."""
    logging.info("Worker shutting down")
    if 'http_client' in ctx:
        await ctx['http_client'].aclose()
    logging.info("Worker end")


def extract_domain(url: str) -> str:
    """Simple helper to extract a domain from a URL."""
    parsed_uri = urlparse(url)
    return parsed_uri.netloc


async def serp_api_search(ctx: Worker, brief_id: int) -> str:
    """
    ARQ task to perform a SERPAPI search for a Brief.
    Uses the brief's focus_keyword with country (gl) and language (hl) to query SERPAPI.
    
    Args:
        ctx: ARQ worker context
        brief_id: ID of the Brief to process
    
    Returns:
        str: Success/error message
    """
    logger = ctx.get("logger", logging.getLogger(__name__))
    
    try:
        async with async_session() as session:
            async with session.begin():  # Use transaction context
                # Retrieve the brief using the provided brief_id
                brief = await session.get(Brief, brief_id)
                if not brief:
                    error_msg = f"Brief with id {brief_id} not found"
                    logger.error(error_msg)
                    return error_msg
                
                # Build parameters for SERPAPI call
                params = {
                    "q": brief.focus_keyword,
                    "gl": brief.country.value.upper(),
                    "hl": brief.language.value.lower(),
                    "api_key": settings.SERPAPI_KEY,
                    "engine": "google",
                    "google_domain": f"google.{brief.country.value.lower()}",
                    "num": 5
                }

                logger.info(f"About to execute SERPAPI search with params: {params}")
                search = GoogleSearch(params)
                results = search.get_dict()
                # logger.info(f"SERPAPI raw response: {results}")

                # Validate SERPAPI response
                if "error" in results:
                    error_msg = f"SERPAPI error: {results['error']}"
                    logger.error(error_msg)
                    return error_msg

                organic_results = results.get("organic_results", [])
                if not organic_results:
                    error_msg = f"No organic results found for brief {brief_id}"
                    logger.warning(error_msg)
                    return error_msg

                logger.info(f"Found {len(organic_results)} organic results for brief {brief_id}")

                # Create a new SerpQuery record
                serp_query = SerpQuery(
                    brief_id=brief_id,
                    query=brief.focus_keyword,
                    location=brief.country.value,
                    language=brief.language.value,
                    device="desktop"
                )
                session.add(serp_query)
                await session.flush()  # Get the ID without committing

                # Process organic search results
                entries_created = 0
                for i, result in enumerate(organic_results, start=1):
                    competitor_url = result.get("link")
                    if not competitor_url:
                        logger.warning(f"No URL found for result {i}, skipping...")
                        continue

                    # Look up or create CompetitorPage
                    stmt = select(CompetitorPage).where(CompetitorPage.url == competitor_url)
                    result_competitor = await session.execute(stmt)
                    competitor = result_competitor.scalar_one_or_none()
                    if not competitor:
                        competitor = CompetitorPage(
                            url=competitor_url,
                            domain=extract_domain(competitor_url),
                            is_active=True,
                            page_metadata={
                                "title": result.get("title", ""),
                                "snippet": result.get("snippet", ""),
                                "position": i
                            }
                        )
                        session.add(competitor)
                        await session.flush()  # Get the ID without committing

                    # Create a SerpEntry
                    serp_entry = SerpEntry(
                        serp_query_id=serp_query.id,
                        competitor_page_id=competitor.id,
                        rank=i,
                        url=competitor_url,
                        domain=competitor.domain,
                        snippet=result.get("snippet") or None
                    )
                    session.add(serp_entry)
                    entries_created += 1

                # Transaction will be committed here
                success_msg = f"SERP search completed for Brief ID: {brief_id}. Created {entries_created} entries."
                logger.info(success_msg)
                return success_msg

    except Exception as e:
        error_msg = f"Error in SERP search for Brief ID {brief_id}: {str(e)}"
        logger.error(error_msg)
        return error_msg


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
        )
        .order_by(CompetitorSnapshot.scraped_at.desc())
    )
    result = await session.execute(stmt)
    existing_snapshot = result.scalar_one_or_none()
    
    if existing_snapshot:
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


async def competitor_page_scrape(ctx: Worker, competitor_page_id: int) -> str:
    """
    ARQ task to scrape a competitor page using Firecrawl.
    If MOCK_API is True, generates mock content instead of calling Firecrawl.
    Only scrapes if no successful snapshot exists within last 3 months.
    """
    logger = ctx.get("logger", logging.getLogger(__name__))
    
    try:
        async with async_session() as session:
            async with session.begin():
                # Get the competitor page
                competitor_page = await session.get(CompetitorPage, competitor_page_id)
                if not competitor_page:
                    error_msg = f"CompetitorPage with id {competitor_page_id} not found"
                    logger.error(error_msg)
                    return error_msg

                # Check snapshot age
                should_skip, _ = await check_snapshot_age(competitor_page_id, session, logger)
                if should_skip:
                    return f"Skipping competitor page {competitor_page_id} - recent snapshot exists"

                # Use Firecrawl service to get content
                firecrawl = FirecrawlService()
                result = firecrawl.scrape_url(competitor_page.url)
                
                now = datetime.now(UTC)  # Get timestamp once
                
                if result:
                    logger.info(f"Successfully scraped content for {competitor_page.url}")
                    snapshot = CompetitorSnapshot(
                        competitor_page_id=competitor_page_id,
                        scraped_at=now,
                        raw_html=result.get('html', ''),
                        markdown_content=result.get('markdown', ''),
                        content_hash=str(hash(result.get('html', ''))),
                        status="completed",
                        error_message=None,
                        created_at=now,
                        updated_at=now,
                        is_deleted=False
                    )
                else:
                    error_msg = f"Failed to scrape content for {competitor_page.url}"
                    logger.error(error_msg)
                    snapshot = CompetitorSnapshot(
                        competitor_page_id=competitor_page_id,
                        scraped_at=now,
                        raw_html="",
                        markdown_content="",
                        content_hash="",
                        status="error",
                        error_message=error_msg,
                        created_at=now,
                        updated_at=now,
                        is_deleted=False
                    )
                
                session.add(snapshot)
                # Transaction will be committed here
                
                success_msg = f"Successfully processed competitor page {competitor_page_id}"
                logger.info(success_msg)
                return success_msg

    except Exception as e:
        error_msg = f"Error processing competitor page {competitor_page_id}: {str(e)}"
        logger.error(error_msg)
        return error_msg


async def process_brief(ctx: Worker, brief_id: int) -> str:
    """
    ARQ task to process a brief through the entire content analysis pipeline.
    Only scrapes competitor pages that don't have content newer than 3 months.
    """
    logger = ctx.get("logger", logging.getLogger(__name__))
    
    try:
        async with async_session() as session:
            async with session.begin():
                # Get the brief
                brief = await session.get(Brief, brief_id)
                if not brief:
                    error_msg = f"Brief with id {brief_id} not found"
                    logger.error(error_msg)
                    return error_msg

                # Step 1: SERP Analysis
                logger.info(f"Starting SERP analysis for brief {brief_id}")
                serp_result = await serp_api_search(ctx, brief_id)
                if "error" in serp_result.lower():
                    # Update brief status in a new session since we're in a transaction
                    async with async_session() as error_session:
                        async with error_session.begin():
                            brief = await error_session.get(Brief, brief_id)
                            if brief:
                                brief.status = "error"
                                brief.error_message = serp_result
                                # Add error to metadata
                                current_metadata = brief.brief_metadata if brief.brief_metadata is not None else {}
                                if isinstance(current_metadata, str):
                                    current_metadata = json.loads(current_metadata)
                                elif not isinstance(current_metadata, dict):
                                    current_metadata = {}
                                
                                current_metadata.update({
                                    "last_error": {
                                        "message": serp_result,
                                        "timestamp": datetime.now(UTC).isoformat(),
                                        "type": "serp_error"
                                    }
                                })
                                brief.brief_metadata = current_metadata
                    return serp_result

                # Step 2: Content Scraping
                # Get competitor pages from SERP results that don't have content yet
                stmt = (
                    select(SerpEntry)
                    .join(SerpQuery)
                    .where(SerpQuery.brief_id == brief_id)
                    .order_by(SerpEntry.rank)
                )
                result = await session.execute(stmt)
                serp_entries = result.scalars().all()

                # Process each competitor page
                pages_processed = 0
                pages_skipped = 0
                pages_recent = 0
                for entry in serp_entries:
                    if entry.competitor_page_id:
                        # Check snapshot age
                        should_skip, _ = await check_snapshot_age(
                            entry.competitor_page_id, 
                            session, 
                            logger
                        )
                        if should_skip:
                            pages_recent += 1
                            continue
                        
                        logger.info(f"Scraping competitor page {entry.competitor_page_id}")
                        scrape_result = await competitor_page_scrape(ctx, entry.competitor_page_id)
                        if "error" in scrape_result.lower():
                            logger.warning(f"Error scraping competitor page {entry.competitor_page_id}: {scrape_result}")
                            pages_skipped += 1
                        else:
                            pages_processed += 1

                logger.info(
                    f"Content scraping complete. "
                    f"Processed: {pages_processed}, "
                    f"Skipped (errors): {pages_skipped}, "
                    f"Skipped (recent): {pages_recent}"
                )

                # Update brief status and metadata
                brief.status = "completed"
                brief.completed_at = datetime.now(UTC)
                
                # Safely handle metadata
                current_metadata = brief.brief_metadata if brief.brief_metadata is not None else {}
                if isinstance(current_metadata, str):
                    current_metadata = json.loads(current_metadata)
                elif not isinstance(current_metadata, dict):
                    current_metadata = {}
                
                # Update with new metadata
                current_metadata.update({
                    "last_process_stats": {
                        "pages_processed": pages_processed,
                        "pages_skipped_errors": pages_skipped,
                        "pages_skipped_recent": pages_recent,
                        "processed_at": datetime.now(UTC).isoformat()
                    }
                })
                brief.brief_metadata = current_metadata
                
                success_msg = (
                    f"Successfully processed brief {brief_id}. "
                    f"Processed: {pages_processed}, "
                    f"Skipped (errors): {pages_skipped}, "
                    f"Skipped (recent): {pages_recent}"
                )
                logger.info(success_msg)
                return success_msg

    except Exception as e:
        error_msg = f"Error processing brief {brief_id}: {str(e)}"
        logger.error(error_msg)
        
        # Update brief status with error details
        async with async_session() as session:
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if brief:
                    brief.status = "error"
                    brief.error_message = error_msg
                    
                    # Safely handle metadata for error case
                    current_metadata = brief.brief_metadata if brief.brief_metadata is not None else {}
                    if isinstance(current_metadata, str):
                        current_metadata = json.loads(current_metadata)
                    elif not isinstance(current_metadata, dict):
                        current_metadata = {}
                    
                    current_metadata.update({
                        "last_error": {
                            "message": str(e),
                            "timestamp": datetime.now(UTC).isoformat()
                        }
                    })
                    brief.brief_metadata = current_metadata
        
        return error_msg
