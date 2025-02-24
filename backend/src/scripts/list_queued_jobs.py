#!/usr/bin/env python
"""List all queued jobs."""
import asyncio
import os
import sys
from pathlib import Path

# Add the project root to Python path
project_root = str(Path(__file__).parent.parent.parent)
sys.path.insert(0, project_root)

from arq.connections import RedisSettings, create_pool
from src.app.core.config import settings

async def list_queued_jobs():
    """List all queued jobs."""
    print(f"Connecting to Redis at {settings.REDIS_QUEUE_HOST}:{settings.REDIS_QUEUE_PORT}")
    
    # Create Redis settings with improved connection handling
    redis_settings = RedisSettings(
        host=settings.REDIS_QUEUE_HOST,
        port=settings.REDIS_QUEUE_PORT,
        password=settings.REDIS_PASSWORD if hasattr(settings, 'REDIS_PASSWORD') and settings.REDIS_PASSWORD else None,
        conn_timeout=int(os.getenv('REDIS_CONN_TIMEOUT', '5')),
        conn_retries=int(os.getenv('REDIS_CONN_RETRIES', '10')),
        conn_retry_delay=int(os.getenv('REDIS_RETRY_DELAY', '1')),
        max_connections=int(os.getenv('REDIS_MAX_CONNECTIONS', '10')),
        retry_on_timeout=True
    )
    
    try:
        # Create Redis pool
        redis = await create_pool(redis_settings)
        print("✅ Successfully connected to Redis")
        
        # List all keys in Redis
        print("Redis keys:")
        keys = await redis.keys("*")
        for key in keys:
            print(f"  {key.decode('utf-8') if isinstance(key, bytes) else key}")
        
        # List queued jobs directly from the queue
        queue_name = 'arq:queue'
        queue_jobs = await redis.zrange(queue_name, 0, -1, withscores=True)
        
        if queue_jobs:
            print(f"\nFound {len(queue_jobs)} jobs in queue '{queue_name}':")
            for i, (job_id, score) in enumerate(queue_jobs, 1):
                job_id_str = job_id.decode('utf-8') if isinstance(job_id, bytes) else job_id
                print(f"Job {i}:")
                print(f"  ID: {job_id_str}")
                print(f"  Score: {score}")
                
                # Try to get job details
                try:
                    job_key = f"arq:job:{job_id_str}"
                    job_data = await redis.get(job_key)
                    if job_data:
                        print(f"  Data available: Yes")
                    else:
                        print(f"  Data available: No")
                except Exception as e:
                    print(f"  Error getting job details: {str(e)}")
                
                print()
        else:
            print(f"\nNo jobs found in queue '{queue_name}'")
        
        # Close Redis connection
        await redis.aclose()
        print("✅ Redis connection closed successfully")
        
    except Exception as e:
        print(f"❌ Failed to list queued jobs: {str(e)}")
        raise

if __name__ == "__main__":
    asyncio.run(list_queued_jobs()) 