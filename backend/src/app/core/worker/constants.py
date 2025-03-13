"""Constants used across the worker modules."""
from app.core.config import settings

# Constants for job management
JOB_TIMEOUT = settings.WORKER_JOB_TIMEOUT
HEALTH_CHECK_INTERVAL = settings.WORKER_HEALTH_CHECK_INTERVAL
MAX_JOBS = settings.WORKER_MAX_JOBS
POLL_DELAY = settings.WORKER_POLL_DELAY
CLEANUP_INTERVAL = settings.WORKER_CLEANUP_INTERVAL
# Increase job result retention time to ensure results are available for longer
JOB_RESULT_TTL = settings.WORKER_JOB_RESULT_TTL
ENABLE_HOT_RELOAD = settings.WORKER_RELOAD
IS_PRODUCTION = settings.ENVIRONMENT.lower() == 'production'

# Additional constants moved from functions.py
MAX_RETRIES = settings.WORKER_MAX_RETRIES
RETRY_DELAY = settings.WORKER_RETRY_DELAY
HTTP_TIMEOUT = settings.WORKER_HTTP_TIMEOUT
DB_TRANSACTION_TIMEOUT = settings.WORKER_DB_TRANSACTION_TIMEOUT
WAIT_TIMEOUT = JOB_TIMEOUT // 2  # Half the job timeout for waiting on results
queue_name = settings.WORKER_QUEUE_NAME

# Keyword extraction constants
MAX_KEYWORDS = settings.WORKER_MAX_KEYWORDS