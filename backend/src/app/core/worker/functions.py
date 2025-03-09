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
from src.app.core.content_analyzer import ContentAnalyzer
from src.app.core.worker.db import get_db_session
from src.app.core.worker.task_chain import BriefTaskChain
from src.app.core.worker.progress import JobProgress
from src.app.core.worker.utils import get_deterministic_job_id, get_job_timeouts, get_tracked_pages

asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())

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
            #"google_domain": self.google_domain,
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


