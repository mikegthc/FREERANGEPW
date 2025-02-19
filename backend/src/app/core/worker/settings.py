"""ARQ worker settings and initialization."""
import sys
from pathlib import Path
from arq.connections import RedisSettings
from typing import Optional, Dict, Any
import logging
import asyncio
from concurrent.futures import ProcessPoolExecutor
import httpx

# Add the project root to Python path
project_root = str(Path(__file__).parent.parent.parent.parent.parent)
sys.path.insert(0, project_root)

from src.app.core.config import settings
from src.app.core.worker.functions import (
    process_brief,  # Main orchestrator function
    serp_api_search,  # Internal function
    competitor_page_scrape,  # Internal function
    extract_keywords_from_snapshot,  # Keyword extraction function
    extract_headings_from_snapshot,  # Heading extraction function
    analyze_competitor_content,  # Add the new function
)
from src.app.services.ai_service import AIService
from src.app.services.serp_service import SerpService

REDIS_QUEUE_HOST = settings.REDIS_QUEUE_HOST
REDIS_QUEUE_PORT = settings.REDIS_QUEUE_PORT

# Set up logging to file
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)  # Set to DEBUG for more verbose logging

# Create handlers
file_handler = logging.FileHandler('logs/worker.log')
file_handler.setLevel(logging.DEBUG)
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.DEBUG)

# Create formatters and add it to handlers
log_format = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
file_handler.setFormatter(logging.Formatter(log_format))
console_handler.setFormatter(logging.Formatter(log_format))

# Add handlers to the logger
logger.addHandler(file_handler)
logger.addHandler(console_handler)

async def startup(ctx: Dict[str, Any]) -> None:
    """Initialize worker context with shared resources."""
    logger.info("Initializing worker resources...")
    
    # Create a process pool for CPU-bound tasks
    ctx['process_pool'] = ProcessPoolExecutor()
    
    # Create shared httpx client for HTTP calls with optimized settings
    timeout = httpx.Timeout(connect=30.0, read=30.0, write=30.0, pool=30.0)
    limits = httpx.Limits(max_keepalive_connections=5, max_connections=10)
    ctx['http_client'] = httpx.AsyncClient(timeout=timeout, limits=limits)
    
    # Initialize services with worker context
    ctx['ai_service'] = AIService(worker_ctx=ctx)
    ctx['serp_service'] = SerpService(worker_ctx=ctx)
    
    # Store logger in context
    ctx['logger'] = logger
    
    logger.info("Worker resources initialized successfully")

async def shutdown(ctx: Dict[str, Any]) -> None:
    """Clean up worker resources."""
    logger.info("Cleaning up worker resources...")
    
    # Close services
    if 'ai_service' in ctx:
        await ctx['ai_service'].close()
    if 'serp_service' in ctx:
        await ctx['serp_service'].close()
    
    # Close HTTP client
    if 'http_client' in ctx:
        await ctx['http_client'].aclose()
    
    # Shutdown process pool
    if 'process_pool' in ctx:
        ctx['process_pool'].shutdown(wait=True)
    
    logger.info("Worker cleanup complete")

class WorkerSettings:
    """ARQ Worker settings with optimized concurrency and timeout controls."""
    
    functions = [
        process_brief,  # Main public function
        serp_api_search,  # Internal function used by process_brief
        competitor_page_scrape,  # Internal function used by process_brief
        extract_keywords_from_snapshot,  # Keyword extraction function
        extract_headings_from_snapshot,  # Heading extraction function
        analyze_competitor_content,  # Add the new function
    ]
    
    # Redis connection settings with optional password
    redis_settings = RedisSettings(
        host=REDIS_QUEUE_HOST,
        port=REDIS_QUEUE_PORT,
        password=settings.REDIS_QUEUE_PASSWORD if hasattr(settings, 'REDIS_QUEUE_PASSWORD') else None,
        database=0  # Use database 0 for job queue
    )
    
    # Lifecycle hooks
    on_startup = startup
    on_shutdown = shutdown
    
    # Worker settings (optimized for concurrent processing)
    max_jobs = 5  # Reduced to prevent overload
    job_timeout = 600  # Increased to 10 minutes for long-running jobs
    keep_result = 600  # Keep results for 10 minutes
    poll_delay = 1.0  # Increased poll delay to reduce Redis load
    max_tries = 3  # Retry failed jobs up to 3 times
    
    # Health check settings
    health_check_interval = 30
    health_check_key = 'arq:worker:default:health'
    
    # Queue settings
    queue_name = 'default'
    
    # Logging settings
    log_results = True
    
    # Performance settings
    watch_path = './src'
    reload_worker = True  # Enable auto-reload for development
    
    # Additional settings for better job handling
    allow_abort_jobs = True
    retry_jobs = True
    keep_job_info = True
    queue_read_limit = 5  # Reduced to prevent overload
    job_completion_wait = 120  # Increased wait time to 2 minutes
    handle_signals = True
    max_burst_jobs = 10  # Reduced to prevent overload
    max_tries_for_job_ids = True
    watch_queue = True
    
    # Job locking settings
    job_lock_timeout = 600  # Lock expires after 10 minutes
    force_unlock_on_timeout = True  # Force unlock jobs that exceed timeout
    cleanup_interval = 60  # Run cleanup every minute

# Configuration dictionary for direct usage
CONFIG: Dict[str, Any] = {
    "functions": [
        process_brief,
        serp_api_search,
        competitor_page_scrape,
        extract_keywords_from_snapshot,
        extract_headings_from_snapshot,
        analyze_competitor_content,  # Add to worker functions
    ],
    "redis_settings": RedisSettings(
        host=REDIS_QUEUE_HOST,
        port=REDIS_QUEUE_PORT,
        password=settings.REDIS_QUEUE_PASSWORD if hasattr(settings, 'REDIS_QUEUE_PASSWORD') else None
    ),
    "on_startup": startup,
    "on_shutdown": shutdown,
    "handle_signals": True,
    "max_jobs": 5,
    "queue_read_limit": 5,
    "job_timeout": 600,
    "keep_result": 600,
    "job_completion_wait": 120,
    "burst": False,
    "allow_abort_jobs": True,
    "poll_delay": 1.0,
    "health_check_interval": 30,
    "health_check_key": 'arq:worker:default:health',
    "queue_name": 'default',
    "retry_jobs": True,
    "max_tries": 3,
    "log_results": True,
    "log_job_status": True,
    "keep_job_info": True,
    "max_burst_jobs": 10,
    "max_tries_for_job_ids": True,
    "watch_queue": True,
    "watch_path": './src',
    "reload_worker": False,
    "job_lock_timeout": 600,
    "force_unlock_on_timeout": True,
    "cleanup_interval": 60
}
