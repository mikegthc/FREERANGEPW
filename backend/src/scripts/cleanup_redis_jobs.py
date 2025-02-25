#!/usr/bin/env python
"""Clean up stale Redis jobs and progress data."""
import asyncio
import os
import sys
from pathlib import Path
import argparse
import json
from datetime import datetime, timezone, timedelta
import re

# Add the project root to Python path
project_root = str(Path(__file__).parent.parent.parent)
sys.path.insert(0, project_root)

from arq.connections import RedisSettings, create_pool
from src.app.core.config import settings
from src.app.core.worker.progress import JobProgress

async def cleanup_specific_job(redis, job_id, dry_run=True):
    """
    Clean up a specific job ID from Redis.
    
    Args:
        redis: Redis client
        job_id: Job ID to clean up
        dry_run: If True, only print what would be deleted without actually deleting
    
    Returns:
        bool: True if any keys were deleted, False otherwise
    """
    deleted_something = False
    
    # Clean up job progress data
    progress_key = f"job:progress:{job_id}"
    if await redis.exists(progress_key):
        if not dry_run:
            await redis.delete(progress_key)
        print(f"{'Would delete' if dry_run else 'Deleted'} progress data: {progress_key}")
        deleted_something = True
    
    # Clean up ARQ job data
    job_key = f"arq:job:{job_id}"
    if await redis.exists(job_key):
        if not dry_run:
            await redis.delete(job_key)
        print(f"{'Would delete' if dry_run else 'Deleted'} job data: {job_key}")
        deleted_something = True
    
    # Clean up ARQ job result
    result_key = f"arq:result:{job_id}"
    if await redis.exists(result_key):
        if not dry_run:
            await redis.delete(result_key)
        print(f"{'Would delete' if dry_run else 'Deleted'} result data: {result_key}")
        deleted_something = True
    
    # Remove from queue if present
    queue_name = 'arq:queue'
    if await redis.zscore(queue_name, job_id) is not None:
        if not dry_run:
            await redis.zrem(queue_name, job_id)
        print(f"{'Would remove' if dry_run else 'Removed'} job from queue: {job_id}")
        deleted_something = True
    
    # Clean up task chain data if this is a brief-related job
    if 'brief' in job_id:
        # Try to extract brief ID using regex
        brief_id_match = re.search(r'brief_(\d+)', job_id)
        if brief_id_match:
            brief_id = brief_id_match.group(1)
            task_chain_key = f"brief:{brief_id}:task_chain"
            if await redis.exists(task_chain_key):
                if not dry_run:
                    await redis.delete(task_chain_key)
                print(f"{'Would delete' if dry_run else 'Deleted'} task chain data: {task_chain_key}")
                deleted_something = True
    
    return deleted_something

async def cleanup_redis_jobs(age_hours=24, dry_run=True, job_id=None, brief_id=None, pattern=None):
    """
    Clean up stale Redis jobs and progress data.
    
    Args:
        age_hours: Remove jobs older than this many hours
        dry_run: If True, only print what would be deleted without actually deleting
        job_id: If provided, only clean up this specific job ID
        brief_id: If provided, clean up all jobs related to this brief ID
        pattern: If provided, clean up all jobs matching this pattern
    """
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
        
        # Create JobProgress instance for cleaning up progress data
        progress = JobProgress(redis)
        
        # If specific job_id is provided, clean only that job
        if job_id:
            print(f"Cleaning up job with ID: {job_id}")
            if await cleanup_specific_job(redis, job_id, dry_run):
                print(f"Finished cleaning up job: {job_id}")
            else:
                print(f"No data found for job: {job_id}")
        
        # If brief_id is provided, clean all jobs related to this brief
        elif brief_id:
            print(f"Cleaning up all jobs related to brief {brief_id}")
            
            # First, check for the specific process_brief job
            process_job_id = f"process_brief_{brief_id}"
            await cleanup_specific_job(redis, process_job_id, dry_run)
            
            # Also clean up the task chain directly
            task_chain_key = f"brief:{brief_id}:task_chain"
            if await redis.exists(task_chain_key):
                if not dry_run:
                    await redis.delete(task_chain_key)
                print(f"{'Would delete' if dry_run else 'Deleted'} task chain data: {task_chain_key}")
            
            # Find all keys that might be related to this brief
            all_keys = await redis.keys("*")
            for key in all_keys:
                key_str = key.decode('utf-8') if isinstance(key, bytes) else key
                if brief_id in key_str:
                    if key_str.startswith("arq:job:") or key_str.startswith("arq:result:") or key_str.startswith("job:progress:"):
                        job_id_part = key_str.split(":")[-1]
                        if not job_id_part.isdigit():  # Avoid deleting numeric keys that just happen to contain the brief ID
                            await cleanup_specific_job(redis, job_id_part, dry_run)
            
            print(f"Finished cleaning up jobs for brief: {brief_id}")
            
        # If pattern is provided, clean all jobs matching this pattern
        elif pattern:
            print(f"Cleaning up all jobs matching pattern: {pattern}")
            
            # Find all keys that match the pattern
            all_keys = await redis.keys("*")
            for key in all_keys:
                key_str = key.decode('utf-8') if isinstance(key, bytes) else key
                if pattern in key_str:
                    if key_str.startswith("arq:job:") or key_str.startswith("arq:result:") or key_str.startswith("job:progress:"):
                        job_id_part = key_str.split(":")[-1]
                        await cleanup_specific_job(redis, job_id_part, dry_run)
            
            print(f"Finished cleaning up jobs matching pattern: {pattern}")
            
        # Otherwise, clean up all stale jobs
        else:
            cutoff_time = datetime.now(timezone.utc) - timedelta(hours=age_hours)
            print(f"Looking for jobs older than {cutoff_time.isoformat()}")
            
            # Find all job progress keys
            progress_keys = await redis.keys("job:progress:*")
            cleaned_progress = 0
            
            for key in progress_keys:
                key_str = key.decode('utf-8') if isinstance(key, bytes) else key
                job_id = key_str.split(":")[-1]
                
                # Check if the job is old enough to clean up
                data = await redis.get(key_str)
                if data:
                    try:
                        progress_data = json.loads(data)
                        updated_at = progress_data.get("updated_at")
                        if updated_at:
                            updated_time = datetime.fromisoformat(updated_at)
                            if updated_time < cutoff_time:
                                if await cleanup_specific_job(redis, job_id, dry_run):
                                    cleaned_progress += 1
                    except (json.JSONDecodeError, ValueError) as e:
                        print(f"Error parsing progress data for {key_str}: {str(e)}")
            
            print(f"{'Would clean' if dry_run else 'Cleaned'} {cleaned_progress} stale progress records")
            
            # Check for orphaned job data (no corresponding progress data)
            job_keys = await redis.keys("arq:job:*")
            cleaned_jobs = 0
            
            for key in job_keys:
                key_str = key.decode('utf-8') if isinstance(key, bytes) else key
                job_id = key_str.split(":")[-1]
                progress_key = f"job:progress:{job_id}"
                
                # If there's no progress data, consider it orphaned
                if not await redis.exists(progress_key):
                    if await cleanup_specific_job(redis, job_id, dry_run):
                        cleaned_jobs += 1
            
            print(f"{'Would clean' if dry_run else 'Cleaned'} {cleaned_jobs} orphaned job records")
        
        # Close Redis connection
        await redis.aclose()
        print("✅ Redis connection closed successfully")
        
    except Exception as e:
        print(f"❌ Failed to clean up Redis jobs: {str(e)}")
        raise

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Clean up stale Redis jobs and progress data")
    parser.add_argument("--age", type=int, default=24, help="Remove jobs older than this many hours (default: 24)")
    parser.add_argument("--job-id", type=str, help="Clean up a specific job ID")
    parser.add_argument("--brief-id", type=str, help="Clean up all jobs related to a specific brief ID")
    parser.add_argument("--pattern", type=str, help="Clean up all jobs matching this pattern")
    parser.add_argument("--execute", action="store_true", help="Actually perform the cleanup (default is dry run)")
    args = parser.parse_args()
    
    asyncio.run(cleanup_redis_jobs(age_hours=args.age, dry_run=not args.execute, job_id=args.job_id, brief_id=args.brief_id, pattern=args.pattern)) 