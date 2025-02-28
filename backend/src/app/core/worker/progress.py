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
        details: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Update the progress of a job in Redis with connection safety.
        Simplified to only track basic status.
        
        Args:
            job_id: Unique job identifier
            step: Current processing step (e.g. "started", "completed", "failed")
            status: Status of the step ("pending", "in_progress", "completed", "failed")
            message: User-friendly status message
            details: Optional dictionary with additional details
            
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
                
                # Create new progress data
                progress_data = {
                    "job_id": job_id,
                    "step": step,
                    "status": status,
                    "message": message,
                    "details": details or {},
                    "updated_at": datetime.now(timezone.utc).isoformat()
                }
                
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