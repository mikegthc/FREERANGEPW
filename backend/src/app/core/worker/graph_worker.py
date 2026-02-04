"""Graph-based worker configuration for ARQ.

This module defines the functions that will be registered with the ARQ worker for the graph-based task orchestration
system.
"""

from arq.connections import RedisSettings
from loguru import logger

from src.app.core.config import settings
from src.app.core.worker.constants import queue_name

# Import all task functions that will be registered with the worker
from src.app.core.worker.tasks.brief_tasks import attach_missing_sections
from src.app.core.worker.tasks.competitor_tasks import (
    analyze_competitor_content,
    competitor_page_scrape,
    generate_competitor_ai_insights,
)
from src.app.core.worker.tasks.graph_orchestrator import (
    process_brief_with_graph,
    process_competitor_analysis_with_graph,
    process_keyword_analysis_with_graph,
)
from src.app.core.worker.tasks.insights_tasks import process_keyword_placement_for_graph
from src.app.core.worker.tasks.keyword_extraction_tasks import (
    calculate_competitor_usage_and_gap,
    extract_keywords,
    extract_keywords_from_snapshot,
    generate_keywords_from_seed,
    get_google_ads_keywords,
    get_google_autocomplete_suggestions,
    get_keyword_embeddings,
    get_keyword_intents,
    get_related_keywords_semrush,
    process_keyword_extraction_for_graph,
    score_keywords,
)

# Import optimized semrush data processing
from src.app.core.worker.tasks.optimize_semrush_data import process_semrush_data
from src.app.core.worker.tasks.performance_tasks import fetch_page_performance, generate_performance_metrics_insights
from src.app.core.worker.tasks.serp_tasks import serp_api_search
from src.app.core.worker.tasks.tracked_page_tasks import generate_tracked_page_ai_insights, tracked_page_scrape
from src.app.core.worker.tasks.unified_page_analysis import process_unified_content_analysis_for_graph


# consider removing
# Define the functions that will be registered with the worker
class GraphWorkerSettings:
    """Settings for the graph-based ARQ worker."""

    functions = [
        # Graph-based orchestrators
        process_brief_with_graph,
        process_keyword_analysis_with_graph,
        process_competitor_analysis_with_graph,
        # Individual task functions
        attach_missing_sections,
        tracked_page_scrape,
        generate_tracked_page_ai_insights,
        serp_api_search,
        competitor_page_scrape,
        analyze_competitor_content,
        generate_competitor_ai_insights,
        extract_keywords_from_snapshot,
        extract_keywords,
        calculate_competitor_usage_and_gap,
        process_keyword_extraction_for_graph,
        get_related_keywords_semrush,
        get_google_autocomplete_suggestions,
        generate_keywords_from_seed,
        get_keyword_intents,
        get_keyword_embeddings,
        get_google_ads_keywords,
        score_keywords,
        process_semrush_data,
        process_keyword_placement_for_graph,
        fetch_page_performance,
        generate_performance_metrics_insights,
        process_unified_content_analysis_for_graph,
    ]

    redis_settings = RedisSettings(
        host=settings.REDIS_QUEUE_HOST,
        port=settings.REDIS_QUEUE_PORT,
        username=settings.REDIS_QUEUE_USERNAME
        if hasattr(settings, "REDIS_QUEUE_USERNAME") and settings.REDIS_QUEUE_USERNAME
        else None,
        password=settings.REDIS_QUEUE_PASSWORD
        if hasattr(settings, "REDIS_QUEUE_PASSWORD") and settings.REDIS_QUEUE_PASSWORD
        else None,
        ssl=settings.REDIS_QUEUE_SSL_ENABLED
        if hasattr(settings, "REDIS_QUEUE_SSL_ENABLED") and settings.REDIS_QUEUE_SSL_ENABLED
        else False,
        database=settings.REDIS_DB,
        conn_timeout=5,
        conn_retries=10,
        conn_retry_delay=1,
        retry_on_timeout=True,
    )

    queue_name = queue_name

    # Set a longer job timeout for complex tasks
    job_timeout = 3600  # 1 hour

    # Set a reasonable keep_result_forever value
    keep_result_forever = False

    # Set a reasonable max_jobs value
    max_jobs = 10

    # Set a reasonable on_startup callback
    async def on_startup(ctx) -> None:
        """Log when the worker starts up."""
        logger.info("Graph-based worker starting up")
        logger.info(f"Using queue: {queue_name}")
        logger.info(
            f"Redis connection: {settings.REDIS_QUEUE_HOST}:{settings.REDIS_QUEUE_PORT} (user={settings.REDIS_QUEUE_USERNAME}, ssl={settings.REDIS_QUEUE_SSL_ENABLED})"
        )

    # Set a reasonable on_shutdown callback
    async def on_shutdown(ctx) -> None:
        """Log when the worker shuts down."""
        logger.info("Graph-based worker shutting down")
