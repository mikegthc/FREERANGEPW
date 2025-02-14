# ARQ Worker Infrastructure

## Overview

Our ARQ worker setup is designed to handle 10-20 SEO managers triggering SERP searches and competitor crawls in parallel. The system is built with concurrency controls, proper error handling, and scalability in mind.

## Worker Configuration

### Core Settings
```python
# Concurrency and timeout settings
max_jobs: int = 20  # Maximum concurrent tasks per worker
job_timeout: int = 300  # 5 minutes max per task
keep_result: int = 3600  # 1 hour result retention in Redis

# Queue management
poll_delay: float = 0.5  # Poll frequency in seconds
health_check_interval: int = 30  # Health check frequency
```

### Network & Database Timeouts
```python
HTTP_TIMEOUT = 30.0  # seconds
DB_TRANSACTION_TIMEOUT = 10.0  # seconds
```

## Deployment Options

### 1. Docker Compose Setup
```yaml
version: '3.8'

services:
  worker1:
    build:
      context: ./backend
      dockerfile: Dockerfile
    environment:
      - WORKER_ID=1
      - REDIS_QUEUE_HOST=redis
      - POSTGRES_HOST=db
      # Add other environment variables as needed
    command: python src/scripts/run_worker.py
    depends_on:
      - redis
      - db

  worker2:
    # Same as worker1 but with WORKER_ID=2
    <<: *worker-template
    environment:
      - WORKER_ID=2
      # ... other env vars

  worker3:
    # Same as worker1 but with WORKER_ID=3
    <<: *worker-template
    environment:
      - WORKER_ID=3
      # ... other env vars

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data
    command: redis-server --appendonly yes

  db:
    image: postgres:15-alpine
    environment:
      - POSTGRES_USER=your_user
      - POSTGRES_PASSWORD=your_password
      - POSTGRES_DB=your_db
    volumes:
      - postgres_data:/var/lib/postgresql/data

volumes:
  redis_data:
  postgres_data:
```

### 2. Supervisor Configuration
```ini
[program:arq_worker]
process_name=arq_worker_%(process_num)s
numprocs=3
command=python src/scripts/run_worker.py
directory=/path/to/backend
environment=
    WORKER_ID=%(process_num)s,
    REDIS_QUEUE_HOST=localhost,
    POSTGRES_HOST=localhost
user=www-data
autostart=true
autorestart=true
stopasgroup=true
killasgroup=true
redirect_stderr=true
stdout_logfile=/var/log/arq_worker_%(process_num)s.log
```

## Monitoring & Health Checks

### Health Check Endpoints
The worker reports its health status to Redis every 30 seconds with these metrics:
- `j_complete`: Completed jobs
- `j_failed`: Failed jobs
- `j_ongoing`: Currently running jobs
- Queue lengths for each priority queue

### Monitoring Alerts
Set up alerts for:
1. Queue length > 1000 tasks
2. Worker process CPU > 80%
3. Worker memory usage > 1GB
4. Redis memory usage > 80%
5. Failed jobs > 10% of total

## Scaling Guidelines

### When to Scale
1. Queue length consistently growing
2. Average job wait time > 30 seconds
3. CPU usage consistently > 70%

### How to Scale
1. **Horizontal Scaling**: Add more worker containers/processes
   - Each worker handles max 20 concurrent tasks
   - For 100 parallel tasks, run 5+ workers

2. **Vertical Scaling**: Increase resources if needed
   - CPU: 2-4 cores per worker
   - Memory: 1-2GB per worker
   - Network: Ensure good bandwidth for SERP/crawling

## Error Handling & Recovery

### Retry Strategy
```python
MAX_RETRIES = 3
RETRY_DELAY = 10  # seconds
```

- Network errors: Automatic retry with backoff
- Database errors: Retry with transaction rollback
- Quota errors: No retry, immediate failure
- Scraping errors: Continue with other pages

### Transaction Management
- Keep transactions short
- No external calls inside transactions
- Use proper isolation levels (READ COMMITTED)

## Performance Optimizations

1. **Connection Pooling**
```python
limits = httpx.Limits(
    max_keepalive_connections=5,
    max_connections=10
)
```

2. **Database Indexes**
```sql
CREATE INDEX ON competitor_pages (url);
CREATE INDEX ON serp_entries (serp_query_id);
CREATE INDEX ON competitor_snapshots (competitor_page_id, scraped_at);
```

3. **Caching**
- 3-month cache for competitor snapshots
- Redis result caching for 1 hour

## Development Setup

### Local Development
```bash
# Start dependencies
docker-compose up redis db

# Run worker with auto-reload
WORKER_ID=1 python src/scripts/run_worker.py
```

### Testing
```bash
# Run the happy path test
python src/scripts/test_happy_path_business.py

# Run with specific worker
WORKER_ID=test python src/scripts/test_happy_path_business.py
``` 