import sys
from pathlib import Path
from arq.connections import RedisSettings

# Add the project root to Python path
project_root = str(Path(__file__).parent.parent.parent.parent.parent)
sys.path.insert(0, project_root)

from src.app.core.config import settings
from src.app.core.worker.functions import (
    process_brief,  # Main orchestrator function
    serp_api_search,  # Internal function
    competitor_page_scrape,  # Internal function
    startup,
    shutdown
)

REDIS_QUEUE_HOST = settings.REDIS_QUEUE_HOST
REDIS_QUEUE_PORT = settings.REDIS_QUEUE_PORT


class WorkerSettings:
    """ARQ Worker settings with function registration."""
    functions = [
        process_brief,  # Main public function
        serp_api_search,  # Internal function used by process_brief
        competitor_page_scrape,  # Internal function used by process_brief
    ]
    redis_settings = RedisSettings(host=REDIS_QUEUE_HOST, port=REDIS_QUEUE_PORT)
    on_startup = startup
    on_shutdown = shutdown
    handle_signals = False

# If you are using a settings dictionary for ARQ, ensure it includes:
CONFIG = {
    "functions": [
        process_brief,  # Main public function
        serp_api_search,  # Internal function used by process_brief
        competitor_page_scrape,  # Internal function used by process_brief
    ],
    "redis_settings": RedisSettings(host=REDIS_QUEUE_HOST, port=REDIS_QUEUE_PORT),
    "on_startup": startup,
    "on_shutdown": shutdown,
    "handle_signals": False
}
