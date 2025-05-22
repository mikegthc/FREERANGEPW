from arq.connections import RedisSettings, create_pool
from arq.worker import Worker
import asyncio
from loguru import logger

from src.app.core.config import settings
from src.app.core.worker.constants import queue_name, RETRY_DELAY
from src.app.core.worker.tasks.graph_orchestrator import process_brief_with_graph
from src.app.core.worker.tasks.tracked_page_tasks import tracked_page_scrape, generate_tracked_page_ai_insights
from src.app.core.worker.tasks.serp_tasks import serp_api_search
from src.app.core.worker.tasks.competitor_tasks import competitor_page_scrape, generate_competitor_ai_insights, analyze_competitor_content, scrape_competitor
from src.app.core.worker.tasks.keyword_extraction_tasks import (
    extract_keywords, 
    score_keywords, 
    calculate_competitor_usage_and_gap, 
    get_keyword_data_from_semrush,
    get_keyword_embeddings,
    get_keyword_intents,
    get_related_keywords_semrush,
    extract_keywords_from_snapshot,
    get_google_ads_keywords,
    populate_keyword_data,
    process_keyword_extraction_for_graph,
    get_google_autocomplete_suggestions,
)
from src.app.core.worker.tasks.brief_tasks import attach_missing_sections
from src.app.core.worker.tasks.performance_tasks import fetch_page_performance, generate_performance_metrics_insights
from src.app.core.utils.circuit_breaker import CircuitBreaker
from src.app.core.worker.tasks.unified_page_analysis import process_unified_content_analysis_for_graph
from src.app.core.worker.tasks.insights_tasks import process_keyword_placement_for_graph
from src.app.services.semrush_service import SemrushService
from src.app.services.serp_service import SerpService
from src.app.services.ai_service import AIService

async def startup(ctx):
    """Initialize worker context."""
    # Connect to Redis
    redis_settings = RedisSettings(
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
    ctx['redis'] = await create_pool(redis_settings)
    
    # Initialize circuit breakers for external services
    ctx['openai_circuit'] = CircuitBreaker("openai-api")
    ctx['serp_circuit'] = CircuitBreaker("serp-api")
    ctx['semrush_circuit'] = CircuitBreaker("semrush-api")
    
    # Initialize services with circuit breakers
    ctx['semrush_service'] = SemrushService(
        api_key=settings.SEMRUSH_API_KEY, 
        mock=settings.MOCK_API,
        worker_ctx=ctx
    )
    
    ctx['serp_service'] = SerpService(
        api_key=settings.SERPAPI_KEY,
        mock=settings.MOCK_API,
        worker_ctx=ctx
    )
    
    ctx['ai_service'] = AIService(
        api_key=settings.OPENAI_API_KEY,
        mock=settings.MOCK_API,
        worker_ctx=ctx
    )
    
    # Define worker functions
    functions = {
        # Main orchestration functions
        'process_brief_with_graph': process_brief_with_graph,  # New graph-based approach
        
        # Task-specific functions
        'tracked_page_scrape': tracked_page_scrape,
        'serp_api_search': serp_api_search,
        'competitor_page_scrape': competitor_page_scrape,
        'scrape_competitor': scrape_competitor,
        'analyze_competitor_content': analyze_competitor_content,
        'extract_keywords': extract_keywords,
        'extract_keywords_from_snapshot': extract_keywords_from_snapshot,
        'get_google_autocomplete_suggestions': get_google_autocomplete_suggestions,
        'process_keyword_extraction_for_graph': process_keyword_extraction_for_graph,
        'process_keyword_placement_for_graph': process_keyword_placement_for_graph,
        'calculate_competitor_usage_and_gap': calculate_competitor_usage_and_gap,
        'score_keywords': score_keywords,
        'get_keyword_data_from_semrush': get_keyword_data_from_semrush,
        'get_keyword_embeddings': get_keyword_embeddings,
        'get_google_ads_keywords': get_google_ads_keywords,
        'get_keyword_intents': get_keyword_intents,
        'get_related_keywords_semrush': get_related_keywords_semrush,
        'attach_missing_sections': attach_missing_sections,
        'fetch_page_performance': fetch_page_performance,
        'process_content_analysis_for_graph': process_unified_content_analysis_for_graph,  # Using unified content analysis
        'populate_keyword_data': populate_keyword_data,
        # AI Insights functions
        'generate_tracked_page_ai_insights': generate_tracked_page_ai_insights,
        'generate_competitor_ai_insights': generate_competitor_ai_insights,
        'generate_performance_metrics_insights': generate_performance_metrics_insights,
    }
    
    return functions

async def shutdown(ctx):
    """Perform cleanup when worker shuts down."""
    if 'redis' in ctx:
        await ctx['redis'].close()

class WorkerSettings:
    """ARQ worker settings."""
    redis_settings = RedisSettings(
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
    
    queue_name = queue_name
    on_startup = startup
    on_shutdown = shutdown
    max_jobs = 10
    job_timeout = 3600  # 1 hour
    health_check_interval = 30  # Check health every 30 seconds
    retry_delay = RETRY_DELAY  # 5 seconds
    max_tries = 5  # Maximum number of job retries

async def create_worker():
    """Create an ARQ worker."""
    return Worker(
        WorkerSettings.redis_settings,
        queue_name=WorkerSettings.queue_name,
        functions=await startup({}),
        max_jobs=WorkerSettings.max_jobs,
        job_timeout=WorkerSettings.job_timeout,
        health_check_interval=WorkerSettings.health_check_interval,
        retry_delay=WorkerSettings.retry_delay,
        max_tries=WorkerSettings.max_tries
    ) 