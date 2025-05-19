"""
Lifecycle management for the ARQ worker.
Contains functions for startup, shutdown, and other lifecycle events.
"""

import asyncio
import httpx
from loguru import logger
from typing import Dict, Any
from arq.worker import Worker
from arq.connections import create_pool

from src.app.core.config import settings
from src.app.services.ai_service import AIService
from src.app.services.serp_service import SerpService
from src.app.services.firecrawl import FirecrawlService
from src.app.services.semrush_service import SemrushService
from src.app.services.google_ads_service import GoogleAdsService
from .constants import HTTP_TIMEOUT

async def sample_background_task(ctx: Worker, name: str) -> str:
    """Simple background task for testing."""
    return f"Hello, {name}!"

async def startup(ctx: Worker) -> None:
    """
    Startup function for the ARQ worker.
    Initializes services and connections.
    
    Args:
        ctx: ARQ worker context
    """
    logger.info("🚀 Starting worker...")
    
    # Create a shared httpx client for the worker with timeout
    timeout = httpx.Timeout(timeout=HTTP_TIMEOUT)
    limits = httpx.Limits(max_keepalive_connections=5, max_connections=10)
    ctx['http_client'] = httpx.AsyncClient(timeout=timeout, limits=limits)
    
    # Initialize services
    ctx['ai_service'] = AIService(
        api_key=settings.OPENAI_API_KEY,
        worker_ctx=ctx
    )
    
    ctx['serp_service'] = SerpService(
        api_key=settings.SERPAPI_KEY,
        worker_ctx=ctx
    )
    
    ctx['firecrawl_service'] = FirecrawlService(
        api_key=settings.FIRECRAWL_API_KEY,
        worker_ctx=ctx
    )
    
    ctx['semrush_service'] = SemrushService(
        api_key=settings.SEMRUSH_API_KEY,
        worker_ctx=ctx
    )
    ctx['google_ads_service'] = GoogleAdsService(
        worker_ctx=ctx
    )
    logger.success("✅ Worker startup complete")

async def shutdown(ctx: Worker) -> None:
    """
    Shutdown function for the ARQ worker.
    Closes connections and cleans up resources.
    
    Args:
        ctx: ARQ worker context
    """
    logger.info("🛑 Shutting down worker...")
    
    # Close the shared httpx client
    if 'http_client' in ctx:
        await ctx['http_client'].aclose()
    
    # Close any other connections or resources
    for service_name in ['ai_service', 'serp_service', 'firecrawl_service', 'semrush_service', 'google_ads_service']:
        if service_name in ctx:
            service = ctx[service_name]
            await _close_service(service)
    
    logger.success("✨ Worker shutdown complete")

async def on_job_start(ctx: Dict[str, Any]) -> None:
    """
    Called when a job starts.
    
    Args:
        ctx: Job context
    """
    job = ctx.get('job')
    if job:
        logger.info(f"Starting job {job.function_name} (job_id: {job.job_id})")

async def on_job_end(ctx: Dict[str, Any]) -> None:
    """
    Called when a job ends.
    
    Args:
        ctx: Job context
    """
    job = ctx.get('job')
    if job:
        logger.info(f"Completed job {job.function_name} (job_id: {job.job_id})")

async def _close_service(service: Any) -> None:
    """
    Helper function to close a service if it has a close method.
    
    Args:
        service: Service to close
    """
    try:
        if hasattr(service, 'aclose') and callable(service.aclose):
            await service.aclose()
        elif hasattr(service, 'close') and callable(service.close):
            await service.close()
    except Exception as e:
        logger.error(f"Error closing service {type(service).__name__}: {str(e)}") 