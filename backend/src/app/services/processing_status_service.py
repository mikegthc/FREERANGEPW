"""Service for fetching brief processing status from various sources."""

import json
from collections.abc import Awaitable
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, cast

from arq import ArqRedis
from loguru import logger
from pydantic import BaseModel, Field

from src.app.core.protocols.document import HasAnalysisMetadata

if TYPE_CHECKING:
    from fastapi import Request
    from sqlalchemy.ext.asyncio import AsyncSession

    from src.app.models import Document

# Schemas for document processing status.

class TaskStatus(BaseModel):
    """Status of an individual processing task."""

    completed: bool = False
    started_at: datetime | None = None
    completed_at: datetime | None = None
    status: str = "pending"  # pending, in_progress, completed, failed


class ProcessingError(BaseModel):
    """Error that occurred during processing."""

    task: str
    error: str
    timestamp: datetime | None = None


class ProcessingStatusResponse(BaseModel):
    """Response model for processing status endpoint."""

    brief_id: int
    status: str
    progress: float = Field(default=0, ge=0, le=100)
    current_task: str = ""
    tasks: dict[str, TaskStatus] = Field(default_factory=dict)
    errors: list[ProcessingError] = Field(default_factory=list)
    started_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"from_attributes": True}


class ProcessingStatus:
    """Internal processing status data container.

    Used for building status from various sources before converting to response.
    """

    def __init__(
        self,
        brief_id: int,
        status: str,
        progress: float = 0,
        current_task: str = "",
        tasks: dict[str, dict[str, Any]] | None = None,
        errors: list[dict[str, Any]] | None = None,
        started_at: str | None = None,
        updated_at: str | None = None,
    ):
        self.brief_id = brief_id
        self.status = status
        self.progress = progress
        self.current_task = current_task
        self.tasks = tasks or {}
        self.errors = errors or []
        self.started_at = started_at
        self.updated_at = updated_at

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "brief_id": self.brief_id,
            "status": self.status,
            "progress": round(self.progress, 2),
            "current_task": self.current_task,
            "tasks": self.tasks,
            "errors": self.errors,
            "started_at": self.started_at,
            "updated_at": self.updated_at,
        }

    def to_response(self) -> ProcessingStatusResponse:
        """Convert to Pydantic response model."""
        return ProcessingStatusResponse(**self.to_dict())


# Caching utilities for processing status.


class StatusCache:
    """Handles caching of processing status responses.

    Provides two cache tiers:
    - Short-lived cache (2s) for normal operation
    - Rate limit cache (10s) for when polling is too frequent
    """

    # Cache durations in seconds
    NORMAL_CACHE_TTL = 2
    RATE_LIMIT_CACHE_TTL = 10

    def __init__(self, redis: ArqRedis, document_id: int):
        self.redis = redis
        self.document_id = document_id
        self._cache_key = f"brief_status_cache:{document_id}"
        self._rate_limit_cache_key = f"brief_status_rate_limit_cache:{document_id}"

    async def get(self) -> dict[str, Any] | None:
        """Retrieve cached status response.

        Returns:
            Cached response dict if valid cache exists, None otherwise.
        """
        try:
            tr = self.redis.pipeline()
            tr.get(self._cache_key)
            tr.ttl(self._cache_key)
            results = await tr.execute()

            cached_data = results[0]
            ttl = results[1]

            if cached_data and ttl > 0:
                data = (
                    cached_data.decode("utf-8")
                    if isinstance(cached_data, bytes)
                    else cached_data
                )
                return cast(dict[str, Any], json.loads(data))

        except Exception as e:
            logger.warning(f"Cache retrieval error for brief {self.document_id}: {e}")

        return None

    async def get_rate_limited(self) -> dict[str, Any] | None:
        """Retrieve rate-limit tier cached response.

        Used when polling frequency exceeds threshold.

        Returns:
            Cached response dict if exists, None otherwise.
        """
        try:
            cached_data = await self.redis.get(self._rate_limit_cache_key)
            if cached_data:
                data = (
                    cached_data.decode("utf-8")
                    if isinstance(cached_data, bytes)
                    else cached_data
                )
                return cast(dict[str, Any], json.loads(data))
        except Exception as e:
            logger.warning(
                f"Rate limit cache retrieval error for brief {self.document_id}: {e}"
            )
        return None

    async def set(self, response_data: dict[str, Any]) -> None:
        """Cache the status response in both tiers.

        Args:
            response_data: The response to cache.
        """
        try:
            serialized = json.dumps(response_data)

            tr = self.redis.pipeline()
            tr.setex(self._cache_key, self.NORMAL_CACHE_TTL, serialized)
            tr.setex(self._rate_limit_cache_key, self.RATE_LIMIT_CACHE_TTL, serialized)
            await tr.execute()

        except Exception as e:
            logger.error(f"Cache write error for brief {self.document_id}: {e}")


class RateLimiter:
    """Rate limiting for status polling.

    Tracks request frequency and returns cached data when threshold exceeded.
    """

    # Maximum requests allowed in the time window
    MAX_REQUESTS = 5
    # Time window in seconds
    WINDOW_SECONDS = 10

    def __init__(self, redis: ArqRedis, document_id: int):
        self.redis = redis
        self.document_id = document_id
        self._poll_key = f"brief_status_poll:{document_id}"

    async def check_and_increment(self) -> tuple[bool, int]:
        """Check if rate limited and increment counter.

        Returns:
            Tuple of (is_rate_limited, current_count).
        """
        try:
            poll_count = await self.redis.incr(self._poll_key)

            # Only set the TTL when this is the first hit in the window
            if poll_count == 1:
                await self.redis.expire(self._poll_key, self.WINDOW_SECONDS)

            is_limited = poll_count > self.MAX_REQUESTS

            if is_limited:
                logger.warning(
                    f"Rate limit exceeded for brief {self.document_id}: "
                    f"{poll_count} requests in {self.WINDOW_SECONDS}s window"
                )

            return is_limited, poll_count

        except Exception as e:
            logger.error(f"Rate limiting error for brief {self.document_id}: {e}")
            # Don't block on rate limit failures
            return False, 0


# Service for detecting and recovering stale processing jobs.


class StaleJobRecovery:
    """Handles detection and recovery of stale processing jobs.

    A job is considered stale if it has been in an "in progress" state for longer than the configured threshold without
    any updates.
    """

    # How long a job can be in progress before considered stale
    STALE_THRESHOLD = timedelta(hours=1)

    # Status values that indicate active processing
    IN_PROGRESS_STATUSES = ("in_progress", "processing", "running")

    def __init__(self, document: "Document"):
        self.document = document

    def _get_document_updated_at(self) -> datetime:
        """Get the last update time of the document."""
        return self.document.updated_at or datetime(1970, 1, 1, tzinfo=UTC)

    def _get_analysis_updated_at(self) -> datetime:
        """Get the last update time from analysis metadata."""
        if not isinstance(self.document, HasAnalysisMetadata) or not self.document.analysis_metadata:
            return datetime(1970, 1, 1, tzinfo=UTC)

        progress_data = self.document.analysis_metadata.get("processing_progress", {})
        updated_at = progress_data.get("updated_at")

        if not updated_at:
            return datetime(1970, 1, 1, tzinfo=UTC)

        try:
            return datetime.fromtimestamp(float(updated_at), UTC)
        except (ValueError, TypeError):
            return datetime(1970, 1, 1, tzinfo=UTC)

    def is_stale(self, current_status: str) -> bool:
        """Check if the processing job is stale.

        A job is stale if:
        1. Status indicates active processing
        2. Both document and analysis metadata haven't been updated
           within the threshold

        Args:
            current_status: The current processing status string.

        Returns:
            True if the job is stale and should be re-triggered.
        """
        if current_status not in self.IN_PROGRESS_STATUSES:
            return False

        now = datetime.now(UTC)
        document_age = now - self._get_document_updated_at()
        analysis_age = now - self._get_analysis_updated_at()

        return document_age > self.STALE_THRESHOLD and analysis_age > self.STALE_THRESHOLD

    async def retrigger_if_stale(
        self,
        current_status: str,
        request: "Request",
        db: "AsyncSession",
    ) -> bool:
        """Re-trigger processing if the job is stale.

        Args:
            current_status: The current processing status.
            request: FastAPI request object.
            background_tasks: FastAPI background tasks.
            db: Database session.
            current_user: The authenticated user.

        Returns:
            True if processing was re-triggered, False otherwise.
        """
        if not self.is_stale(current_status):
            return False

        try:
            # Import here to avoid circular imports
            from src.app.api.v1.seo.brief import process_brief

            await process_brief(
                document_id=self.document.id,
                request=request,
                force=True,
                db=db,
            )

            logger.info(
                f"Re-triggered processing for stale document {self.document.id} "
                f"(status: {current_status})"
            )
            return True

        except Exception as e:
            logger.error(
                f"Failed to re-trigger processing for document {self.document.id}: {e}"
            )
            return False


async def check_and_recover_stale_job(
    document: "Document",
    current_status: str,
    request: "Request",
    db: "AsyncSession",
) -> bool:
    """Convenience function to check and recover a stale job.

    Args:
        document: The Document model instance.
        current_status: Current processing status.
        request: FastAPI request object.
        background_tasks: FastAPI background tasks.
        db: Database session.
        current_user: The authenticated user.

    Returns:
        True if job was re-triggered, False otherwise.
    """
    recovery = StaleJobRecovery(document)
    return await recovery.retrigger_if_stale(
        current_status=current_status,
        request=request,
        db=db,
    )


class ProcessingStatusService:
    """Handles fetching processing status from Redis and database sources.

    This service encapsulates the logic for retrieving processing status from
    multiple data sources in priority order:
    1. Graph-based task chain (brief:{id}:task_chain)
    2. Task graph format (task_graph:brief_{id})
    3. Document metadata fallback
    """

    def __init__(self, redis: ArqRedis):
        self.redis = redis

    def _decode(self, value: bytes | str | None) -> str | None:
        """Decode bytes to string if needed."""
        if value is None:
            return None
        return value.decode("utf-8") if isinstance(value, bytes) else value

    def _decode_dict(self, data: dict[bytes | str, bytes | str]) -> dict[str, str]:
        """Decode all keys and values in a dictionary."""
        return {
            self._decode(k): self._decode(v)  # type: ignore[misc]
            for k, v in data.items()
        }

    def _parse_json_safe(self, data: str | None, default: Any) -> Any:
        """Safely parse JSON string, returning default on failure."""
        if not data:
            return default
        try:
            return json.loads(data)
        except json.JSONDecodeError:
            return default

    def _format_task_data(self, tasks: dict[str, dict]) -> dict[str, dict[str, Any]]:
        """Format raw task data into consistent structure."""
        return {
            name: {
                "completed": data.get("completed", False),
                "started_at": data.get("started_at"),
                "completed_at": data.get("completed_at"),
                "status": "completed" if data.get("completed") else "in_progress",
            }
            for name, data in tasks.items()
        }

    def _calculate_progress(self, tasks: dict[str, dict]) -> float:
        """Calculate overall progress from task completion status."""
        if not tasks:
            return 0
        completed = sum(1 for t in tasks.values() if t.get("completed"))
        return (completed / len(tasks)) * 100

    async def get_from_graph_key(self, document_id: int) -> ProcessingStatus | None:
        """Fetch status from graph-based task chain format.

        This is the primary format used by the current processing pipeline.

        Args:
            document_id: The document ID to fetch status for.

        Returns:
            ProcessingStatus if data exists, None otherwise.
        """
        graph_key = f"brief:{document_id}:task_chain"

        if not await self.redis.exists(graph_key):
            return None

        try:
            raw_data = await cast(Awaitable[dict[Any, Any]], self.redis.hgetall(graph_key))
            graph_data = self._decode_dict(raw_data)

            tasks = self._parse_json_safe(graph_data.get("tasks"), {})
            errors = self._parse_json_safe(graph_data.get("errors"), [])
            formatted_tasks = self._format_task_data(tasks)

            # Use stored progress or calculate from tasks
            stored_progress = graph_data.get("progress")
            progress = (
                float(stored_progress)
                if stored_progress
                else self._calculate_progress(tasks)
            )

            return ProcessingStatus(
                brief_id=document_id,
                status="processing",
                progress=progress,
                current_task=graph_data.get("current_task", ""),
                tasks=formatted_tasks,
                errors=errors,
                started_at=graph_data.get("started_at"),
                updated_at=graph_data.get("updated_at"),
            )

        except Exception as e:
            logger.error(f"Error parsing graph data for brief {document_id}: {e}")
            return None

    async def get_from_task_graph(self, document_id: int) -> ProcessingStatus | None:
        """Fetch status from task graph format.

        This is an alternative format that stores individual task status separately.

        Args:
            brief_id: The brief ID to fetch status for.

        Returns:
            ProcessingStatus if data exists, None otherwise.
        """
        task_graph_key = f"task_graph:brief_{document_id}"

        if not await self.redis.exists(task_graph_key):
            return None

        try:
            # Get graph-level metadata
            tr = self.redis.pipeline()
            tr.hget(task_graph_key, "status")
            tr.hget(task_graph_key, "error")
            tr.hget(task_graph_key, "task_count")
            tr.hget(task_graph_key, "start_time")
            tr.hget(task_graph_key, "end_time")
            results = await tr.execute()

            graph_status = self._decode(results[0]) or "unknown"
            error_str = self._decode(results[1])
            task_count = int(self._decode(results[2]) or 0)
            start_time = self._decode(results[3])
            end_time = self._decode(results[4])

            # Find and process individual task keys
            task_pattern = f"task:brief_{document_id}:*"
            task_keys = await self.redis.keys(task_pattern)

            formatted_tasks = {}
            completed_count = 0
            current_task = ""

            for task_key in task_keys:
                task_key_str = self._decode(task_key)
                if not task_key_str:
                    continue

                task_name = task_key_str.split(":")[-1]
                raw_task_data = await cast(Awaitable[dict[Any, Any]], self.redis.hgetall(task_key))
                task_data = self._decode_dict(raw_task_data)

                task_status = task_data.get("status", "pending")

                if task_status == "running":
                    current_task = task_name
                if task_status == "completed":
                    completed_count += 1

                formatted_tasks[task_name] = {
                    "completed": task_status == "completed",
                    "started_at": task_data.get("start_time"),
                    "completed_at": task_data.get("end_time"),
                    "status": task_status,
                }

            # Calculate progress
            progress = (completed_count / max(task_count, 1)) * 100

            # Build errors list
            errors = []
            if error_str:
                errors.append(
                    {
                        "task": "overall_processing",
                        "error": error_str,
                        "timestamp": end_time or start_time,
                    }
                )

            return ProcessingStatus(
                brief_id=document_id,
                status=graph_status,
                progress=progress,
                current_task=current_task,
                tasks=formatted_tasks,
                errors=errors,
                started_at=start_time,
                updated_at=end_time or start_time,
            )

        except Exception as e:
            logger.error(f"Error parsing task graph for brief {document_id}: {e}")
            return None

    @staticmethod
    def from_document_metadata(document: "Document") -> ProcessingStatus | None:
        """Extract status from brief's analysis_metadata.

        This is the fallback when Redis data is not available.

        Args:
            document: The Document model instance.

        Returns:
            ProcessingStatus if metadata contains progress data, None otherwise.
        """
        if not isinstance(document, HasAnalysisMetadata) or not document.analysis_metadata:
            return None

        progress_data = document.analysis_metadata.get("processing_progress")
        if not progress_data:
            return None

        return ProcessingStatus(
            brief_id=document.id,
            status=progress_data.get("status", document.status),
            progress=progress_data.get("progress", 0),
            current_task=progress_data.get("current_task", ""),
            started_at=progress_data.get("started_at"),
            updated_at=progress_data.get("updated_at"),
        )

    async def get_status(
        self, document_id: int, document: "Document"
    ) -> ProcessingStatus:
        """Get processing status from the best available source.

        Tries sources in priority order and returns the first successful result.

        Args:
            document_id: The document ID.
            document: The Document model instance (for metadata fallback).

        Returns:
            ProcessingStatus from the best available source, or default status.
        """
        return (
            await self.get_from_graph_key(document_id)
            or await self.get_from_task_graph(document_id)
            or self.from_document_metadata(document)
            or ProcessingStatus(brief_id=document_id, status=document.status)
        )
