# ARQ Implementation Guide

## Overview
Our ARQ implementation provides a highly parallel, non-blocking task processing system for handling resource-intensive operations like SERP analysis and content scraping. This document details the technical implementation and best practices.

## Architecture

### 1. Worker Setup
```python
# core/worker/settings.py
from arq.connections import RedisSettings
from src.app.core.config import settings

REDIS_SETTINGS = RedisSettings(
    host=settings.REDIS_HOST,
    port=settings.REDIS_PORT,
    database=settings.REDIS_DB
)

class WorkerSettings:
    redis_settings = REDIS_SETTINGS
    max_jobs = 100
    job_timeout = 300
    keep_result = 24 * 60 * 60
    health_check_interval = 30
    on_startup = startup
    on_shutdown = shutdown
    functions = [
        process_brief,
        scrape_competitor_page,
        analyze_serp_results
    ]
```

### 2. Task Implementation
```python
# core/worker/functions.py
from typing import Optional
import asyncio
from httpx import AsyncClient, Limits, Timeout

async def process_brief(ctx, brief_id: int) -> dict:
    """
    Process a brief in parallel, handling SERP analysis and content scraping.
    
    Features:
    - Concurrent SERP API calls
    - Parallel content scraping
    - Automatic error recovery
    """
    # Connection pooling for HTTP requests
    timeout = Timeout(connect=30, read=30, write=30, pool=30)
    limits = Limits(max_keepalive_connections=5, max_connections=10)
    
    async with AsyncClient(timeout=timeout, limits=limits) as client:
        # 1. SERP Analysis
        serp_results = await analyze_serp(client, brief_id)
        
        # 2. Parallel Content Scraping
        scraping_tasks = []
        for result in serp_results:
            task = asyncio.create_task(
                scrape_competitor_page(client, result['url'])
            )
            scraping_tasks.append(task)
        
        # Wait for all scraping tasks to complete
        snapshots = await asyncio.gather(*scraping_tasks, return_exceptions=True)
        
        return {
            'brief_id': brief_id,
            'serp_results': len(serp_results),
            'snapshots': len([s for s in snapshots if not isinstance(s, Exception)])
        }
```

### 3. Parallel Processing Strategies

#### Connection Pooling
- **HTTP Connections**: Using `httpx` with connection pooling
- **Database Connections**: SQLAlchemy async session management
- **Redis Connections**: ARQ's built-in connection pooling

#### Task Parallelization
```python
async def parallel_scrape(urls: List[str]) -> List[dict]:
    """
    Scrape multiple URLs in parallel with rate limiting.
    """
    semaphore = asyncio.Semaphore(10)  # Limit concurrent requests
    
    async def scrape_with_limit(url: str) -> dict:
        async with semaphore:
            return await scrape_competitor_page(url)
    
    tasks = [
        asyncio.create_task(scrape_with_limit(url))
        for url in urls
    ]
    
    return await asyncio.gather(*tasks, return_exceptions=True)
```

### 4. Error Handling & Recovery

#### Retry Logic
```python
from tenacity import retry, stop_after_attempt, wait_exponential

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=4, max=10)
)
async def resilient_scrape(url: str) -> dict:
    """
    Scrape with automatic retries and exponential backoff.
    """
    async with AsyncClient() as client:
        response = await client.get(url)
        return {'url': url, 'content': response.text}
```

### 5. Monitoring & Metrics

#### Health Checks
```python
async def health_check_worker():
    """
    Monitor worker health and task queue status.
    """
    while True:
        queue_size = await ctx['redis'].llen('arq:queue')
        processing = await ctx['redis'].scard('arq:job:processing')
        
        if queue_size > 1000 or processing > 100:
            logger.warning(f"High load - Queue: {queue_size}, Processing: {processing}")
        
        await asyncio.sleep(30)
```

## Best Practices

1. **Resource Management**
   - Always use connection pooling
   - Implement proper cleanup in `on_shutdown`
   - Monitor memory usage

2. **Error Handling**
   - Implement retries with backoff
   - Log all errors with context
   - Use transaction rollback

3. **Performance Optimization**
   - Batch database operations
   - Use appropriate pool sizes
   - Monitor queue lengths

4. **Monitoring**
   - Track task completion rates
   - Monitor processing times
   - Set up alerts for failures

## Example Usage

```python
# Enqueue a task
job = await ctx['redis'].enqueue_job(
    'process_brief',
    brief_id,
    _queue_name='high_priority'
)

# Monitor progress
while True:
    status = await job.status()
    if status.is_complete():
        result = await job.result()
        break
    await asyncio.sleep(1)
``` 