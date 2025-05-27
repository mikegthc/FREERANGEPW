"""
Script to run a worker for the graph-based orchestrator.

This script starts an ARQ worker that can process tasks using the graph-based
orchestrator. It uses the same Redis connection as the regular worker, but
registers the graph-specific functions.
"""

import asyncio
import os
import sys
from arq.worker import Worker
from arq.connections import RedisSettings
from loguru import logger
from src.app.core.utils.circuit_breaker import CircuitBreaker
from src.app.core.worker.constants import HTTP_TIMEOUT

from src.app.core.config import settings
from src.app.core.worker.constants import queue_name, JOB_RESULT_TTL
from src.app.core.worker.tasks.graph_orchestrator import process_brief_with_graph
from src.app.services.ai_service import AIService
from src.app.services.serp_service import SerpService
from src.app.services.semrush_service import SemrushService
from src.app.services.firecrawl import FirecrawlService
from src.app.services.google_ads_service import GoogleAdsService

# Import all task functions from the task modules
from src.app.core.worker.tasks import (
    # Brief tasks
    attach_missing_sections,
    
    # Competitor tasks
    competitor_page_scrape,
    analyze_competitor_content,
    generate_competitor_ai_insights,
    
    # Keyword tasks
    extract_keywords,
    extract_keywords_from_snapshot,
    extract_keywords_from_snippets,
    process_keyword_extraction_for_graph,
    process_keyword_placement_for_graph,
    calculate_competitor_usage_and_gap,
    score_keywords,
    get_related_keywords_semrush,
    get_google_autocomplete_suggestions,
    get_google_ads_keywords,
    generate_keywords_from_seed,
    get_keyword_intents,
    get_keyword_embeddings,
    get_keyword_data_from_semrush,
)
# Import the optimized semrush module directly
from src.app.core.worker.tasks.optimize_semrush_data import process_semrush_data, process_semrush_data_for_graph

# Insights tasks
from src.app.core.worker.tasks import (
    process_ai_insights_for_graph,
    process_tracked_page_insights_core,
    process_competitor_insights_core,
    process_performance_insights_core,
    analyze_and_create_keyword_placements_core,
)

# Page analysis tasks
from src.app.core.worker.tasks import (
    analyze_snapshot,
    process_unified_content_analysis_for_graph,
)

# Performance tasks
from src.app.core.worker.tasks import (
    fetch_page_performance,
    generate_performance_metrics_insights,
)

# SERP tasks
from src.app.core.worker.tasks import (
    serp_api_search,
)

# Tracked page tasks
from src.app.core.worker.tasks import (
    tracked_page_scrape,
    generate_tracked_page_ai_insights,
)

async def startup(ctx):
    """
    Startup function for the worker.
    
    This function is called when the worker starts up. It initializes the services
    and adds them to the worker context.
    
    Args:
        ctx: Worker context
    """
    logger.info("Starting graph worker...")
    
    # Initialize circuit breakers with proper configuration
    ctx['openai_circuit'] = CircuitBreaker(
        name="openai-api",
        failure_threshold=5,
        recovery_timeout=30,
        timeout=HTTP_TIMEOUT
    )
    ctx['serp_circuit'] = CircuitBreaker(
        name="serp-api",
        failure_threshold=5,
        recovery_timeout=30,
        timeout=HTTP_TIMEOUT
    )
    ctx['semrush_circuit'] = CircuitBreaker(
        name="semrush-api",
        failure_threshold=5,
        recovery_timeout=30,
        timeout=HTTP_TIMEOUT
    )
    
    logger.info("Initialized circuit breakers")
    
    # Initialize services with circuit breakers
    ctx['ai_service'] = AIService(mock=settings.MOCK_API, worker_ctx=ctx)
    ctx['serp_service'] = SerpService(mock=settings.MOCK_API, worker_ctx=ctx)
    ctx['semrush_service'] = SemrushService(mock=settings.MOCK_API, worker_ctx=ctx)
    ctx['firecrawl_service'] = FirecrawlService(mock=settings.MOCK_API)
    ctx['google_ads_service'] = GoogleAdsService(worker_ctx=ctx)
    
    logger.info(f"Worker initialized with queue: {queue_name}")

async def shutdown(ctx):
    """
    Shutdown function for the worker.
    
    This function is called when the worker shuts down. It closes any open
    connections and performs cleanup.
    
    Args:
        ctx: Worker context
    """
    logger.info("Shutting down graph worker...")
    
    # Close service connections
    if 'serp_service' in ctx:
        await ctx['serp_service'].close()
    
    logger.info("Worker shutdown complete")

def get_redis_settings():
    """
    Get Redis connection settings.
    
    Returns:
        RedisSettings: Redis connection settings
    """
    return RedisSettings(
        host=settings.REDIS_QUEUE_HOST,
        port=settings.REDIS_QUEUE_PORT,
        username=settings.REDIS_QUEUE_USERNAME if hasattr(settings, 'REDIS_QUEUE_USERNAME') and settings.REDIS_QUEUE_USERNAME else None,
        password=settings.REDIS_QUEUE_PASSWORD if hasattr(settings, 'REDIS_QUEUE_PASSWORD') and settings.REDIS_QUEUE_PASSWORD else None,
        ssl=settings.REDIS_QUEUE_SSL_ENABLED if hasattr(settings, 'REDIS_QUEUE_SSL_ENABLED') and settings.REDIS_QUEUE_SSL_ENABLED else False,
        database=settings.REDIS_DB,
        conn_timeout=5,
        conn_retries=10,
        conn_retry_delay=1,
        retry_on_timeout=True
    )

async def main():
    """Run the worker."""
    redis_settings = get_redis_settings()
    
    # Create the worker
    worker = Worker(
        functions=[
            # Graph orchestrator
            process_brief_with_graph,
            
            # Brief tasks
            attach_missing_sections,
            
            # Competitor tasks
            competitor_page_scrape,
            analyze_competitor_content,
            generate_competitor_ai_insights,
            
            # Keyword tasks
            extract_keywords,
            extract_keywords_from_snapshot,
            extract_keywords_from_snippets,
            process_keyword_extraction_for_graph,
            process_keyword_placement_for_graph,
            calculate_competitor_usage_and_gap,
            score_keywords,
            get_related_keywords_semrush,
            get_google_autocomplete_suggestions,
            get_google_ads_keywords,
            generate_keywords_from_seed,
            get_keyword_intents,
            get_keyword_embeddings,
            get_keyword_data_from_semrush,
            process_semrush_data,
            process_semrush_data_for_graph,
            
            # Insights tasks
            process_ai_insights_for_graph,
            process_tracked_page_insights_core,
            process_competitor_insights_core,
            process_performance_insights_core,
            analyze_and_create_keyword_placements_core,
            
            # Page analysis tasks
            analyze_snapshot,
            process_unified_content_analysis_for_graph,
            
            # Performance tasks
            fetch_page_performance,
            generate_performance_metrics_insights,
            
            # SERP tasks
            serp_api_search,
            
            # Tracked page tasks
            tracked_page_scrape,
            generate_tracked_page_ai_insights,
        ],
        redis_settings=redis_settings,
        queue_name=queue_name,
        on_startup=startup,
        on_shutdown=shutdown,
        max_jobs=settings.WORKER_MAX_JOBS,
        job_timeout=settings.WORKER_JOB_TIMEOUT,
        keep_result=JOB_RESULT_TTL,
        poll_delay=settings.WORKER_POLL_DELAY,
    )
    
    # Start the worker
    await worker.async_run()

if __name__ == "__main__":
    # Configure logging
    logger.remove()
    logger.add(
        sys.stdout,
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>"
    )
    
    # Run the worker
    asyncio.run(main())