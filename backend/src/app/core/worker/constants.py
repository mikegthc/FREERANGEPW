"""Constants used across the worker modules."""
import os

# Constants for job management
JOB_TIMEOUT = int(os.getenv('WORKER_JOB_TIMEOUT', '600'))  # 10 minutes default
HEALTH_CHECK_INTERVAL = int(os.getenv('WORKER_HEALTH_CHECK_INTERVAL', '30'))
MAX_JOBS = int(os.getenv('WORKER_MAX_JOBS', '10'))
POLL_DELAY = float(os.getenv('WORKER_POLL_DELAY', '3'))
CLEANUP_INTERVAL = int(os.getenv('WORKER_CLEANUP_INTERVAL', '60'))
# Increase job result retention time to ensure results are available for longer
JOB_RESULT_TTL = int(os.getenv('WORKER_JOB_RESULT_TTL', '600'))  # 10 minutes default
ENABLE_HOT_RELOAD = os.getenv('WORKER_RELOAD', '').lower() == 'true'
IS_PRODUCTION = os.getenv('ENVIRONMENT', '').lower() == 'production'

# Additional constants moved from functions.py
MAX_RETRIES = 3
RETRY_DELAY = 10  # seconds
HTTP_TIMEOUT = 30.0  # seconds
DB_TRANSACTION_TIMEOUT = 10.0  # seconds
WAIT_TIMEOUT = JOB_TIMEOUT // 2  # Half the job timeout for waiting on results
queue_name = 'arq:queue' 

# Keyword extraction constants
MAX_KEYWORDS = 50  # Maximum number of keywords to extract 