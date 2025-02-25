#!/usr/bin/env python
"""Test Redis connection with improved settings."""
import asyncio
import os
import sys
from pathlib import Path

# Add the project root to Python path
project_root = str(Path(__file__).parent.parent.parent)
sys.path.insert(0, project_root)

from arq.connections import RedisSettings, create_pool
from src.app.core.config import settings

async def test_redis_connection():
    """Test Redis connection with improved settings."""
    print(f"Testing Redis connection to {settings.REDIS_QUEUE_HOST}:{settings.REDIS_QUEUE_PORT}")
    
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
        
        # Test basic Redis operations
        await redis.set('test_key', 'test_value')
        value = await redis.get('test_key')
        print(f"✅ Redis GET/SET test successful: {value}")
        
        # Test job enqueuing
        job = await redis.enqueue_job('test_job', _job_id='test_job_id')
        if job:
            print(f"✅ Successfully enqueued test job with ID: {job.job_id}")
        else:
            print("❌ Failed to enqueue test job")
        
        # Clean up
        await redis.delete('test_key')
        await redis.delete('arq:job:test_job_id')
        await redis.aclose()
        print("✅ Redis connection closed successfully")
        
    except Exception as e:
        print(f"❌ Redis connection test failed: {str(e)}")
        raise

if __name__ == "__main__":
    asyncio.run(test_redis_connection()) 