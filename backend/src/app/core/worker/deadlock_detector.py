import asyncio
from datetime import datetime, UTC, timedelta
from loguru import logger
import json
from src.app.core.worker.task_chain import BriefTaskChain
from src.app.models.seo import Brief
from src.app.core.worker.db import get_db_session

class DeadlockDetector:
    """System to detect and resolve potential deadlocks in processing"""
    
    def __init__(self, redis, max_runtime_minutes=30):
        self.redis = redis
        self.max_runtime_minutes = max_runtime_minutes
    
    async def start_monitoring(self):
        """Start monitoring for deadlocks in a background task"""
        asyncio.create_task(self._monitor_loop())
    
    async def _monitor_loop(self):
        """Continuous monitoring loop"""
        while True:
            try:
                await self._check_stuck_tasks()
            except Exception as e:
                logger.error(f"Error in deadlock detector: {str(e)}")
            
            # Check every minute
            await asyncio.sleep(60)
    
    async def _check_stuck_tasks(self):
        """Check for tasks that might be stuck/deadlocked"""
        # Get all task chains from Redis
        task_keys = await self.redis.keys("brief:*:task_chain")
        
        for task_key in task_keys:
            try:
                # Extract brief ID from key
                brief_id = int(task_key.decode('utf-8').split(":")[1])
                
                # Get current task and start time
                current_task = await self.redis.hget(task_key, "current_task")
                started_at = await self.redis.hget(task_key, "started_at")
                
                if not current_task or not started_at:
                    continue
                
                # Parse values
                current_task = current_task.decode('utf-8')
                started_at = datetime.fromisoformat(started_at.decode('utf-8'))
                
                # Check if task has been running too long
                runtime_minutes = (datetime.now(UTC) - started_at).total_seconds() / 60
                
                if runtime_minutes > self.max_runtime_minutes:
                    logger.warning(f"Detected potential deadlock: Brief {brief_id}, Task {current_task} running for {runtime_minutes:.1f} minutes")
                    
                    # Resolve the deadlock by forcing task completion
                    await self._resolve_deadlock(brief_id, current_task)
            
            except Exception as e:
                logger.error(f"Error checking task key {task_key}: {str(e)}")
    
    async def _resolve_deadlock(self, brief_id, current_task):
        """Attempt to resolve a detected deadlock"""
        logger.info(f"Resolving deadlock for Brief {brief_id}, Task {current_task}")
        
        try:
            # Create task chain and force completion
            task_chain = BriefTaskChain(brief_id)
            await task_chain.mark_task_complete(self.redis, current_task)
            
            # Add note to the task chain about forced completion
            tasks_data = await self.redis.hget(f"brief:{brief_id}:task_chain", "tasks")
            if tasks_data:
                tasks = json.loads(tasks_data.decode('utf-8'))
                if current_task in tasks:
                    tasks[current_task]["forced_completion"] = True
                    tasks[current_task]["forced_at"] = datetime.now(UTC).isoformat()
                    await self.redis.hset(
                        f"brief:{brief_id}:task_chain", 
                        "tasks", 
                        json.dumps(tasks)
                    )
            
            logger.info(f"Successfully forced completion of task {current_task} for Brief {brief_id}")
            
            # Update brief status in database to reflect intervention
            async with get_db_session() as session:
                brief = await session.get(Brief, brief_id)
                if brief and brief.status == "processing":
                    brief.brief_metadata = {
                        **(brief.brief_metadata or {}),
                        "deadlock_resolved": True,
                        "deadlock_resolved_at": datetime.now(UTC).isoformat(),
                        "deadlock_task": current_task
                    }
                    await session.commit()
        
        except Exception as e:
            logger.error(f"Failed to resolve deadlock for Brief {brief_id}: {str(e)}") 