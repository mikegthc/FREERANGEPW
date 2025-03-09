"""Utility functions for worker tasks."""
from typing import Optional, Dict, Any, Tuple, List
from src.app.models.seo import TrackedPage
from src.app.models.serp import CompetitorSnapshot
from src.app.core.worker.db import get_db_session
from loguru import logger
from sqlalchemy import or_, select
from urllib.parse import urlparse
from datetime import datetime, UTC, timedelta
from sqlalchemy.ext.asyncio import AsyncSession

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

def get_job_timeouts(job_type: str) -> Tuple[float, float]:
    """
    Get appropriate timeouts for different job types.
    
    Args:
        job_type: Type of job (e.g., 'extract_keywords', 'analyze_content')
        
    Returns:
        Tuple of (job_timeout, http_timeout) in seconds
    """
    # Default timeouts
    default_job_timeout = 600.0  # 10 minutes
    default_http_timeout = 30.0  # 30 seconds
    
    # Job-specific timeouts
    timeouts = {
        # AI-intensive tasks need longer timeouts
        'extract_keywords': (1200.0, 180.0),  # 20 min job, 3 min http
        'analyze_and_create_keyword_placements': (1200.0, 180.0),  # 20 min job, 3 min http
        'analyze_competitor_content': (900.0, 120.0),  # 15 min job, 2 min http
        'process_brief': (3600.0, 60.0),  # 1 hour job, 1 min http
        
        # Network-intensive tasks
        'competitor_page_scrape': (600.0, 60.0),  # 10 min job, 1 min http
        'tracked_page_scrape': (600.0, 60.0),  # 10 min job, 1 min http
        'serp_api_search': (600.0, 60.0),  # 10 min job, 1 min http
        
        # Quick tasks
        'extract_headings_from_snapshot': (300.0, 30.0),  # 5 min job, 30 sec http
        'analyze_page_snapshot': (600.0, 60.0),  # 10 min job, 1 min http
        'attach_missing_sections': (300.0, 30.0),  # 5 min job, 30 sec http
        'fetch_page_performance': (600.0, 60.0),  # 10 min job, 1 min http
    }
    
    return timeouts.get(job_type, (default_job_timeout, default_http_timeout)) 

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

def extract_domain(url: str) -> str:
    """
    Simple helper to extract a domain from a URL.
    
    Args:
        url: URL to extract domain from
        
    Returns:
        Domain name
    """
    parsed_uri = urlparse(url)
    return parsed_uri.netloc

async def check_snapshot_age(
    competitor_page_id: int,
    session: AsyncSession,
    logger_instance: Any
) -> tuple[bool, Optional[CompetitorSnapshot]]:
    """
    Check if a competitor page has a recent snapshot (less than 3 months old).
    
    Args:
        competitor_page_id: ID of the competitor page
        session: Database session
        logger_instance: Logger instance
        
    Returns:
        Tuple of (should_skip: bool, existing_snapshot: Optional[CompetitorSnapshot])
        should_skip is True if there's a recent snapshot (< 3 months old)
    """
    # Check if we already have a successful snapshot
    stmt = (
        select(CompetitorSnapshot)
        .where(
            CompetitorSnapshot.competitor_page_id == competitor_page_id,
            CompetitorSnapshot.is_deleted == False,
            CompetitorSnapshot.status == "completed"
        )
        .order_by(CompetitorSnapshot.created_at.desc())
        .limit(1)
    )
    
    result = await session.execute(stmt)
    existing_snapshot = result.scalar_one_or_none()
    
    if existing_snapshot:
        # Check if the snapshot is recent (less than 3 months old)
        three_months_ago = datetime.now(UTC) - timedelta(days=90)
        if existing_snapshot.created_at > three_months_ago:
            logger_instance.info(f"Recent snapshot found for competitor page {competitor_page_id}, skipping scrape")
            return True, existing_snapshot
        else:
            logger_instance.info(f"Snapshot for competitor page {competitor_page_id} is older than 3 months, proceeding with scrape")
    else:
        logger_instance.info(f"No existing snapshot found for competitor page {competitor_page_id}, proceeding with scrape")
    
    return False, existing_snapshot