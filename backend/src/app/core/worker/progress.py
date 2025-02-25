import json
from datetime import datetime, timezone
from typing import Optional, Dict, Any
import asyncio
from loguru import logger

class JobProgress:
    """Helper class for managing job progress in Redis."""
    
    def __init__(self, redis_client):
        """Initialize with a Redis client."""
        self.redis = redis_client
        self._semaphore = asyncio.Semaphore(20)  # Increased from 10 to 20
    
    async def update_progress(
        self,
        job_id: str,
        step: str,
        status: str,
        message: str,
        details: Optional[Dict[str, Any]] = None,
        progress: Optional[float] = None
    ) -> bool:
        """
        Update the progress of a job in Redis with connection safety.
        
        Args:
            job_id: Unique job identifier
            step: Current processing step (e.g. "serp_search", "content_analysis")
            status: Status of the step ("pending", "in_progress", "completed", "failed")
            message: User-friendly status message
            details: Optional dictionary with additional details/metrics
            progress: Progress percentage (0-100)
            
        Returns:
            bool: Success status
        """
        if not job_id:
            logger.warning("Cannot update progress: No job_id provided")
            return False
            
        try:
            # Use semaphore to limit concurrent Redis operations
            async with self._semaphore:
                progress_key = f"job:progress:{job_id}"
                
                # Get existing progress data if any
                existing_data = await self.redis.get(progress_key)
                if existing_data:
                    try:
                        progress_data = json.loads(existing_data)
                        # Keep history of steps
                        history = progress_data.get("history", [])
                        if progress_data.get("step") != step or progress_data.get("status") != status:
                            history.append({
                                "step": progress_data["step"],
                                "status": progress_data["status"],
                                "message": progress_data["message"],
                                "timestamp": progress_data["updated_at"]
                            })
                    except json.JSONDecodeError:
                        logger.warning(f"Invalid JSON in progress data for job {job_id}")
                        history = []
                else:
                    history = []
                
                # Create new progress data
                progress_data = {
                    "job_id": job_id,
                    "step": step,
                    "status": status,
                    "message": message,
                    "details": details or {},
                    "history": history[-5:],  # Keep last 5 steps
                    "updated_at": datetime.now(timezone.utc).isoformat()
                }
                
                if progress is not None:
                    progress_data["progress"] = float(progress)
                
                # Store in Redis with TTL
                await self.redis.set(
                    progress_key,
                    json.dumps(progress_data),
                    ex=3600  # 1 hour expiration
                )
                return True
        except Exception as e:
            logger.error(f"Failed to update progress for job {job_id}: {str(e)}")
            return False
    
    async def get_progress(self, job_id: str) -> Dict[str, Any]:
        """
        Get the current progress of a job with connection safety.
        
        Args:
            job_id: Unique job identifier
        
        Returns:
            Progress data dictionary or empty dict if not found
        """
        if not job_id:
            return {}
            
        try:
            # Use semaphore to limit concurrent Redis operations
            async with self._semaphore:
                progress_key = f"job:progress:{job_id}"
                data = await self.redis.get(progress_key)
                if data:
                    return json.loads(data)
                return {}
        except Exception as e:
            logger.error(f"Failed to get progress for job {job_id}: {str(e)}")
            return {}
    
    async def clear_progress(self, job_id: str) -> bool:
        """
        Clear progress data for a job with connection safety.
        
        Args:
            job_id: Unique job identifier
        
        Returns:
            bool: Success status
        """
        if not job_id:
            return False
        
        try:
            # Use semaphore to limit concurrent Redis operations
            async with self._semaphore:
                progress_key = f"job:progress:{job_id}"
                await self.redis.delete(progress_key)
                return True
        except Exception as e:
            logger.error(f"Failed to clear progress for job {job_id}: {str(e)}")
            return False 