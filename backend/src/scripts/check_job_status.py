#!/usr/bin/env python
"""Check the status of a job by its ID."""
import asyncio
import os
import sys
from pathlib import Path
import argparse

# Add the project root to Python path
project_root = str(Path(__file__).parent.parent.parent)
sys.path.insert(0, project_root)

from arq.connections import RedisSettings, create_pool
from arq.jobs import Job
from src.app.core.config import settings

async def check_job_status(job_id: str):
    """Check the status of a job by its ID."""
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
        
        # Create Job instance
        job = Job(job_id=job_id, redis=redis)
        
        # Get job status
        status = await job.status()
        print(f"Job status: {status}")
        
        # Get job info
        info = await job.info()
        if info:
            print(f"Job info: {info}")
        else:
            print("No job info available")
        
        # Get job result info
        result_info = await job.result_info()
        if result_info:
            print(f"Job result info: {result_info}")
        else:
            print("No job result info available")
        
        # Close Redis connection
        await redis.aclose()
        print("✅ Redis connection closed successfully")
        
    except Exception as e:
        print(f"❌ Failed to check job status: {str(e)}")
        raise

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Check the status of a job by its ID")
    parser.add_argument("job_id", help="The ID of the job to check")
    args = parser.parse_args()
    
    asyncio.run(check_job_status(args.job_id)) 