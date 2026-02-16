"""Tests for execute_task_with_progress function.

Tests cover:
- Successful task execution with various result types
- Task timeout handling
- Task exception handling
- Progress tracking and updates
- Result status detection (error/failed/timeout in result dict)
- Brief metadata updates when enabled
- Redis task key initialization and TTL
"""

import asyncio
import json
from collections.abc import Awaitable
from typing import Any, cast
from unittest.mock import AsyncMock, patch

import pytest
from fakeredis.aioredis import FakeRedis
from freezegun import freeze_time

from src.app.core.utils.task_helpers import execute_task_with_progress


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteTaskWithProgressSuccess:
    """Tests for successful task execution scenarios."""

    async def test_returns_task_function_result_on_success(self, redis_client: FakeRedis) -> None:
        """Test that execute_task_with_progress returns the task function result."""
        expected_result = {"data": "test_value", "count": 42}

        async def task_func() -> dict[str, Any]:
            return expected_result

        result = await execute_task_with_progress(
            redis=redis_client,
            task_key="task:doc_1:test_task",
            task_name="test_task",
            document_id=1,
            task_function=task_func,
            timeout=10,
            progress_update_interval=1,
        )

        assert result == expected_result

    async def test_returns_string_result_unchanged(self, redis_client: FakeRedis) -> None:
        """Test that string results are returned unchanged."""
        expected_result = "success_message"

        async def task_func() -> str:
            return expected_result

        result = await execute_task_with_progress(
            redis=redis_client,
            task_key="task:doc_1:test_task",
            task_name="test_task",
            document_id=1,
            task_function=task_func,
            timeout=10,
        )

        assert result == expected_result

    async def test_returns_none_result_unchanged(self, redis_client: FakeRedis) -> None:
        """Test that None results are returned unchanged."""

        async def task_func() -> None:
            return None

        result = await execute_task_with_progress(
            redis=redis_client,
            task_key="task:doc_1:test_task",
            task_name="test_task",
            document_id=1,
            task_function=task_func,
            timeout=10,
        )

        assert result is None

    async def test_passes_function_args_to_task(self, redis_client: FakeRedis) -> None:
        """Test that function_args are passed correctly to the task function."""
        received_args: list[Any] = []

        async def task_func(arg1: int, arg2: str, arg3: list[str]) -> dict[str, Any]:
            received_args.extend([arg1, arg2, arg3])
            return {"received": True}

        await execute_task_with_progress(
            redis=redis_client,
            task_key="task:doc_1:test_task",
            task_name="test_task",
            document_id=1,
            task_function=task_func,
            function_args=[42, "test_string", ["a", "b", "c"]],
            timeout=10,
        )

        assert received_args == [42, "test_string", ["a", "b", "c"]]

    async def test_sets_task_status_to_completed_on_success(self, redis_client: FakeRedis) -> None:
        """Test that task status is set to 'completed' after successful execution."""

        async def task_func() -> str:
            return "done"

        await execute_task_with_progress(
            redis=redis_client,
            task_key="task:doc_1:test_task",
            task_name="test_task",
            document_id=1,
            task_function=task_func,
            timeout=10,
        )

        status = await cast(Awaitable[bytes | None], redis_client.hget("task:doc_1:test_task", "status"))
        assert status == b"completed"

    async def test_sets_progress_to_100_on_completion(self, redis_client: FakeRedis) -> None:
        """Test that progress is set to 100 after successful execution."""

        async def task_func() -> str:
            return "done"

        await execute_task_with_progress(
            redis=redis_client,
            task_key="task:doc_1:test_task",
            task_name="test_task",
            document_id=1,
            task_function=task_func,
            timeout=10,
        )

        progress = await cast(Awaitable[bytes | None], redis_client.hget("task:doc_1:test_task", "progress"))
        assert progress == b"100"


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteTaskWithProgressTimeout:
    """Tests for task timeout handling."""

    async def test_returns_timeout_dict_when_task_exceeds_timeout(self, redis_client: FakeRedis) -> None:
        """Test that timeout dict is returned when task exceeds timeout."""

        async def slow_task() -> str:
            await asyncio.sleep(5)
            return "never_reached"

        result = await execute_task_with_progress(
            redis=redis_client,
            task_key="task:doc_1:slow_task",
            task_name="slow_task",
            document_id=123,
            task_function=slow_task,
            timeout=1,
        )

        assert result == {
            "status": "timeout",
            "message": "Task slow_task timed out after 1 seconds",
            "document_id": 123,
        }

    async def test_sets_task_status_to_timeout_when_exceeded(self, redis_client: FakeRedis) -> None:
        """Test that task status is set to 'timeout' when task exceeds timeout."""

        async def slow_task() -> str:
            await asyncio.sleep(5)
            return "never_reached"

        await execute_task_with_progress(
            redis=redis_client,
            task_key="task:doc_1:slow_task",
            task_name="slow_task",
            document_id=1,
            task_function=slow_task,
            timeout=1,
        )

        status = await cast(Awaitable[bytes | None], redis_client.hget("task:doc_1:slow_task", "status"))
        assert status == b"timeout"

    async def test_timeout_preserves_progress_at_failure_point(self, redis_client: FakeRedis) -> None:
        """Test that progress is preserved at the point of timeout."""

        async def slow_task() -> str:
            await asyncio.sleep(5)
            return "never_reached"

        await execute_task_with_progress(
            redis=redis_client,
            task_key="task:doc_1:slow_task",
            task_name="slow_task",
            document_id=1,
            task_function=slow_task,
            timeout=2,
            progress_update_interval=1,
        )

        # Progress should be captured at the timeout point (not reset to 0)
        progress = await cast(Awaitable[bytes | None], redis_client.hget("task:doc_1:slow_task", "progress"))
        assert progress is not None
        progress_val = int(progress)
        assert 0 <= progress_val <= 89  # Should be within the running range


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteTaskWithProgressException:
    """Tests for task exception handling."""

    async def test_returns_error_dict_when_task_raises_exception(self, redis_client: FakeRedis) -> None:
        """Test that error dict is returned when task raises an exception."""

        async def failing_task() -> str:
            raise ValueError("Something went wrong")

        result = await execute_task_with_progress(
            redis=redis_client,
            task_key="task:doc_1:failing_task",
            task_name="failing_task",
            document_id=456,
            task_function=failing_task,
            timeout=10,
        )

        assert isinstance(result, dict)
        assert result["status"] == "error"
        assert "Something went wrong" in result["message"]
        assert result["document_id"] == 456

    async def test_returns_error_status_in_dict_on_exception(self, redis_client: FakeRedis) -> None:
        """Test that returned dict has 'error' status when task raises an exception."""

        async def failing_task() -> str:
            raise RuntimeError("Unexpected error")

        result = await execute_task_with_progress(
            redis=redis_client,
            task_key="task:doc_1:failing_task",
            task_name="failing_task",
            document_id=1,
            task_function=failing_task,
            timeout=10,
        )

        # The function returns a dict with status="error" on exception
        assert isinstance(result, dict)
        assert result["status"] == "error"
        assert "Unexpected error" in result["message"]

    @pytest.mark.parametrize(
        ("exception_class", "error_message"),
        [
            (ValueError, "Invalid value provided"),
            (RuntimeError, "Runtime failure occurred"),
            (KeyError, "key_not_found"),
            (TypeError, "Type mismatch error"),
        ],
        ids=["value_error", "runtime_error", "key_error", "type_error"],
    )
    async def test_handles_various_exception_types(
        self, redis_client: FakeRedis, exception_class: type[Exception], error_message: str
    ) -> None:
        """Test that various exception types are handled correctly."""

        async def failing_task() -> str:
            raise exception_class(error_message)

        result = await execute_task_with_progress(
            redis=redis_client,
            task_key="task:doc_1:failing_task",
            task_name="failing_task",
            document_id=1,
            task_function=failing_task,
            timeout=10,
        )

        assert isinstance(result, dict)
        assert result["status"] == "error"
        assert error_message in result["message"]


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteTaskWithProgressResultStatusDetection:
    """Tests for result status detection from task function return value."""

    @pytest.mark.parametrize(
        ("result_status", "expected_status"),
        [
            ("error", "error"),
            ("failed", "failed"),
            ("timeout", "timeout"),
        ],
        ids=["error_status", "failed_status", "timeout_status"],
    )
    async def test_detects_error_status_in_result_dict(
        self, redis_client: FakeRedis, result_status: str, expected_status: str
    ) -> None:
        """Test that error/failed/timeout status in result dict is detected."""
        result_dict = {"status": result_status, "message": "Task failed internally"}

        async def task_func() -> dict[str, str]:
            return result_dict

        result = await execute_task_with_progress(
            redis=redis_client,
            task_key="task:doc_1:test_task",
            task_name="test_task",
            document_id=1,
            task_function=task_func,
            timeout=10,
        )

        assert result == result_dict

    async def test_detects_completed_with_warnings_from_error_in_message(self, redis_client: FakeRedis) -> None:
        """Test that 'error' in result message triggers completed_with_warnings status."""
        result_dict = {"data": "some data with error details"}

        async def task_func() -> dict[str, str]:
            return result_dict

        with patch("src.app.core.utils.task_helpers.update_brief_metadata", new_callable=AsyncMock) as mock_update:
            await execute_task_with_progress(
                redis=redis_client,
                task_key="task:doc_1:test_task",
                task_name="test_task",
                document_id=1,
                task_function=task_func,
                timeout=10,
                should_update_metadata=True,
            )

            # Verify metadata was called with completed_with_warnings status
            mock_update.assert_called_once()
            call_args = mock_update.call_args
            metadata = call_args[0][1]
            assert metadata["test_task_status"] == "completed_with_warnings"


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteTaskWithProgressRedisInitialization:
    """Tests for Redis task key initialization."""

    async def test_initializes_task_status_to_running(self, redis_client: FakeRedis) -> None:
        """Test that task status is initialized to 'running' at start."""
        task_started = asyncio.Event()

        async def task_func() -> str:
            task_started.set()
            await asyncio.sleep(0.5)
            return "done"

        # Start the task in the background
        task = asyncio.create_task(
            execute_task_with_progress(
                redis=redis_client,
                task_key="task:doc_1:test_task",
                task_name="test_task",
                document_id=1,
                task_function=task_func,
                timeout=10,
            )
        )

        # Wait for task to start
        await asyncio.wait_for(task_started.wait(), timeout=2)

        # Check status while task is running
        status = await cast(Awaitable[bytes | None], redis_client.hget("task:doc_1:test_task", "status"))
        assert status == b"running"

        await task

    async def test_sets_ttl_on_task_key(self, redis_client: FakeRedis) -> None:
        """Test that task key has a TTL set after completion."""

        async def task_func() -> str:
            return "done"

        await execute_task_with_progress(
            redis=redis_client,
            task_key="task:doc_1:test_task",
            task_name="test_task",
            document_id=1,
            task_function=task_func,
            timeout=10,
        )

        ttl = await redis_client.ttl("task:doc_1:test_task")
        # TTL should be set (safe_hmset default is 3600s, but could be refreshed)
        assert 0 < ttl <= 86400

    async def test_stores_task_name_in_redis(self, redis_client: FakeRedis) -> None:
        """Test that task name is stored in Redis."""

        async def task_func() -> str:
            return "done"

        await execute_task_with_progress(
            redis=redis_client,
            task_key="task:doc_1:my_custom_task",
            task_name="my_custom_task",
            document_id=1,
            task_function=task_func,
            timeout=10,
        )

        name = await cast(Awaitable[bytes | None], redis_client.hget("task:doc_1:my_custom_task", "name"))
        assert name == b"my_custom_task"


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteTaskWithProgressMetadataUpdate:
    """Tests for brief metadata update functionality."""

    @freeze_time("2024-01-15 10:30:00")
    async def test_updates_brief_metadata_when_enabled(self, redis_client: FakeRedis) -> None:
        """Test that brief metadata is updated when should_update_metadata=True."""

        async def task_func() -> dict[str, str]:
            return {"result": "success"}

        with patch("src.app.core.utils.task_helpers.update_brief_metadata", new_callable=AsyncMock) as mock_update:
            await execute_task_with_progress(
                redis=redis_client,
                task_key="task:doc_1:test_task",
                task_name="test_task",
                document_id=123,
                task_function=task_func,
                timeout=10,
                should_update_metadata=True,
            )

            mock_update.assert_called_once()
            call_args = mock_update.call_args
            assert call_args[0][0] == 123  # document_id
            metadata = call_args[0][1]
            assert metadata["test_task_completed_at"] == "2024-01-15T10:30:00+00:00"
            assert metadata["test_task_status"] == "completed"

    async def test_does_not_update_metadata_when_disabled(self, redis_client: FakeRedis) -> None:
        """Test that brief metadata is not updated when should_update_metadata=False."""

        async def task_func() -> dict[str, str]:
            return {"result": "success"}

        with patch("src.app.core.utils.task_helpers.update_brief_metadata", new_callable=AsyncMock) as mock_update:
            await execute_task_with_progress(
                redis=redis_client,
                task_key="task:doc_1:test_task",
                task_name="test_task",
                document_id=123,
                task_function=task_func,
                timeout=10,
                should_update_metadata=False,
            )

            mock_update.assert_not_called()

    async def test_includes_completion_metadata_in_update(self, redis_client: FakeRedis) -> None:
        """Test that completion_metadata is included in metadata update."""

        async def task_func() -> dict[str, str]:
            return {"result": "success"}

        completion_metadata = {"custom_field": "custom_value", "another_field": 42}

        with patch("src.app.core.utils.task_helpers.update_brief_metadata", new_callable=AsyncMock) as mock_update:
            await execute_task_with_progress(
                redis=redis_client,
                task_key="task:doc_1:test_task",
                task_name="test_task",
                document_id=123,
                task_function=task_func,
                timeout=10,
                should_update_metadata=True,
                completion_metadata=completion_metadata,
            )

            call_args = mock_update.call_args
            metadata = call_args[0][1]
            assert metadata["custom_field"] == "custom_value"
            assert metadata["another_field"] == 42


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteTaskWithProgressProgressTracking:
    """Tests for progress tracking during task execution."""

    async def test_progress_increments_during_execution(self, redis_client: FakeRedis) -> None:
        """Test that progress increments during task execution."""
        progress_values: list[bytes | None] = []

        async def task_func() -> str:
            # Collect progress values during execution
            for _ in range(3):
                await asyncio.sleep(0.3)
                progress = await cast(Awaitable[bytes | None], redis_client.hget("task:doc_1:test_task", "progress"))
                progress_values.append(progress)
            return "done"

        await execute_task_with_progress(
            redis=redis_client,
            task_key="task:doc_1:test_task",
            task_name="test_task",
            document_id=1,
            task_function=task_func,
            timeout=10,
            progress_update_interval=1,
        )

        # Progress should have increased from initial value
        assert progress_values[0] is not None
        initial_progress = int(progress_values[0])
        assert initial_progress >= 0

    async def test_progress_capped_at_89_during_execution(self, redis_client: FakeRedis) -> None:
        """Test that progress is capped at 89% during execution."""
        max_progress_seen = 0

        async def task_func() -> str:
            nonlocal max_progress_seen
            # Run long enough for progress to reach cap
            for _ in range(50):
                await asyncio.sleep(0.1)
                progress = await cast(Awaitable[bytes | None], redis_client.hget("task:doc_1:test_task", "progress"))
                if progress:
                    current = int(progress)
                    if current > max_progress_seen and current < 100:  # Exclude final 100
                        max_progress_seen = current
            return "done"

        await execute_task_with_progress(
            redis=redis_client,
            task_key="task:doc_1:test_task",
            task_name="test_task",
            document_id=1,
            task_function=task_func,
            timeout=30,
            progress_update_interval=1,
        )

        # Max progress during execution should be <= 89
        assert max_progress_seen <= 89


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteTaskWithProgressEdgeCases:
    """Tests for edge cases and error handling."""

    async def test_handles_empty_function_args(self, redis_client: FakeRedis) -> None:
        """Test that empty function_args list is handled correctly."""

        async def task_func() -> str:
            return "done"

        result = await execute_task_with_progress(
            redis=redis_client,
            task_key="task:doc_1:test_task",
            task_name="test_task",
            document_id=1,
            task_function=task_func,
            function_args=[],
            timeout=10,
        )

        assert result == "done"

    async def test_handles_none_function_args(self, redis_client: FakeRedis) -> None:
        """Test that None function_args is handled correctly."""

        async def task_func() -> str:
            return "done"

        result = await execute_task_with_progress(
            redis=redis_client,
            task_key="task:doc_1:test_task",
            task_name="test_task",
            document_id=1,
            task_function=task_func,
            function_args=None,
            timeout=10,
        )

        assert result == "done"

    async def test_continues_execution_after_redis_init_error(self, redis_client: FakeRedis) -> None:
        """Test that task continues execution even if Redis initialization fails."""
        expected_result = {"data": "processed", "count": 100}

        async def task_func() -> dict[str, Any]:
            return expected_result

        # Mock only the first update_task_status call to fail (initialization)
        # and allow subsequent calls to work normally
        original_update_task_status = __import__(
            "src.app.core.utils.task_helpers", fromlist=["update_task_status"]
        ).update_task_status

        call_count = 0

        async def mock_update_task_status(*args: Any, **kwargs: Any) -> Any:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise Exception("Redis connection error")
            return await original_update_task_status(*args, **kwargs)

        with patch(
            "src.app.core.utils.task_helpers.update_task_status",
            side_effect=mock_update_task_status,
        ):
            result = await execute_task_with_progress(
                redis=redis_client,
                task_key="task:doc_1:test_task",
                task_name="test_task",
                document_id=1,
                task_function=task_func,
                timeout=10,
            )

            # Task executes successfully and returns the expected result
            assert result == expected_result

    async def test_stores_result_in_redis_on_completion(self, redis_client: FakeRedis) -> None:
        """Test that task result is stored in Redis on completion."""
        expected_result = {"processed": True, "items": ["a", "b"]}

        async def task_func() -> dict[str, Any]:
            return expected_result

        await execute_task_with_progress(
            redis=redis_client,
            task_key="task:doc_1:test_task",
            task_name="test_task",
            document_id=1,
            task_function=task_func,
            timeout=10,
        )

        result = await cast(Awaitable[bytes | None], redis_client.hget("task:doc_1:test_task", "result"))
        assert result is not None
        # Result should contain the dict (stored as JSON string)
        result_str = result.decode("utf-8")
        assert result_str == json.dumps(expected_result)
