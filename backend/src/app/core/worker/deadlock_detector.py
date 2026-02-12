import asyncio
from collections.abc import Awaitable
from datetime import UTC, datetime
from typing import cast

from arq.connections import ArqRedis
from loguru import logger

from src.app.core.worker.db import get_db_session
from src.app.core.worker.utils import enqueue_job_with_observability_meta
from src.app.models.seo import Brief
from src.app.utils import get_observation_meta

# consider removing, not used
class DeadlockDetector:
    """System to detect and resolve potential deadlocks in processing."""

    def __init__(self, redis: ArqRedis, max_runtime_minutes: int = 30) -> None:
        self.redis = redis
        self.max_runtime_minutes = max_runtime_minutes

    async def start_monitoring(self) -> None:
        """Start monitoring for deadlocks in a background task."""
        asyncio.create_task(self._monitor_loop())

    async def _monitor_loop(self) -> None:
        """Continuous monitoring loop."""
        while True:
            try:
                await self._check_stuck_tasks()
            except Exception as e:
                logger.error(f"Error in deadlock detector: {str(e)}")

            # Check every minute
            await asyncio.sleep(60)

    async def _check_stuck_tasks(self) -> None:
        """Check for tasks that might be stuck/deadlocked."""
        # Get all task chains from Redis
        task_keys = await self.redis.keys("document:*:task_chain")

        for task_key in task_keys:
            try:
                # Extract brief ID from key
                brief_id = int(task_key.decode("utf-8").split(":")[1])

                # Get current task and start time
                current_task = await cast(Awaitable[str | bytes], self.redis.hget(task_key, "current_task"))
                started_at = await cast(Awaitable[str | bytes], self.redis.hget(task_key, "started_at"))

                if not current_task or not started_at:
                    continue

                # Parse values
                current_task = current_task.decode("utf-8") if isinstance(current_task, bytes) else current_task
                started_at_dt = datetime.fromisoformat(
                    started_at.decode("utf-8") if isinstance(started_at, bytes) else started_at
                )

                # Check if task has been running too long
                runtime_minutes = (datetime.now(UTC) - started_at_dt).total_seconds() / 60

                if runtime_minutes > self.max_runtime_minutes:
                    logger.warning(
                        f"Detected potential deadlock: Brief {brief_id}, Task {current_task} running for {runtime_minutes:.1f} minutes"
                    )

                    # Resolve the deadlock by forcing task completion
                    await self._resolve_deadlock(brief_id, current_task)

            except Exception as e:
                logger.error(f"Error checking task key {task_key}: {str(e)}")

    async def _resolve_deadlock(self, brief_id: int, current_task: str) -> None:
        """Attempt to resolve a detected deadlock."""
        logger.info(f"Resolving deadlock for Brief {brief_id}, Task {current_task}")

        try:
            # Delete the task chain data
            key = f"document:{brief_id}:task_chain"
            await self.redis.delete(key)

            # Re-queue the brief using the graph-based approach
            job_id = f"brief_graph_{brief_id}"
            observation_meta = await get_observation_meta()
            await enqueue_job_with_observability_meta(
                self.redis,
                "process_brief_with_graph",
                brief_id,
                force=True,
                _job_id=job_id,
                **observation_meta
            )

            # Update brief status in database
            async with get_db_session() as session:
                brief = await session.get(Brief, brief_id)
                if brief:
                    brief.analysis_metadata = {
                        **(brief.analysis_metadata or {}),
                        "deadlock_resolved": True,
                        "deadlock_resolved_at": datetime.now(UTC).isoformat(),
                        "deadlock_task": current_task,
                    }
                    await session.commit()

            logger.info(f"Successfully reset task chain for Brief {brief_id}")

        except Exception as e:
            logger.error(f"Failed to resolve deadlock for Brief {brief_id}: {str(e)}")
