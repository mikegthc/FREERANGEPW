"""Tests for JobProgress class.

Tests cover:
- Initialization and configuration
- update_progress: Progress updates with Redis storage, TTL, JSON serialization
- get_progress: Progress retrieval with deserialization, error handling
- clear_progress: Progress deletion from Redis
- Semaphore: Concurrent operation limiting
- Error handling: Redis failures, empty job_id, malformed data
"""

import asyncio
import json
from datetime import UTC, datetime
from typing import Any
from unittest.mock import patch

import pytest
from fakeredis.aioredis import FakeRedis

from src.app.core.worker.progress import JobProgress


@pytest.mark.unit
class TestJobProgressInit:
    """Tests for JobProgress.__init__() method."""

    def test_init_stores_redis_client(self, redis_client: FakeRedis) -> None:
        """Test that redis client is stored correctly."""
        progress = JobProgress(redis_client)

        assert progress.redis is redis_client

    def test_init_creates_semaphore_with_limit_20(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that semaphore is initialized with limit of 20."""
        progress = JobProgress(redis_client)

        assert progress._semaphore._value == 20

    def test_init_semaphore_is_asyncio_semaphore(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that _semaphore is an asyncio.Semaphore instance."""
        progress = JobProgress(redis_client)

        assert isinstance(progress._semaphore, asyncio.Semaphore)


@pytest.mark.unit
@pytest.mark.asyncio
class TestJobProgressUpdateProgress:
    """Tests for JobProgress.update_progress() method."""

    async def test_update_progress_stores_data_in_redis(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that update_progress stores progress data in Redis."""
        progress = JobProgress(redis_client)
        job_id = "test-job-123"

        result = await progress.update_progress(
            job_id=job_id,
            step="processing",
            status="in_progress",
            message="Processing data",
        )

        assert result is True
        stored_data = await redis_client.get(f"job:progress:{job_id}")
        stored_data = json.loads(stored_data)
        assert stored_data["job_id"] == job_id
        assert stored_data["step"] == "processing"
        assert stored_data["status"] == "in_progress"
        assert stored_data["message"] == "Processing data"

    async def test_update_progress_uses_correct_key_format(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that progress key follows job:progress:{job_id} format."""
        progress = JobProgress(redis_client)
        job_id = "unique-job-456"

        await progress.update_progress(
            job_id=job_id, step="test", status="running", message="Test"
        )

        exists = await redis_client.exists(f"job:progress:{job_id}")
        assert exists == 1

    async def test_update_progress_serializes_data_as_json(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that progress data is serialized as JSON with all fields."""
        progress = JobProgress(redis_client)
        job_id = "json-test-job"

        await progress.update_progress(
            job_id=job_id,
            step="completed",
            status="success",
            message="Done",
            details={"count": 10},
        )

        stored_data = await redis_client.get(f"job:progress:{job_id}")
        parsed = json.loads(stored_data)
        assert parsed["job_id"] == job_id
        assert parsed["step"] == "completed"
        assert parsed["status"] == "success"
        assert parsed["message"] == "Done"
        assert parsed["details"] == {"count": 10}

    async def test_update_progress_sets_ttl_to_3600_seconds(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that progress key has TTL of 1 hour (3600 seconds)."""
        progress = JobProgress(redis_client)
        job_id = "ttl-test-job"

        await progress.update_progress(
            job_id=job_id, step="test", status="running", message="Test"
        )

        ttl = await redis_client.ttl(f"job:progress:{job_id}")
        assert 3590 < ttl <= 3600

    async def test_update_progress_includes_updated_at_timestamp(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that progress data includes updated_at ISO timestamp in UTC."""
        progress = JobProgress(redis_client)
        job_id = "timestamp-test"
        before_time = datetime.now(UTC)

        await progress.update_progress(
            job_id=job_id, step="test", status="running", message="Test"
        )

        stored_data = await redis_client.get(f"job:progress:{job_id}")
        parsed = json.loads(stored_data)
        updated_at = datetime.fromisoformat(parsed["updated_at"])
        after_time = datetime.now(UTC)
        assert before_time <= updated_at <= after_time

    async def test_update_progress_with_none_details_stores_empty_dict(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that None details is stored as empty dict."""
        progress = JobProgress(redis_client)
        job_id = "none-details-test"

        await progress.update_progress(
            job_id=job_id, step="test", status="running", message="Test", details=None
        )

        stored_data = await redis_client.get(f"job:progress:{job_id}")
        parsed = json.loads(stored_data)
        assert parsed["details"] == {}

    @pytest.mark.parametrize(
        "details",
        [
            {"key": "value"},
            {"nested": {"deep": "value"}},
            {"list": [1, 2, 3]},
            {"mixed": {"count": 10, "items": ["a", "b"]}},
        ],
        ids=["simple_dict", "nested_dict", "with_list", "mixed_types"],
    )
    async def test_update_progress_with_various_details_types(
        self, redis_client: FakeRedis, details: dict[str, Any]
    ) -> None:
        """Test that various details structures are properly serialized."""
        progress = JobProgress(redis_client)
        job_id = f"details-types-test-{id(details)}"

        await progress.update_progress(
            job_id=job_id,
            step="test",
            status="running",
            message="Test",
            details=details,
        )

        stored_data = await redis_client.get(f"job:progress:{job_id}")
        parsed = json.loads(stored_data)
        assert parsed["details"] == details


    async def test_update_progress_empty_job_id_returns_false(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that empty or None job_id returns False without storing data."""
        progress = JobProgress(redis_client)

        result = await progress.update_progress(
            job_id="", step="test", status="running", message="Test"
        )

        assert result is False

    async def test_update_progress_redis_error_returns_false(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that Redis errors are caught and return False."""
        progress = JobProgress(redis_client)

        with patch.object(
            redis_client, "set", side_effect=Exception("Redis connection failed")
        ):
            result = await progress.update_progress(
                job_id="error-test", step="test", status="running", message="Test"
            )

        assert result is False

    async def test_update_progress_overwrites_existing_data(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that update_progress overwrites existing progress data."""
        progress = JobProgress(redis_client)
        job_id = "overwrite-test"

        await progress.update_progress(
            job_id=job_id, step="step1", status="running", message="First"
        )
        await progress.update_progress(
            job_id=job_id, step="step2", status="completed", message="Second"
        )

        stored_data = await redis_client.get(f"job:progress:{job_id}")
        parsed = json.loads(stored_data)
        assert parsed["step"] == "step2"
        assert parsed["status"] == "completed"
        assert parsed["message"] == "Second"


@pytest.mark.unit
@pytest.mark.asyncio
class TestJobProgressGetProgress:
    """Tests for JobProgress.get_progress() method."""

    async def test_get_progress_returns_stored_data(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that get_progress returns previously stored progress data."""
        progress = JobProgress(redis_client)
        job_id = "get-test-job"

        await progress.update_progress(
            job_id=job_id,
            step="processing",
            status="in_progress",
            message="Working",
            details={"count": 5},
        )

        result = await progress.get_progress(job_id)

        assert result["job_id"] == job_id
        assert result["step"] == "processing"
        assert result["status"] == "in_progress"
        assert result["message"] == "Working"
        assert result["details"] == {"count": 5}
        assert "updated_at" in result

    async def test_get_progress_nonexistent_job_returns_empty_dict(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that get_progress returns empty dict for nonexistent job."""
        progress = JobProgress(redis_client)

        result = await progress.get_progress("nonexistent-job-id")

        assert result == {}

    async def test_get_progress_empty_job_id_returns_empty_dict(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that empty or None job_id returns empty dict."""
        progress = JobProgress(redis_client)

        result = await progress.get_progress("")

        assert result == {}

    async def test_get_progress_redis_error_returns_empty_dict(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that Redis errors are caught and return empty dict."""
        progress = JobProgress(redis_client)

        with patch.object(
            redis_client, "get", side_effect=Exception("Redis connection failed")
        ):
            result = await progress.get_progress("error-test")

        assert result == {}

    async def test_get_progress_malformed_json_returns_empty_dict(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that malformed JSON data returns empty dict."""
        progress = JobProgress(redis_client)
        job_id = "malformed-json-test"

        await redis_client.set(f"job:progress:{job_id}", "not valid json {{{")

        result = await progress.get_progress(job_id)

        assert result == {}

    async def test_get_progress_returns_dict_type(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that get_progress always returns a dict type."""
        progress = JobProgress(redis_client)
        job_id = "type-test"

        await progress.update_progress(
            job_id=job_id, step="test", status="running", message="Test"
        )

        result = await progress.get_progress(job_id)

        assert isinstance(result, dict)


@pytest.mark.unit
@pytest.mark.asyncio
class TestJobProgressClearProgress:
    """Tests for JobProgress.clear_progress() method."""

    async def test_clear_progress_deletes_key_from_redis(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that clear_progress removes the progress key from Redis."""
        progress = JobProgress(redis_client)
        job_id = "clear-test-job"

        await progress.update_progress(
            job_id=job_id, step="test", status="running", message="Test"
        )
        exists_before = await redis_client.exists(f"job:progress:{job_id}")
        assert exists_before == 1

        result = await progress.clear_progress(job_id)

        assert result is True
        exists_after = await redis_client.exists(f"job:progress:{job_id}")
        assert exists_after == 0

    async def test_clear_progress_nonexistent_job_returns_true(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that clear_progress returns True even for nonexistent job."""
        progress = JobProgress(redis_client)

        result = await progress.clear_progress("nonexistent-job-id")

        assert result is True

    async def test_clear_progress_empty_job_id_returns_false(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that empty or None job_id returns False."""
        progress = JobProgress(redis_client)

        result = await progress.clear_progress("")

        assert result is False

    async def test_clear_progress_redis_error_returns_false(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that Redis errors are caught and return False."""
        progress = JobProgress(redis_client)

        with patch.object(
            redis_client, "delete", side_effect=Exception("Redis connection failed")
        ):
            result = await progress.clear_progress("error-test")

        assert result is False

    async def test_clear_progress_after_clear_get_returns_empty(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that get_progress returns empty dict after clear_progress."""
        progress = JobProgress(redis_client)
        job_id = "clear-then-get-test"

        await progress.update_progress(
            job_id=job_id, step="test", status="running", message="Test"
        )
        await progress.clear_progress(job_id)

        result = await progress.get_progress(job_id)

        assert result == {}


@pytest.mark.integration
@pytest.mark.asyncio
class TestJobProgressIntegration:
    """Integration tests for JobProgress complete workflows."""

    async def test_full_lifecycle_update_get_clear(
        self, redis_client: FakeRedis
    ) -> None:
        """Test complete progress lifecycle: update -> get -> clear."""
        progress = JobProgress(redis_client)
        job_id = "lifecycle-test"

        update_result = await progress.update_progress(
            job_id=job_id,
            step="processing",
            status="in_progress",
            message="Working on it",
            details={"items_processed": 50},
        )
        assert update_result is True

        get_result = await progress.get_progress(job_id)
        assert get_result["job_id"] == job_id
        assert get_result["step"] == "processing"
        assert get_result["details"]["items_processed"] == 50

        clear_result = await progress.clear_progress(job_id)
        assert clear_result is True

        final_get = await progress.get_progress(job_id)
        assert final_get == {}

    async def test_multiple_jobs_independent_progress(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that multiple jobs maintain independent progress."""
        progress = JobProgress(redis_client)
        job_ids = ["job-a", "job-b", "job-c"]

        for i, job_id in enumerate(job_ids):
            await progress.update_progress(
                job_id=job_id,
                step=f"step-{i}",
                status="running",
                message=f"Message {i}",
            )

        for i, job_id in enumerate(job_ids):
            result = await progress.get_progress(job_id)
            assert result["step"] == f"step-{i}"
            assert result["message"] == f"Message {i}"

        await progress.clear_progress("job-b")

        assert await progress.get_progress("job-a") != {}
        assert await progress.get_progress("job-b") == {}
        assert await progress.get_progress("job-c") != {}

    async def test_progress_updates_preserve_latest_state(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that sequential updates preserve only the latest state."""
        progress = JobProgress(redis_client)
        job_id = "sequential-updates"
        steps = [
            ("started", "pending", "Job started"),
            ("processing", "in_progress", "Processing data"),
            ("analyzing", "in_progress", "Analyzing results"),
            ("completed", "success", "Job completed"),
        ]

        for step, status, message in steps:
            await progress.update_progress(
                job_id=job_id, step=step, status=status, message=message
            )

        result = await progress.get_progress(job_id)
        assert result["step"] == "completed"
        assert result["status"] == "success"
        assert result["message"] == "Job completed"

    async def test_concurrent_updates_to_same_job_all_succeed(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that concurrent updates to the same job all succeed."""
        progress = JobProgress(redis_client)
        job_id = "concurrent-same-job"

        tasks = [
            progress.update_progress(
                job_id=job_id,
                step=f"step-{i}",
                status="running",
                message=f"Update {i}",
            )
            for i in range(10)
        ]

        results = await asyncio.gather(*tasks)

        assert all(r is True for r in results)

        final = await progress.get_progress(job_id)
        assert final["job_id"] == job_id
        assert "step-" in final["step"]
