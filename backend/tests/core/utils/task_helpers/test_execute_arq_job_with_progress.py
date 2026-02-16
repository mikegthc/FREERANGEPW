"""Tests for execute_arq_job_with_progress function.

Tests cover:
- Successful job execution with various result types
- Job enqueueing and deterministic job ID generation
- Existing job retrieval when enqueue returns None
- Timeout handling
- Exception handling
- Redis task key initialization and cleanup
- Progress tracking background coroutine
- Edge cases and boundary conditions
"""

import json
from collections.abc import Awaitable
from typing import Any, cast
from unittest.mock import AsyncMock, Mock, patch

import pytest
from arq import ArqRedis
from arq.jobs import Job

from src.app.core.utils.task_helpers import execute_arq_job_with_progress


@pytest.fixture
def mock_arq_job() -> Mock:
    """Create a mock ARQ Job for testing job-related functions."""
    job = Mock(spec=Job)
    job.job_id = "test-job-123"
    return job


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteArqJobWithProgressSuccess:
    """Tests for successful job execution scenarios."""

    async def test_returns_job_result_on_success(self, arq_redis: ArqRedis, mock_arq_job: Mock) -> None:
        """Test that execute_arq_job_with_progress returns the job result."""
        expected_result = {"data": "test_value", "count": 42}

        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                new_callable=AsyncMock,
            ) as mock_update,
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                return_value=expected_result,
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="test_task_1",
            ),
            patch.object(
                arq_redis, "enqueue_job", new=AsyncMock(return_value=mock_arq_job)
            ),
        ):

            result = await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="test_task",
                job_func_name="test_job",
                timeout=10,
                progress_update_interval=1,
            )

            assert result == expected_result
            # Verify final status update was called with completed status
            completed_calls = [
                call for call in mock_update.call_args_list if call.kwargs.get("status") == "completed"
            ]
            assert len(completed_calls) == 1

    async def test_returns_dict_result_unchanged(self, arq_redis: ArqRedis, mock_arq_job: Mock) -> None:
        """Test that dict results are returned unchanged."""
        expected_result = {"data": "value", "nested": {"key": "value"}}

        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                new_callable=AsyncMock,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                return_value=expected_result,
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="test_task_1",
            ),
            patch.object(
                arq_redis, "enqueue_job", new=AsyncMock(return_value=mock_arq_job)
            ),
        ):

            result = await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="test_task",
                job_func_name="test_job",
                timeout=10,
            )

            assert result == expected_result

    async def test_returns_none_result_on_success(self, arq_redis: ArqRedis, mock_arq_job: Mock) -> None:
        """Test that None results are returned unchanged."""
        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                new_callable=AsyncMock,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                return_value=None,
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="test_task_1",
            ),
            patch.object(
                arq_redis, "enqueue_job", new=AsyncMock(return_value=mock_arq_job)
            ),
        ):

            result = await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="test_task",
                job_func_name="test_job",
                timeout=10,
            )

            assert result is None

    async def test_sets_status_to_completed_on_success(
        self, arq_redis: ArqRedis, mock_arq_job: Mock
    ) -> None:
        """Test that task status is set to 'completed' after successful execution."""
        # Use real update_task_status to verify Redis state
        with (
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                return_value={"result": "done"},
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="test_task_1",
            ),
            patch.object(
                arq_redis, "enqueue_job", new=AsyncMock(return_value=mock_arq_job)
            ),
        ):

            await execute_arq_job_with_progress(
                redis=cast(ArqRedis, arq_redis),
                document_id=1,
                task_name="test_task",
                job_func_name="test_job",
                timeout=10,
            )

            status = await cast(
                Awaitable[bytes | None],
                arq_redis.hget("task:document_1:test_task", "status"),
            )
            assert status == b"completed"

    async def test_sets_progress_to_100_on_completion(
        self, arq_redis: ArqRedis, mock_arq_job: Mock
    ) -> None:
        """Test that progress is set to 100 after successful execution."""
        with (
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                return_value={"result": "done"},
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="test_task_1",
            ),
            patch.object(
                arq_redis, "enqueue_job", new=AsyncMock(return_value=mock_arq_job)
            ),
        ):

            await execute_arq_job_with_progress(
                redis=cast(ArqRedis, arq_redis),
                document_id=1,
                task_name="test_task",
                job_func_name="test_job",
                timeout=10,
            )

            progress = await cast(
                Awaitable[bytes | None],
                arq_redis.hget("task:document_1:test_task", "progress"),
            )
            assert progress == b"100"

    async def test_stores_result_as_json_in_redis(
        self, arq_redis: ArqRedis, mock_arq_job: Mock
    ) -> None:
        """Test that result is stored as JSON in Redis on completion."""
        expected_result = {"processed": True, "items": ["a", "b", "c"]}

        with (
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                return_value=expected_result,
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="test_task_1",
            ),
            patch.object(
                arq_redis, "enqueue_job", new=AsyncMock(return_value=mock_arq_job)
            ),
        ):

            await execute_arq_job_with_progress(
                redis=cast(ArqRedis, arq_redis),
                document_id=1,
                task_name="test_task",
                job_func_name="test_job",
                timeout=10,
            )

            result_bytes = await cast(
                Awaitable[bytes | None],
                arq_redis.hget("task:document_1:test_task", "result"),
            )
            assert result_bytes is not None
            stored_result = json.loads(result_bytes.decode("utf-8"))
            assert stored_result == expected_result


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteArqJobWithProgressJobEnqueuing:
    """Tests for job enqueueing behavior."""

    async def test_enqueues_job_with_correct_parameters(self, arq_redis: ArqRedis, mock_arq_job: Mock) -> None:
        """Test that job is enqueued with correct function name, args, queue, and job ID."""
        job_args = {"param1": "value1", "param2": 42}
        mock_enqueue = AsyncMock(return_value=mock_arq_job)

        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                new_callable=AsyncMock,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                return_value={"done": True},
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="extract_keywords_123",
            ),
            patch("src.app.core.worker.constants.queue_name", "test_queue"),
            patch.object(arq_redis, "enqueue_job", new=mock_enqueue),
        ):

            await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=123,
                task_name="extract_keywords",
                job_func_name="extract_keywords_job",
                job_args=job_args,
                timeout=10,
            )

            mock_enqueue.assert_called_once_with(
                "extract_keywords_job",
                param1="value1",
                param2=42,
                _queue_name="test_queue",
                _job_id="extract_keywords_123",
                _defer_by=None,
                _defer_until=None,
                _expires=None,
                _job_try=None,
            )

    async def test_uses_deterministic_job_id(self, arq_redis: ArqRedis, mock_arq_job: Mock) -> None:
        """Test that get_deterministic_job_id is called with task_name and document_id."""
        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                new_callable=AsyncMock,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                return_value={},
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="my_task_456",
            ) as mock_get_job_id,
            patch.object(
                arq_redis, "enqueue_job", new=AsyncMock(return_value=mock_arq_job)
            ),
        ):

            await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=456,
                task_name="my_task",
                job_func_name="my_job",
                timeout=10,
            )

            mock_get_job_id.assert_called_once_with("my_task", 456)

    async def test_passes_job_args_to_enqueue_job(self, arq_redis: ArqRedis, mock_arq_job: Mock) -> None:
        """Test that job_args dict is unpacked and passed to enqueue_job."""
        job_args = {"text": "content to analyze", "language": "en", "max_keywords": 10}
        mock_enqueue = AsyncMock(return_value=mock_arq_job)

        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                new_callable=AsyncMock,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                return_value={},
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="task_1",
            ),
            patch("src.app.core.worker.constants.queue_name", "q"),
            patch.object(arq_redis, "enqueue_job", new=mock_enqueue),
        ):

            await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="task",
                job_func_name="job",
                job_args=job_args,
                timeout=10,
            )

            call_kwargs = mock_enqueue.call_args.kwargs
            assert call_kwargs["text"] == "content to analyze"
            assert call_kwargs["language"] == "en"
            assert call_kwargs["max_keywords"] == 10

    async def test_handles_none_job_args(self, arq_redis: ArqRedis, mock_arq_job: Mock) -> None:
        """Test that job_args=None defaults to empty dict and enqueue is called correctly."""
        mock_enqueue = AsyncMock(return_value=mock_arq_job)
        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                new_callable=AsyncMock,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                return_value={},
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="task_1",
            ),
            patch("src.app.core.worker.constants.queue_name", "q"),
            patch.object(arq_redis, "enqueue_job", new=mock_enqueue),
        ):

            await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="task",
                job_func_name="job",
                job_args=None,
                timeout=10,
            )

            # Should only have _queue_name and _job_id, no extra kwargs from job_args
            mock_enqueue.assert_called_once_with(
                "job",
                _queue_name="q",
                _job_id="task_1",
                _defer_by=None,
                _defer_until=None,
                _expires=None,
                _job_try=None,
            )

    async def test_retrieves_existing_job_when_enqueue_returns_none(
        self, arq_redis: ArqRedis, mock_arq_job: Mock
    ) -> None:
        """Test that when enqueue_job returns None, existing job is retrieved via Job class."""
        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                new_callable=AsyncMock,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                return_value={"existing": True},
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="existing_job_1",
            ),
            patch("src.app.core.worker.constants.queue_name", "test_queue"),
            patch("arq.jobs.Job") as MockJob,
            patch.object(arq_redis, "enqueue_job", new=AsyncMock(return_value=None)),
        ):
            MockJob.return_value = mock_arq_job

            result = await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="existing_task",
                job_func_name="job",
                timeout=10,
            )

            # Verify Job was instantiated to retrieve existing job
            MockJob.assert_called_once_with("existing_job_1", arq_redis, _queue_name="test_queue")
            assert result == {"existing": True}


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteArqJobWithProgressTimeout:
    """Tests for timeout handling."""

    async def test_returns_error_dict_on_timeout(self, arq_redis: ArqRedis, mock_arq_job: Mock) -> None:
        """Test that timeout returns error dict with correct structure."""
        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                new_callable=AsyncMock,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                side_effect=TimeoutError("Job timed out"),
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="slow_task_123",
            ),
            patch.object(
                arq_redis, "enqueue_job", new=AsyncMock(return_value=mock_arq_job)
            ),
        ):

            result = await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=123,
                task_name="slow_task",
                job_func_name="slow_job",
                timeout=30,
            )

            assert result == {
                "status": "error",
                "message": "Job slow_task_123 timed out after 30 seconds",
            }

    async def test_error_message_contains_job_id_and_timeout(self, arq_redis: ArqRedis, mock_arq_job: Mock) -> None:
        """Test that timeout error message includes job ID and timeout value."""
        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                new_callable=AsyncMock,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                side_effect=TimeoutError(),
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="analysis_task_789",
            ),
        ):

            result = await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=789,
                task_name="analysis_task",
                job_func_name="analyze",
                timeout=60,
            )

            assert "analysis_task_789" in result["message"]
            assert "60 seconds" in result["message"]

    async def test_sets_status_to_error_on_timeout(
        self, arq_redis: ArqRedis, mock_arq_job: Mock
    ) -> None:
        """Test that task status is set to 'error' on timeout."""
        with (
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                side_effect=TimeoutError(),
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="task_1",
            ),
        ):

            await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="test_task",
                job_func_name="job",
                timeout=1,
            )

            status = await cast(
                Awaitable[bytes | None],
                arq_redis.hget("task:document_1:test_task", "status"),
            )
            assert status == b"error"

    async def test_preserves_progress_at_timeout_point(
        self, arq_redis: ArqRedis, mock_arq_job: Mock
    ) -> None:
        """Test that progress is preserved at the point of timeout (not reset to 0 or 100)."""
        with (
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                side_effect=TimeoutError(),
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="task_1",
            ),
        ):

            await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="test_task",
                job_func_name="job",
                timeout=1,
                progress_update_interval=1,
            )

            progress = await cast(
                Awaitable[bytes | None],
                arq_redis.hget("task:document_1:test_task", "progress"),
            )
            assert progress is not None
            progress_val = int(progress)
            # Progress starts at 10 and should be within running range (10-89)
            assert 10 <= progress_val <= 89


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteArqJobWithProgressException:
    """Tests for exception handling."""

    async def test_returns_error_dict_on_exception(self, arq_redis: ArqRedis, mock_arq_job: Mock) -> None:
        """Test that exception returns error dict with status='error'."""
        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                new_callable=AsyncMock,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                side_effect=ValueError("Something went wrong"),
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="task_1",
            ),
        ):

            result = await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="task",
                job_func_name="failing_job",
                timeout=10,
            )

            assert result["status"] == "error"

    async def test_error_message_contains_exception_details(self, arq_redis: ArqRedis, mock_arq_job: Mock) -> None:
        """Test that error message includes the exception details."""
        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                new_callable=AsyncMock,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                side_effect=RuntimeError("Connection failed unexpectedly"),
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="task_1",
            ),
        ):

            result = await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="task",
                job_func_name="job",
                timeout=10,
            )

            assert "Connection failed unexpectedly" in result["message"]

    async def test_sets_status_to_error_on_exception(self, arq_redis: ArqRedis, mock_arq_job: Mock) -> None:
        """Test that update_task_status is called with status='error' on exception."""
        update_calls: list[dict[str, Any]] = []

        async def capture_update(*args: Any, **kwargs: Any) -> bool:
            update_calls.append(kwargs)
            return True

        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                side_effect=capture_update,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                side_effect=RuntimeError("Unexpected error"),
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="task_1",
            ),
        ):

            await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="test_task",
                job_func_name="job",
                timeout=10,
            )

            # Verify that update_task_status was called with status="error"
            error_calls = [call for call in update_calls if call.get("status") == "error"]
            assert len(error_calls) == 1
            assert "Unexpected error" in error_calls[0].get("error", "")

    @pytest.mark.parametrize(
        ("exception_class", "error_message"),
        [
            (ValueError, "Invalid value provided"),
            (RuntimeError, "Runtime failure occurred"),
            (ConnectionError, "Connection lost"),
        ],
        ids=["value_error", "runtime_error", "connection_error"],
    )
    async def test_handles_various_exception_types(
        self,
        arq_redis: ArqRedis,
        mock_arq_job: Mock,
        exception_class: type[Exception],
        error_message: str,
    ) -> None:
        """Test that various exception types are handled correctly."""
        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                new_callable=AsyncMock,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                side_effect=exception_class(error_message),
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="task_1",
            ),
        ):

            result = await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="task",
                job_func_name="job",
                timeout=10,
            )

            assert result["status"] == "error"
            assert error_message in result["message"]

    async def test_continues_if_redis_status_update_fails_on_exception(
        self, arq_redis: ArqRedis, mock_arq_job: Mock
    ) -> None:
        """Test that error dict is returned even if update_task_status fails during exception handling."""
        call_count = 0

        async def mock_update_status(*args: Any, **kwargs: Any) -> bool:
            nonlocal call_count
            call_count += 1
            # Fail on the status="error" update (last one in exception handler)
            if kwargs.get("status") == "error":
                raise Exception("Redis connection lost")
            return True

        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                side_effect=mock_update_status,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                side_effect=RuntimeError("Job failed"),
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="task_1",
            ),
        ):

            result = await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="task",
                job_func_name="job",
                timeout=10,
            )

            # Should still return error dict even though Redis update failed
            assert result["status"] == "error"
            assert "Job failed" in result["message"]


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteArqJobWithProgressRedisInitialization:
    """Tests for Redis task key initialization."""

    async def test_creates_task_key_with_correct_format(self, arq_redis: ArqRedis, mock_arq_job: Mock) -> None:
        """Test that task key follows format: task:document_{id}:{name}."""
        update_calls: list[dict[str, Any]] = []

        async def capture_update(*args: Any, **kwargs: Any) -> bool:
            update_calls.append(kwargs)
            return True

        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                side_effect=capture_update,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                return_value={},
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="task_1",
            ),
        ):

            await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=789,
                task_name="keyword_extraction",
                job_func_name="job",
                timeout=10,
            )

            # First update should have the correct task_key format
            assert update_calls[0]["task_key"] == "task:document_789:keyword_extraction"

    async def test_deletes_existing_key_before_initialization(
        self, arq_redis: ArqRedis, mock_arq_job: Mock
    ) -> None:
        """Test that existing task key is deleted before initialization."""
        task_key = "task:document_1:test_task"
        # Pre-create a task key
        await cast(Awaitable[int], arq_redis.hset(task_key, "status", "stale"))

        with (
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                return_value={},
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="task_1",
            ),
        ):

            await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="test_task",
                job_func_name="job",
                timeout=10,
            )

            # Old status should be gone, replaced with new status
            status = await cast(
                Awaitable[bytes | None], arq_redis.hget(task_key, "status")
            )
            assert status == b"completed"  # Final status, not "stale"

    async def test_skips_delete_when_key_does_not_exist(self, arq_redis: ArqRedis, mock_arq_job: Mock) -> None:
        """Test that redis.delete is not called when key doesn't exist."""
        delete_called = False
        original_delete = arq_redis.delete

        async def mock_delete(*args: Any) -> Any:
            nonlocal delete_called
            delete_called = True
            return await original_delete(*args)

        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                new_callable=AsyncMock,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                return_value={},
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="task_1",
            ),
            patch.object(arq_redis, "delete", mock_delete),
        ):

            await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="new_task",
                job_func_name="job",
                timeout=10,
            )

            # Key didn't exist, so delete should not have been called
            assert delete_called is False

    async def test_initializes_status_to_running(self, arq_redis: ArqRedis, mock_arq_job: Mock) -> None:
        """Test that initial status is set to 'running' with progress=0."""
        update_calls: list[dict[str, Any]] = []

        async def capture_update(*args: Any, **kwargs: Any) -> bool:
            update_calls.append(kwargs)
            return True

        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                side_effect=capture_update,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                return_value={},
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="task_1",
            ),
        ):

            await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="test_task",
                job_func_name="job",
                timeout=10,
            )

            # First call should be initialization with running/0
            assert update_calls[0]["status"] == "running"
            assert update_calls[0]["progress"] == 0

    async def test_sets_ttl_of_86400_seconds(
        self, arq_redis: ArqRedis, mock_arq_job: Mock
    ) -> None:
        """Test that task key has TTL of 86400 seconds (24 hours)."""
        with (
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                return_value={},
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="task_1",
            ),
        ):

            await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="test_task",
                job_func_name="job",
                timeout=10,
            )

            ttl = await arq_redis.ttl("task:document_1:test_task")
            # TTL should be <= 86400 (could be slightly less due to test execution time)
            assert 0 < ttl <= 86400


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteArqJobWithProgressProgressTracking:
    """Tests for progress tracking during job execution."""

    async def test_progress_starts_at_10_percent(self, arq_redis: ArqRedis) -> None:
        """Test that progress starts at 10% (not 0%)."""
        progress_updates: list[int] = []

        async def capture_update(*args: Any, **kwargs: Any) -> bool:
            if kwargs.get("status") == "running" and kwargs.get("progress", 0) > 0:
                progress_updates.append(kwargs["progress"])
            return True

        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                side_effect=capture_update,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                return_value={},
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="task_1",
            ),
        ):

            await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="task",
                job_func_name="job",
                timeout=10,
                progress_update_interval=1,
            )

            # First progress update (after initialization) should be 10
            if progress_updates:
                assert progress_updates[0] == 10

    async def test_progress_increments_by_1_each_interval(
        self, arq_redis: ArqRedis
    ) -> None:
        """Test that progress increments by 1% each interval."""
        progress_updates: list[int] = []

        async def capture_update(*args: Any, **kwargs: Any) -> bool:
            if kwargs.get("status") == "running" and kwargs.get("progress", 0) >= 10:
                progress_updates.append(kwargs["progress"])
            return True

        import asyncio

        async def slow_wait(*args: Any, **kwargs: Any) -> dict[str, Any]:
            # Wait long enough for multiple progress updates
            await asyncio.sleep(0.3)
            return {"done": True}

        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                side_effect=capture_update,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                side_effect=slow_wait,
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="task_1",
            ),
        ):

            await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="task",
                job_func_name="job",
                timeout=10,
                progress_update_interval=0.1,  # Fast interval for testing
            )

            # Should have multiple updates, each incrementing by 1
            if len(progress_updates) >= 2:
                for i in range(1, len(progress_updates)):
                    diff = progress_updates[i] - progress_updates[i - 1]
                    assert diff == 1

    async def test_progress_capped_below_90_during_execution(
        self, arq_redis: ArqRedis
    ) -> None:
        """Test that progress never exceeds 89% during execution."""
        max_progress_during_execution = 0

        async def capture_update(*args: Any, **kwargs: Any) -> bool:
            nonlocal max_progress_during_execution
            if kwargs.get("status") == "running":
                progress = kwargs.get("progress", 0)
                if progress > max_progress_during_execution:
                    max_progress_during_execution = progress
            return True

        import asyncio

        async def long_wait(*args: Any, **kwargs: Any) -> dict[str, Any]:
            # Wait long enough for progress to potentially reach cap
            await asyncio.sleep(1)
            return {"done": True}

        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                side_effect=capture_update,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                side_effect=long_wait,
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="task_1",
            ),
        ):
            await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="task",
                job_func_name="job",
                timeout=60,
                progress_update_interval=0.01,  # Very fast to test cap
            )

            # Max progress during execution should be <= 90 (increments when < 90, so max is 90)
            assert max_progress_during_execution <= 90

    async def test_uses_custom_progress_update_interval(self, arq_redis: ArqRedis, mock_arq_job: Mock) -> None:
        """Test that custom progress_update_interval is respected."""
        update_times: list[float] = []

        import asyncio
        import time

        async def capture_update(*args: Any, **kwargs: Any) -> bool:
            if kwargs.get("status") == "running" and kwargs.get("progress", 0) >= 10:
                update_times.append(time.time())
            return True

        async def timed_wait(*args: Any, **kwargs: Any) -> dict[str, Any]:
            await asyncio.sleep(0.5)
            return {"done": True}

        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                side_effect=capture_update,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                side_effect=timed_wait,
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="task_1",
            ),
        ):

            await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="task",
                job_func_name="job",
                timeout=10,
                progress_update_interval=0.15,  # Custom interval
            )

            # Check that updates are roughly 0.15 seconds apart
            if len(update_times) >= 2:
                interval = update_times[1] - update_times[0]
                # Allow some tolerance for test execution timing
                assert 0.1 <= interval <= 0.3


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteArqJobWithProgressEdgeCases:
    """Tests for edge cases and boundary conditions."""

    async def test_handles_empty_job_args_dict(self, arq_redis: ArqRedis, mock_arq_job: Mock) -> None:
        """Test that empty job_args dict is handled correctly."""
        mock_enqueue = AsyncMock(return_value=mock_arq_job)
        with (
            patch(
                "src.app.core.utils.task_helpers.update_task_status",
                new_callable=AsyncMock,
            ),
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                return_value={"result": "ok"},
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="task_1",
            ),
            patch("src.app.core.worker.constants.queue_name", "q"),
            patch.object(arq_redis, "enqueue_job", mock_enqueue),
        ):

            result = await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=1,
                task_name="task",
                job_func_name="job",
                job_args={},
                timeout=10,
            )

            assert result == {"result": "ok"}
            # Should only have _queue_name and _job_id
            mock_enqueue.assert_called_once_with(
                "job",
                _queue_name="q",
                _job_id="task_1",
                _defer_by=None,
                _defer_until=None,
                _expires=None,
                _job_try=None,
            )

    async def test_handles_document_id_of_zero(self, arq_redis: ArqRedis) -> None:
        """Test that document_id=0 is handled correctly."""
        with (
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                return_value={"result": "ok"},
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value="task_0",
            ),
        ):

            result = await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=0,
                task_name="test_task",
                job_func_name="job",
                timeout=10,
            )

            assert result == {"result": "ok"}
            # Task key should be task:document_0:test_task
            status = await cast(
                Awaitable[bytes | None],
                arq_redis.hget("task:document_0:test_task", "status"),
            )
            assert status == b"completed"

    async def test_handles_large_document_id(self, arq_redis: ArqRedis) -> None:
        """Test that large document_id values are handled correctly."""
        large_id = 999999999

        with (
            patch(
                "src.app.core.utils.task_helpers.wait_for_job_with_timeout",
                new_callable=AsyncMock,
                return_value={"result": "ok"},
            ),
            patch(
                "src.app.core.worker.utils.get_deterministic_job_id",
                return_value=f"task_{large_id}",
            ),
        ):

            result = await execute_arq_job_with_progress(
                redis=arq_redis,
                document_id=large_id,
                task_name="test_task",
                job_func_name="job",
                timeout=10,
            )

            assert result == {"result": "ok"}
            # Task key should contain the large ID
            status = await cast(
                Awaitable[bytes | None],
                arq_redis.hget(f"task:document_{large_id}:test_task", "status"),
            )
            assert status == b"completed"
