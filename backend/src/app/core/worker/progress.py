import asyncio
import json
from datetime import UTC, datetime
from typing import Any

from loguru import logger
from redis.asyncio import Redis


class JobProgress:
    """Helper class for managing job progress in Redis."""

    def __init__(self, redis_client: Redis) -> None:
        """Initialize with a Redis client."""
        self.redis = redis_client
        self._semaphore = asyncio.Semaphore(20)  # Increased from 10 to 20

    async def update_progress(
        self, job_id: str, step: str, status: str, message: str, details: dict[str, Any] | None = None
    ) -> bool:
        """Update the progress of a job in Redis with connection safety. Simplified to only track basic status.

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
                    "updated_at": datetime.now(UTC).isoformat(),
                }

                # Store in Redis with TTL
                await self.redis.set(
                    progress_key,
                    json.dumps(progress_data),
                    ex=3600,  # 1 hour expiration
                )
                return True
        except Exception as e:
            logger.error(f"Failed to update progress for job {job_id}: {str(e)}")
            return False

    # consider removing
    async def get_progress(self, job_id: str) -> dict[str, Any]:
        """Get the current progress of a job with connection safety.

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
                    result: dict[str, Any] = json.loads(data)
                    return result
                return {}
        except Exception as e:
            logger.error(f"Failed to get progress for job {job_id}: {str(e)}")
            return {}

    # consider removing
    async def clear_progress(self, job_id: str) -> bool:
        """Clear progress data for a job with connection safety.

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
