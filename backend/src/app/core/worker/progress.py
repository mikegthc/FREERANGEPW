import json
from datetime import datetime, timezone
from typing import Optional, Dict, Any

class JobProgress:
    """Helper class for managing job progress in Redis."""
    
    def __init__(self, redis_pool):
        self.redis = redis_pool
    
    async def update_progress(
        self,
        job_id: str,
        step: str,
        status: str,
        message: str,
        details: Optional[Dict[str, Any]] = None,
        ttl: int = 3600  # 1 hour default TTL
    ) -> None:
        """
        Update the progress of a job in Redis.
        
        Args:
            job_id: Unique job identifier
            step: Current processing step (e.g. "serp_search", "content_analysis")
            status: Status of the step ("pending", "in_progress", "completed", "failed")
            message: User-friendly status message
            details: Optional dictionary with additional details/metrics
            ttl: Time-to-live in seconds for the progress data
        """
        progress_key = f"job:progress:{job_id}"
        
        # Get existing progress data if any
        existing_data = await self.redis.get(progress_key)
        if existing_data:
            progress = json.loads(existing_data)
            # Keep history of steps
            history = progress.get("history", [])
            if progress.get("step") != step or progress.get("status") != status:
                history.append({
                    "step": progress["step"],
                    "status": progress["status"],
                    "message": progress["message"],
                    "timestamp": progress["updated_at"]
                })
        else:
            history = []
        
        # Create new progress data
        progress = {
            "job_id": job_id,
            "step": step,
            "status": status,
            "message": message,
            "details": details or {},
            "history": history[-5:],  # Keep last 5 steps
            "updated_at": datetime.now(timezone.utc).isoformat()
        }
        
        # Store in Redis with TTL
        await self.redis.set(
            progress_key,
            json.dumps(progress),
            ex=ttl
        )
    
    async def get_progress(self, job_id: str) -> Optional[Dict[str, Any]]:
        """
        Get the current progress of a job.
        
        Args:
            job_id: Unique job identifier
        
        Returns:
            Progress data dictionary or None if not found
        """
        progress_key = f"job:progress:{job_id}"
        data = await self.redis.get(progress_key)
        return json.loads(data) if data else None
    
    async def clear_progress(self, job_id: str) -> None:
        """
        Clear progress data for a job.
        
        Args:
            job_id: Unique job identifier
        """
        progress_key = f"job:progress:{job_id}"
        await self.redis.delete(progress_key) 