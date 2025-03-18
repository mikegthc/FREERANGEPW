from fastapi import APIRouter, Depends
from src.app.core.deps import get_current_user
from src.app.core.redis_pool import get_redis_client_from_config
from src.app.models.seo import Brief
from src.app.core.worker.db import get_db_session
from src.app.core.config import settings
from datetime import datetime, UTC, timedelta
import json

# Create router for monitoring endpoints
router = APIRouter()

@router.get("/tasks/active")
async def get_active_tasks(current_user = Depends(get_current_user)):
    """Get currently active tasks"""
    redis = await get_redis_client_from_config()
    try:
        # Get all task chains
        task_keys = await redis.keys("brief:*:task_chain")
        
        active_tasks = []
        for key in task_keys:
            brief_id = key.decode("utf-8").split(":")[1]
            
            # Get task chain data
            data = await redis.hgetall(key)
            
            # Parse relevant fields
            current_task = data.get(b"current_task", b"unknown").decode("utf-8")
            started_at = data.get(b"started_at", b"unknown").decode("utf-8")
            
            # Get tasks progress
            tasks_data = data.get(b"tasks", b"{}")
            tasks = json.loads(tasks_data.decode("utf-8"))
            
            # Calculate progress
            completed = sum(1 for task in tasks.values() if isinstance(task, dict) and task.get("completed", False))
            total = len(tasks)
            progress = (completed / total) * 100 if total > 0 else 0
            
            active_tasks.append({
                "brief_id": brief_id,
                "current_task": current_task,
                "started_at": started_at,
                "progress": progress,
                "completed_tasks": completed,
                "total_tasks": total
            })
        
        return active_tasks
    finally:
        # Ensure Redis connection is closed properly
        await redis.close()

@router.get("/tasks/stuck")
async def get_stuck_tasks(current_user = Depends(get_current_user)):
    """Get potentially stuck tasks"""
    redis = await get_redis_client_from_config()
    try:
        # Get all task chains
        task_keys = await redis.keys("brief:*:task_chain")
        
        # Track time threshold for stuck tasks (30 minutes)
        time_threshold = datetime.now(UTC) - timedelta(minutes=30)
        
        stuck_tasks = []
        for key in task_keys:
            brief_id = key.decode("utf-8").split(":")[1]
            
            # Get task chain data
            data = await redis.hgetall(key)
            
            # Parse relevant fields
            current_task = data.get(b"current_task", b"unknown").decode("utf-8") 
            started_at_str = data.get(b"started_at", b"unknown").decode("utf-8")
            
            try:
                # Parse datetime
                started_at = datetime.fromisoformat(started_at_str)
                
                # Check if task has been running too long
                if started_at < time_threshold:
                    # Get tasks progress
                    tasks_data = data.get(b"tasks", b"{}")
                    tasks = json.loads(tasks_data.decode("utf-8"))
                    
                    # Calculate progress
                    completed = sum(1 for task in tasks.values() if isinstance(task, dict) and task.get("completed", False))
                    total = len(tasks)
                    progress = (completed / total) * 100 if total > 0 else 0
                    
                    # Calculate runtime in minutes
                    runtime_minutes = (datetime.now(UTC) - started_at).total_seconds() / 60
                    
                    stuck_tasks.append({
                        "brief_id": brief_id,
                        "current_task": current_task,
                        "started_at": started_at_str,
                        "runtime_minutes": runtime_minutes,
                        "progress": progress,
                        "completed_tasks": completed,
                        "total_tasks": total
                    })
            except Exception:
                # Skip entries with invalid datetime format
                continue
        
        return stuck_tasks
    finally:
        # Ensure Redis connection is closed properly
        await redis.close()

@router.post("/tasks/{brief_id}/reset")
async def reset_task(brief_id: int, current_user = Depends(get_current_user)):
    """Force reset a stuck task"""
    redis = await get_redis_client_from_config()
    try:
        # Get the task chain
        key = f"brief:{brief_id}:task_chain"
        exists = await redis.exists(key)
        
        if not exists:
            return {"status": "error", "message": f"No task chain found for brief {brief_id}"}
        
        # Reset the task chain
        from src.app.core.worker.task_chain import BriefTaskChain
        task_chain = BriefTaskChain(brief_id)
        await task_chain.reset_state(redis)
        
        # Re-queue the brief using the graph-based approach
        job_id = f"brief_graph_{brief_id}"
        await redis.enqueue_job("process_brief_with_graph", brief_id, _job_id=job_id)
        
        # Update brief status in database
        async with get_db_session() as session:
            brief = await session.get(Brief, brief_id)
            if brief:
                brief.brief_metadata = {
                    **(brief.brief_metadata or {}),
                    "task_reset": True,
                    "task_reset_at": datetime.now(UTC).isoformat(),
                    "task_reset_by": current_user.email
                }
                await session.commit()
        
        return {"status": "success", "message": f"Brief {brief_id} task chain reset and requeued"}
    finally:
        # Ensure Redis connection is closed properly
        await redis.close() 