"""
Script to test the graph-based orchestrator.

This script enqueues a job to process a brief using the graph-based orchestrator
and monitors its progress.
"""

import asyncio
import sys
import json
from datetime import datetime, UTC
from loguru import logger

from arq.connections import RedisSettings, create_pool
from sqlalchemy import select

from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.core.worker.constants import queue_name
from src.app.models.seo import Brief

async def main():
    """Run the test script."""
    # Check if brief ID was provided
    if len(sys.argv) < 2:
        print("Usage: python -m src.scripts.test_graph_orchestrator <brief_id>")
        return
    
    try:
        brief_id = int(sys.argv[1])
    except ValueError:
        print(f"Invalid brief ID: {sys.argv[1]}")
        return
    
    # Connect to Redis
    redis_settings = RedisSettings(
        host=settings.REDIS_QUEUE_HOST,
        port=settings.REDIS_QUEUE_PORT,
        password=settings.REDIS_PASSWORD if hasattr(settings, 'REDIS_PASSWORD') and settings.REDIS_PASSWORD else None,
        database=settings.REDIS_DB,
    )
    redis = await create_pool(redis_settings)
    
    # Check if brief exists
    async with async_session() as session:
        brief = await session.get(Brief, brief_id)
        if not brief:
            print(f"Brief {brief_id} not found")
            await redis.aclose()  # Use aclose() instead of close()
            return
        
        print(f"Found brief: {brief.id} - {brief.focus_keyword}")
        
        # Update brief status to pending
        brief.status = "pending"
        brief.brief_metadata = {
            **(brief.brief_metadata or {}),
            "test_started_at": datetime.now(UTC).isoformat()
        }
        await session.commit()
    
    # Enqueue job
    job_id = f"test_graph_brief_{brief_id}_{int(datetime.now(UTC).timestamp())}"
    job = await redis.enqueue_job(
        "process_brief_with_graph",
        brief_id,
        _queue_name=queue_name,
        _job_id=job_id
    )
    
    if job is None:
        print(f"Job for brief {brief_id} already in queue")
        await redis.aclose()  # Use aclose() instead of close()
        return
    
    print(f"Enqueued job {job_id} for brief {brief_id}")
    print("Monitoring job progress...")
    
    # Monitor job progress
    try:
        while True:
            # Check if job result exists
            result_key = f"arq:result:{job_id}"
            result_exists = await redis.exists(result_key)
            
            if result_exists:
                # Get job result
                result_type = await redis.type(result_key)
                
                if result_type == b"hash":
                    # Result is stored as a hash
                    result_data = await redis.hgetall(result_key)
                    
                    if result_data:
                        success = result_data.get(b"success", b"0").decode("utf-8") == "1"
                        result = result_data.get(b"result", b"").decode("utf-8")
                        
                        if success:
                            print(f"Job completed successfully: {result}")
                        else:
                            print(f"Job failed: {result}")
                    else:
                        print("No result data found")
                    
                    break
                else:
                    # Result is stored in another format
                    print(f"Result exists but is not a hash (type: {result_type.decode('utf-8')})")
                    # Try to get the result directly
                    try:
                        result = await redis.get(result_key)
                        if result:
                            print(f"Job result: {result.decode('utf-8')}")
                        else:
                            print("No result data found")
                    except Exception as e:
                        print(f"Error getting result: {str(e)}")
                    break
            
            # Check if job is in queue
            queue_key = f"{queue_name}:{job_id}"
            in_queue = await redis.exists(queue_key)
            
            if not in_queue and not result_exists:
                # Check if job is being processed
                job_key = f"arq:job:{job_id}"
                job_exists = await redis.exists(job_key)
                
                if not job_exists:
                    print("Job not found in queue or results")
                    break
            
            # Check progress
            progress_key = f"job_progress:{job_id}"
            progress_exists = await redis.exists(progress_key)
            
            if progress_exists:
                progress_type = await redis.type(progress_key)
                
                if progress_type == b"hash":
                    progress_data = await redis.hgetall(progress_key)
                    
                    if progress_data:
                        step = progress_data.get(b"step", b"").decode("utf-8")
                        progress_status = progress_data.get(b"status", b"").decode("utf-8")
                        message = progress_data.get(b"message", b"").decode("utf-8")
                        details_raw = progress_data.get(b"details", b"{}")
                        
                        try:
                            details = json.loads(details_raw.decode("utf-8"))
                            print(f"Progress: {step} - {progress_status}")
                            print(f"Message: {message}")
                            print(f"Details: {details}")
                        except json.JSONDecodeError:
                            print(f"Progress: {step} - {progress_status}")
                            print(f"Message: {message}")
                            print(f"Details (raw): {details_raw.decode('utf-8')}")
            
            # Check task graph status
            task_graph_key = f"task_graph:brief_{brief_id}"
            task_graph_exists = await redis.exists(task_graph_key)
            
            if task_graph_exists:
                task_graph_type = await redis.type(task_graph_key)
                
                if task_graph_type == b"hash":
                    task_graph_data = await redis.hgetall(task_graph_key)
                    
                    if task_graph_data:
                        status = task_graph_data.get(b"status", b"").decode("utf-8")
                        start_time = task_graph_data.get(b"start_time", b"").decode("utf-8")
                        task_count = task_graph_data.get(b"task_count", b"0").decode("utf-8")
                        
                        print(f"Task Graph: status={status}, tasks={task_count}, started={start_time}")
                        
                        # Get ready tasks
                        ready_tasks_key = f"{task_graph_key}:ready_tasks"
                        ready_tasks_exists = await redis.exists(ready_tasks_key)
                        
                        if ready_tasks_exists:
                            ready_tasks = await redis.smembers(ready_tasks_key)
                            if ready_tasks:
                                print(f"Ready tasks: {[t.decode('utf-8') for t in ready_tasks]}")
            
            # Wait before checking again
            await asyncio.sleep(5)
    
    except KeyboardInterrupt:
        print("Monitoring interrupted")
    
    finally:
        # Close Redis connection
        await redis.aclose()  # Use aclose() instead of close()
        
        # Check final brief status
        async with async_session() as session:
            brief = await session.get(Brief, brief_id)
            if brief:
                print(f"Final brief status: {brief.status}")
                if brief.brief_metadata:
                    print(f"Metadata: {brief.brief_metadata}")

if __name__ == "__main__":
    asyncio.run(main())