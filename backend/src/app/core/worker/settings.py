import sys
from pathlib import Path
from arq.connections import RedisSettings

# Add the project root to Python path
project_root = str(Path(__file__).parent.parent.parent.parent.parent)
sys.path.insert(0, project_root)

from src.app.core.config import settings
from src.app.core.worker.functions import sample_background_task, serp_api_search, startup, shutdown

REDIS_QUEUE_HOST = settings.REDIS_QUEUE_HOST
REDIS_QUEUE_PORT = settings.REDIS_QUEUE_PORT


class WorkerSettings:
    functions = [
        serp_api_search,
        sample_background_task
    ]
    redis_settings = RedisSettings(host=REDIS_QUEUE_HOST, port=REDIS_QUEUE_PORT)
    on_startup = startup
    on_shutdown = shutdown
    handle_signals = False

# Add the serp_api_search function to the list of ARQ tasks to register
arq_worker_functions = [
    serp_api_search,
    # ... any other worker functions ...
]

# If you are using a settings dictionary for ARQ, ensure it includes:
CONFIG = {
    "functions": arq_worker_functions,
    # ... other ARQ settings ...
}
