import sys
from pathlib import Path
from arq.connections import RedisSettings
from typing import Optional, Dict, Any
import logging
import asyncio
from concurrent.futures import ProcessPoolExecutor

# Add the project root to Python path
project_root = str(Path(__file__).parent.parent.parent.parent.parent)
sys.path.insert(0, project_root)

from src.app.core.config import settings
from src.app.core.worker.functions import (
    process_brief,  # Main orchestrator function
    serp_api_search,  # Internal function
    competitor_page_scrape,  # Internal function
)

REDIS_QUEUE_HOST = settings.REDIS_QUEUE_HOST
REDIS_QUEUE_PORT = settings.REDIS_QUEUE_PORT

logger = logging.getLogger(__name__)

async def startup(ctx: Dict[str, Any]) -> None:
    """Initialize worker context with shared resources."""
    logger.info("Initializing worker resources...")
    
    # Create a process pool for CPU-bound tasks
    ctx['process_pool'] = ProcessPoolExecutor()
    
    # Create shared httpx client for HTTP calls
    from httpx import AsyncClient, Timeout, Limits
    timeout = Timeout(timeout=30.0)  # 30 seconds timeout
    limits = Limits(max_keepalive_connections=5, max_connections=10)
    ctx['http_client'] = AsyncClient(timeout=timeout, limits=limits)
    
    # Store logger in context
    ctx['logger'] = logger
    
    logger.info("Worker resources initialized successfully")

async def shutdown(ctx: Dict[str, Any]) -> None:
    """Clean up worker resources."""
    logger.info("Cleaning up worker resources...")
    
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
    ]
    
    # Concurrency and timeout settings
    max_jobs: int = 20  # Maximum concurrent tasks
    queue_read_limit: int = 40  # 2 * max_jobs for balanced queue reading
    job_timeout: int = 300  # 5 minutes max per task
    keep_result: int = 3600  # 1 hour result retention
    job_completion_wait: int = 30  # 30 seconds to let tasks finish on shutdown
    
    # Queue management
    burst: bool = False  # Keep worker running continuously
    allow_abort_jobs: bool = True  # Enable force-stopping of tasks
    poll_delay: float = 0.5  # Poll frequency in seconds
    
    # Redis connection settings with optional password
    redis_settings = RedisSettings(
        host=REDIS_QUEUE_HOST,
        port=REDIS_QUEUE_PORT,
        password=settings.REDIS_QUEUE_PASSWORD if hasattr(settings, 'REDIS_QUEUE_PASSWORD') else None,
        database=0
    )
    
    # Lifecycle hooks
    on_startup = startup
    on_shutdown = shutdown
    handle_signals = True  # Let ARQ handle signals
    
    # Health check settings
    health_check_interval: int = 30  # Check worker health every 30 seconds
    health_check_key: str = 'arq:worker:health'
    
    # Queue settings
    queue_name = 'arq:queue'
    
    # Job retry settings
    retry_jobs = True  # Enable job retries
    max_tries = 3  # Maximum number of retries per job
    
    # Logging settings
    log_results = True  # Log job results

# Configuration dictionary for direct usage
CONFIG: Dict[str, Any] = {
    "functions": [
        process_brief,
        serp_api_search,
        competitor_page_scrape,
    ],
    "redis_settings": RedisSettings(
        host=REDIS_QUEUE_HOST,
        port=REDIS_QUEUE_PORT,
        password=settings.REDIS_QUEUE_PASSWORD if hasattr(settings, 'REDIS_QUEUE_PASSWORD') else None,
        database=0
    ),
    "on_startup": startup,
    "on_shutdown": shutdown,
    "handle_signals": True,
    "max_jobs": 20,
    "queue_read_limit": 40,
    "job_timeout": 300,
    "keep_result": 3600,
    "job_completion_wait": 30,
    "burst": False,
    "allow_abort_jobs": True,
    "poll_delay": 0.5,
    "health_check_interval": 30,
    "health_check_key": 'arq:worker:health',
    "queue_name": 'arq:queue',
    "retry_jobs": True,
    "max_tries": 3,
    "log_results": True,
    "job_serializer": None,
    "job_deserializer": None,
    "ctx": {},
}
