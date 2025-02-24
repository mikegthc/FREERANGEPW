#!/usr/bin/env python
"""Enqueue a test job to process a brief."""
import asyncio
import os
import sys
from pathlib import Path

# Add the project root to Python path
project_root = str(Path(__file__).parent.parent.parent)
sys.path.insert(0, project_root)

from arq.connections import RedisSettings, create_pool
from src.app.core.config import settings

async def enqueue_test_job():
    """Enqueue a test job to process a brief."""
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
        
        # Enqueue a job to process brief with ID 21
        brief_id = 21
        job = await redis.enqueue_job('process_brief', brief_id)
        
        if job:
            print(f"✅ Successfully enqueued job to process brief {brief_id} with job ID: {job.job_id}")
        else:
            print(f"❌ Failed to enqueue job to process brief {brief_id}")
        
        # Close Redis connection
        await redis.aclose()
        print("✅ Redis connection closed successfully")
        
    except Exception as e:
        print(f"❌ Failed to enqueue job: {str(e)}")
        raise

if __name__ == "__main__":
    asyncio.run(enqueue_test_job()) 