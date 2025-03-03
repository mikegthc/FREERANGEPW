"""ARQ worker settings and initialization."""
import sys
from pathlib import Path
from arq.connections import RedisSettings
from typing import Optional, Dict, Any
from loguru import logger
import asyncio
from concurrent.futures import ProcessPoolExecutor
import httpx
from functools import wraps
import os
from datetime import datetime
import json

# Add the project root to Python path
project_root = str(Path(__file__).parent.parent.parent.parent.parent)
sys.path.insert(0, project_root)

from src.app.core.config import settings
from src.app.core.worker.functions import (
    process_brief,  # Main orchestrator function
    serp_api_search,  # Internal function
    competitor_page_scrape,  # Internal function
    extract_headings_from_snapshot,  # Heading extraction function
    analyze_competitor_content,  # Add the new function
    tracked_page_scrape,  # Add tracked page scraping
    attach_missing_sections,  # Add the new function here
)
from src.app.core.worker.tasks.keyword_extraction import (
    extract_keywords,
    extract_keywords_from_snapshot,  # Keyword extraction function
    calculate_competitor_usage_and_gap,
    get_related_keywords_semrush,
    get_google_autocomplete_suggestions,
    generate_keywords_from_seed,
    get_keyword_intents,
    get_keyword_embeddings,
    score_keywords,
    get_keyword_data_from_semrush,
)
from src.app.core.worker.tasks.page_performance import fetch_page_performance
from src.app.core.worker.tasks.keyword_placement import analyze_and_create_keyword_placements
from src.app.core.worker.tasks.tracked_page_insights import generate_tracked_page_ai_insights
from src.app.core.worker.tasks.performance_metrics_insights import generate_performance_metrics_insights
from src.app.core.worker.tasks.competitor_insights import generate_competitor_insights
from src.app.core.worker.analyze_page_snapshot import analyze_page_snapshot
from src.app.services.ai_service import AIService
from src.app.services.serp_service import SerpService
from src.app.services.firecrawl import FirecrawlService
from src.app.services.semrush_service import SemrushService
from src.app.core.redis_pool import get_arq_redis, close_redis_connections

# Constants for job management
JOB_TIMEOUT = int(os.getenv('WORKER_JOB_TIMEOUT', '600'))  # 10 minutes default
HEALTH_CHECK_INTERVAL = int(os.getenv('WORKER_HEALTH_CHECK_INTERVAL', '30'))
MAX_JOBS = int(os.getenv('WORKER_MAX_JOBS', '10'))
POLL_DELAY = float(os.getenv('WORKER_POLL_DELAY', '3'))
CLEANUP_INTERVAL = int(os.getenv('WORKER_CLEANUP_INTERVAL', '60'))
# Reduce job result retention time to allow faster reprocessing
JOB_RESULT_TTL = int(os.getenv('WORKER_JOB_RESULT_TTL', '60'))  # 1 minute default
ENABLE_HOT_RELOAD = os.getenv('WORKER_RELOAD', '').lower() == 'true'
IS_PRODUCTION = os.getenv('ENVIRONMENT', '').lower() == 'production'

# Redis settings with environment variable overrides and improved connection handling
REDIS_SETTINGS = RedisSettings(
    host=settings.REDIS_QUEUE_HOST,
    port=settings.REDIS_QUEUE_PORT,
    password=settings.REDIS_PASSWORD if hasattr(settings, 'REDIS_PASSWORD') and settings.REDIS_PASSWORD else None,
    database=int(os.getenv('WORKER_REDIS_DB', '0')),
    conn_timeout=int(os.getenv('REDIS_CONN_TIMEOUT', '5')),  # Increase connection timeout
    conn_retries=int(os.getenv('REDIS_CONN_RETRIES', '10')),  # Increase retry attempts
    conn_retry_delay=int(os.getenv('REDIS_RETRY_DELAY', '1')),  # Delay between retries
    max_connections=int(os.getenv('REDIS_MAX_CONNECTIONS', '100')),  # Increased from 50 to 100
    retry_on_timeout=True,  # Retry on timeout errors
    retry_on_error=[Exception]  # Retry on all exceptions
)

# Set up Loguru logger with structured output
log_path = Path("logs")
log_path.mkdir(exist_ok=True)

# Remove default handler and add our custom handlers
logger.remove()

def format_record(record):
    """Format a record for logging."""
    # Development format (human readable)
    if not IS_PRODUCTION:
        return (
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
            "<level>{message}</level>\n"
        )

    # Production format (JSON)
    log_data = {
        "timestamp": record["time"].isoformat(),
        "level": record["level"].name,
        "message": record["message"],
        "module": record["name"],
        "function": record["function"],
        "line": record["line"]
    }
    
    # Safely add extra fields
    if record["extra"]:
        log_data["extra"] = {
            k: str(v) if not isinstance(v, (str, int, float, bool, type(None))) else v
            for k, v in record["extra"].items()
        }
    
    # Add exception info if present
    if record["exception"] is not None:
        log_data["exception"] = str(record["exception"])
    
    return json.dumps(log_data) + "\n"

# Add handlers based on environment
if not IS_PRODUCTION:
    # Development: Console output with colors
    logger.add(
        sys.stdout,
        format=format_record,
        level="DEBUG",
        colorize=True,
        enqueue=True  # Enable thread-safe logging
    )
else:
    # Production: JSON file output
    logger.add(
        "logs/worker_{time:YYYY-MM-DD}.json",
        format=format_record,
        rotation="1 day",
        retention="30 days",
        level="INFO",
        compression="zip",
        serialize=False,
        enqueue=True  # Enable thread-safe logging
    )

async def _close_service(service: Any) -> None:
    """Helper to close a service with proper error handling."""
    try:
        if hasattr(service, "aclose") and callable(service.aclose):
            await service.aclose()
        elif hasattr(service, "close") and callable(service.close):
            await service.close()
    except Exception as e:
        logger.error(f"Error closing service {service.__class__.__name__}: {e}")

async def startup(ctx: Dict[str, Any]) -> None:
    """Initialize worker context with shared resources."""
    logger.info("Initializing worker resources...")
    
    try:
        # Import the Redis pool manager
        from src.app.core.redis_pool import get_arq_redis
        
        # Create a process pool for CPU-bound tasks
        ctx['process_pool'] = ProcessPoolExecutor()
        
        # Create shared httpx client for HTTP calls with optimized settings
        timeout = httpx.Timeout(connect=30.0, read=30.0, write=30.0, pool=30.0)
        limits = httpx.Limits(max_keepalive_connections=5, max_connections=10)
        ctx['http_client'] = httpx.AsyncClient(timeout=timeout, limits=limits)
        
        # Get the ARQ Redis client from our pool manager
        # This will reuse the connection if it already exists
        try:
            # If ARQ has already created a Redis connection, use that
            if hasattr(ctx, 'redis') and ctx['redis'] is not None:
                logger.info("Using existing ARQ Redis connection")
            else:
                # Otherwise, get a connection from our pool
                logger.info("Getting Redis connection from pool")
                ctx['redis'] = await get_arq_redis(REDIS_SETTINGS)
                logger.info("Successfully connected to Redis")
        except Exception as e:
            logger.error(f"Failed to connect to Redis: {str(e)}")
            raise
        
        # Initialize services with worker context
        ctx['ai_service'] = AIService(worker_ctx=ctx)
        ctx['serp_service'] = SerpService(worker_ctx=ctx)
        ctx['firecrawl_service'] = FirecrawlService()
        ctx['semrush_service'] = SemrushService(worker_ctx=ctx)
        # Initialize competitor scraping semaphore
        try:
            concurrency_limit = int(settings.WORKER_COMPETITOR_CONCURRENCY)
        except (ValueError, AttributeError):
            concurrency_limit = 5
        ctx['competitor_semaphore'] = asyncio.Semaphore(concurrency_limit)
        
        # Add Redis operation semaphore to limit concurrent Redis operations
        ctx['redis_semaphore'] = asyncio.Semaphore(20)
        
        # Store logger in context
        ctx['logger'] = logger.bind(worker_id=id(ctx))
        
        # Initialize metrics (if using)
        if hasattr(settings, 'ENABLE_METRICS') and settings.ENABLE_METRICS:
            from prometheus_client import Counter, Histogram
            ctx['metrics'] = {
                'jobs_total': Counter('arq_jobs_total', 'Total jobs processed', ['function']),
                'job_duration_seconds': Histogram('arq_job_duration_seconds', 'Job duration in seconds', ['function']),
                'job_errors_total': Counter('arq_job_errors_total', 'Total job errors', ['function', 'error_type'])
            }
        
        logger.success("✨ Worker resources initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize worker resources: {e}")
        # Clean up any resources that were created
        if 'process_pool' in ctx:
            ctx['process_pool'].shutdown(wait=False)
        if 'http_client' in ctx:
            await ctx['http_client'].aclose()
        raise

async def shutdown(ctx: Dict[str, Any]) -> None:
    """Clean up worker resources."""
    logger.info("Cleaning up worker resources...")
    
    # Import the Redis pool manager
    from src.app.core.redis_pool import close_redis_connections
    
    # Close all services
    services = ['ai_service', 'serp_service', 'firecrawl_service']
    await asyncio.gather(
        *[_close_service(ctx.get(name)) for name in services if name in ctx],
        return_exceptions=True
    )
    
    # Close HTTP client
    if 'http_client' in ctx:
        await ctx['http_client'].aclose()
    
    # Shutdown process pool
    if 'process_pool' in ctx:
        ctx['process_pool'].shutdown(wait=True)
    
    # Close Redis connections
    try:
        # Let ARQ close its own Redis connection
        if 'redis' in ctx and ctx['redis'] is not None:
            try:
                await ctx['redis'].close()
                logger.info("ARQ Redis connection closed")
            except Exception as e:
                logger.error(f"Error closing ARQ Redis connection: {e}")
        
        # Close all Redis connections in our pool
        await close_redis_connections()
    except Exception as e:
        logger.error(f"Error closing Redis connections: {e}")
    
    logger.success("✨ Worker cleanup complete")

async def on_job_start(ctx: Dict[str, Any]) -> None:
    """Log when a job starts with structured context."""
    job_id = ctx.get('job_id', 'unknown')
    function_name = ctx.get('function', 'unknown')
    args = ctx.get('args', [])
    kwargs = ctx.get('kwargs', {})
    try_count = ctx.get('job_try', 1)
    
    # Create structured log context
    log_ctx = {
        'job_id': job_id,
        'function': function_name,
        'try_count': try_count,
        'args': args,
        'kwargs': kwargs,
        'start_time': datetime.utcnow().isoformat()
    }
    
    # Log with structured context
    logger.bind(**log_ctx).info("Starting job")
    
    # Update metrics if enabled
    if metrics := ctx.get('metrics'):
        metrics['jobs_total'].labels(function=function_name).inc()

async def on_job_end(ctx: Dict[str, Any]) -> None:
    """Log when a job completes with metrics and structured context."""
    job_id = ctx.get('job_id', 'unknown')
    function_name = ctx.get('function', 'unknown')
    try_count = ctx.get('job_try', 1)
    result = ctx.get('result')
    
    # Create structured log context
    log_ctx = {
        'job_id': job_id,
        'function': function_name,
        'try_count': try_count,
        'end_time': datetime.utcnow().isoformat()
    }
    
    if isinstance(result, Exception):
        error_type = type(result).__name__
        error_msg = str(result)
        log_ctx.update({
            'error_type': error_type,
            'error_message': error_msg
        })
        logger.bind(**log_ctx).error(f"Job failed: {error_msg}")
        
        # Update error metrics if enabled
        if metrics := ctx.get('metrics'):
            metrics['job_errors_total'].labels(
                function=function_name,
                error_type=error_type
            ).inc()
    else:
        logger.bind(**log_ctx).info("Job completed successfully")

class WorkerSettings:
    """ARQ worker settings."""
    redis_settings = REDIS_SETTINGS
    job_timeout = JOB_TIMEOUT
    health_check_interval = HEALTH_CHECK_INTERVAL
    max_jobs = MAX_JOBS
    poll_delay = POLL_DELAY
    keep_result_forever = False
    keep_result = JOB_RESULT_TTL
    on_startup = startup
    on_shutdown = shutdown
    handle_signals = not ENABLE_HOT_RELOAD  # Disable signal handling in development for hot reload
    functions = [
        process_brief,
        serp_api_search,
        competitor_page_scrape,
        extract_keywords_from_snapshot,
        extract_headings_from_snapshot,
        analyze_competitor_content,
        tracked_page_scrape,
        analyze_page_snapshot,
        extract_keywords,
        calculate_competitor_usage_and_gap,
        get_related_keywords_semrush,
        get_google_autocomplete_suggestions,
        generate_keywords_from_seed,
        get_keyword_intents,
        get_keyword_embeddings,
        score_keywords,
        get_keyword_data_from_semrush,
        attach_missing_sections,
        fetch_page_performance,  # Add our new page performance task
        analyze_and_create_keyword_placements,  # Add keyword placement function with force parameter
        generate_tracked_page_ai_insights,  # Add our new tracked page AI insights task
        generate_performance_metrics_insights,  # Add our new performance metrics insights task
        generate_competitor_insights,  # Add our new competitor insights task
    ]
    
    # Custom job timeout handler
    @staticmethod
    def get_job_timeout(function_name: str) -> float:
        """Get the timeout for a specific job function."""
        from src.app.core.worker.utils import get_job_timeouts
        job_timeout, _ = get_job_timeouts(function_name)
        return job_timeout

# Configuration dictionary for direct usage (if needed)
CONFIG = {
    "functions": WorkerSettings.functions,
    "redis_settings": REDIS_SETTINGS,
    "on_startup": startup,
    "on_shutdown": shutdown,
    "on_job_start": on_job_start,
    "on_job_end": on_job_end,
    "handle_signals": True,
    "max_jobs": MAX_JOBS,
    "queue_read_limit": MAX_JOBS,
    "job_timeout": JOB_TIMEOUT,
    "keep_result": JOB_RESULT_TTL,
    "job_completion_wait": JOB_TIMEOUT // 2,
    "burst": False,
    "allow_abort_jobs": True,
    "poll_delay": POLL_DELAY,
    "health_check_interval": HEALTH_CHECK_INTERVAL,
    "health_check_key": 'arq:worker:default:health',
    "queue_name": 'arq:queue',
    "retry_jobs": True,
    "max_tries": 3,
    "log_results": True,
    "log_job_status": True,
    "keep_job_info": True,
    "max_burst_jobs": MAX_JOBS,
    "max_tries_for_job_ids": True,
    "watch_queue": True,
    "watch_path": './src' if ENABLE_HOT_RELOAD else None,
    "reload_worker": ENABLE_HOT_RELOAD,
    "job_lock_timeout": JOB_TIMEOUT,
    "force_unlock_on_timeout": True,
    "cleanup_interval": CLEANUP_INTERVAL
}
