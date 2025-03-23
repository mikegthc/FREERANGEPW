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
# Import constants from constants.py
from .constants import (
    JOB_TIMEOUT, HEALTH_CHECK_INTERVAL, MAX_JOBS, POLL_DELAY, CLEANUP_INTERVAL,
    JOB_RESULT_TTL, ENABLE_HOT_RELOAD, IS_PRODUCTION, MAX_RETRIES, RETRY_DELAY,
    HTTP_TIMEOUT, DB_TRANSACTION_TIMEOUT, WAIT_TIMEOUT, queue_name
)
# Import lifecycle functions
from .lifecycle import startup, shutdown, on_job_start, on_job_end, _close_service

# Import functions from their new locations
from src.app.core.worker.tasks.graph_orchestrator import process_brief_with_graph  # Graph-based orchestrator
from src.app.core.worker.tasks.serp_tasks import serp_api_search  # Internal function
from src.app.core.worker.tasks.competitor_tasks import (
    competitor_page_scrape,  # Internal function
    analyze_competitor_content,  # Analysis function
    generate_competitor_ai_insights,  # Competitor insights function
)
from src.app.core.worker.tasks.page_analysis_tasks import (
    extract_headings_from_snapshot,  # Heading extraction function
    analyze_page_snapshot,  # Page analysis function
)
from src.app.core.worker.tasks.tracked_page_tasks import (
    tracked_page_scrape,  # Tracked page scraping
    generate_tracked_page_ai_insights,  # Tracked page AI insights
)
from src.app.core.worker.tasks.brief_tasks import (
    attach_missing_sections,  # Section attachment function
)
from src.app.core.worker.tasks.keyword_tasks import (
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
from src.app.core.worker.tasks.performance_tasks import (
    fetch_page_performance,  # Page performance function
    generate_performance_metrics_insights,  # Performance metrics insights
)
from src.app.core.worker.tasks.insights_tasks import analyze_and_create_keyword_placements
from src.app.core.worker.tasks.content_analyzer_tasks import process_content_analysis_for_graph  # Content analysis function
from src.app.services.ai_service import AIService
from src.app.services.serp_service import SerpService
from src.app.services.firecrawl import FirecrawlService
from src.app.services.semrush_service import SemrushService
from src.app.core.redis_pool import get_arq_redis, close_redis_connections, get_redis_client_from_config
from src.app.core.worker.deadlock_detector import DeadlockDetector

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

# Lifecycle functions are now imported from lifecycle.py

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
        # Main orchestrator functions
        process_brief_with_graph,           # Graph-based orchestrator
        
        # Individual task functions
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
        fetch_page_performance,             # Page performance task
        analyze_and_create_keyword_placements,  # Keyword placement function
        generate_tracked_page_ai_insights,  # Tracked page AI insights task
        generate_performance_metrics_insights,  # Performance metrics insights task
        generate_competitor_ai_insights,    # Competitor insights task
        process_content_analysis_for_graph,  # Content analysis function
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

async def startup(ctx):
    """
    Startup function for ARQ worker.
    
    Args:
        ctx: ARQ worker context
    """
    logger.info("🚀 Starting ARQ worker")
    
    try:
        # Configure logging
        configure_logging()
        
        # Store Redis connection in context
        ctx['redis'] = await get_redis_client_from_config()
        
        # Initialize services as needed
        logger.info("Initializing services")
        
        # Create and start deadlock detector
        deadlock_detector = DeadlockDetector(ctx['redis'])
        await deadlock_detector.start_monitoring()
        logger.info("Deadlock detector started")
        
        # Log worker settings
        logger.info(f"ARQ worker settings: Job timeout={JOB_TIMEOUT}s, "
                   f"Max jobs={MAX_JOBS}, Poll delay={POLL_DELAY}s")
    except Exception as e:
        logger.error(f"Error during worker startup: {str(e)}")
        logger.exception("Startup exception details")
        raise
