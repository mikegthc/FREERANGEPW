"""Tests for execute_batch_tasks_with_progress function.

Tests cover:
- Successful batch processing with various result types
- Empty items handling (early return)
- Item result categorization (completed, skipped, failed, error)
- Exception handling during item processing
- Concurrency control via semaphore
- Progress tracking and updates
- Redis task key initialization and TTL
- Brief metadata updates with stats
- Item identification (id attribute vs builtin id)
"""

import asyncio
from collections.abc import Awaitable
from typing import Any, cast
from unittest.mock import AsyncMock, patch

import pytest
from fakeredis.aioredis import FakeRedis
from freezegun import freeze_time

from src.app.core.utils.task_helpers import execute_batch_tasks_with_progress


class MockItem:
    """Test item with id attribute."""

    def __init__(self, item_id: int) -> None:
        self.id = item_id


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteBatchTasksSuccess:
    """Tests for successful batch task execution scenarios."""

    async def test_returns_completed_status_with_correct_structure(self, redis_client: FakeRedis) -> None:
        """Test that result has correct structure: status, document_id, stats, results."""
        items = [MockItem(1), MockItem(2)]
        expected = {
            "status": "completed",
            "document_id": 123,
            "stats": {"total": 2, "completed": 2, "failed": 0, "skipped": 0},
            "results": {
                "item_1": {"status": "completed", "item_id": 1, "result": {"data": "processed_1"}},
                "item_2": {"status": "completed", "item_id": 2, "result": {"data": "processed_2"}},
            },
        }

        async def process_func(item: MockItem) -> dict[str, Any]:
            return {"data": f"processed_{item.id}"}

        result = await execute_batch_tasks_with_progress(
            redis=redis_client,
            document_id=123,
            task_name="test_task",
            items=items,
            process_item_func=process_func,
        )

        assert result == expected

    async def test_processes_all_items_and_returns_correct_stats(self, redis_client: FakeRedis) -> None:
        """Test that all items are processed and stats reflect completion."""
        items = [MockItem(1), MockItem(2), MockItem(3)]
        processed_ids: list[int] = []
        expected = {
            "status": "completed",
            "document_id": 1,
            "stats": {"total": 3, "completed": 3, "failed": 0, "skipped": 0},
            "results": {
                "item_1": {"status": "completed", "item_id": 1, "result": {"result": "ok"}},
                "item_2": {"status": "completed", "item_id": 2, "result": {"result": "ok"}},
                "item_3": {"status": "completed", "item_id": 3, "result": {"result": "ok"}},
            },
        }

        async def process_func(item: MockItem) -> dict[str, Any]:
            processed_ids.append(item.id)
            return {"result": "ok"}

        result = await execute_batch_tasks_with_progress(
            redis=redis_client,
            document_id=1,
            task_name="batch_test",
            items=items,
            process_item_func=process_func,
        )

        assert sorted(processed_ids) == [1, 2, 3]
        assert result == expected


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteBatchTasksEmptyItems:
    """Tests for empty items list handling."""

    async def test_returns_no_items_status_when_items_empty(self, redis_client: FakeRedis) -> None:
        """Test that empty items list returns early with no_items status."""

        async def process_func(item: MockItem) -> dict[str, Any]:
            raise AssertionError("Should not be called")

        result = await execute_batch_tasks_with_progress(
            redis=redis_client,
            document_id=456,
            task_name="empty_test",
            items=[],
            process_item_func=process_func,
            item_name="competitor",
        )

        assert result == {"status": "no_competitors", "document_id": 456}

    async def test_uses_item_name_in_no_items_status(self, redis_client: FakeRedis) -> None:
        """Test that item_name is used in the status message."""

        async def process_func(item: MockItem) -> dict[str, Any]:
            return {}

        result = await execute_batch_tasks_with_progress(
            redis=redis_client,
            document_id=1,
            task_name="test",
            items=[],
            process_item_func=process_func,
            item_name="page",
        )

        assert result == {"status": "no_pages", "document_id": 1}


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteBatchTasksItemResults:
    """Tests for item result categorization."""

    async def test_counts_skipped_items_correctly(self, redis_client: FakeRedis) -> None:
        """Test that items returning status=skipped increment skipped counter."""
        items = [MockItem(1), MockItem(2), MockItem(3)]

        async def process_func(item: MockItem) -> dict[str, Any]:
            if item.id == 2:
                return {"status": "skipped", "reason": "already processed"}
            return {"data": "ok"}

        result = await execute_batch_tasks_with_progress(
            redis=redis_client,
            document_id=1,
            task_name="test",
            items=items,
            process_item_func=process_func,
        )

        assert result == {
            "status": "completed",
            "document_id": 1,
            "stats": {"total": 3, "completed": 2, "failed": 0, "skipped": 1},
            "results": {
                "item_1": {"status": "completed", "item_id": 1, "result": {"data": "ok"}},
                "item_2": {"status": "skipped", "reason": "already processed"},
                "item_3": {"status": "completed", "item_id": 3, "result": {"data": "ok"}},
            },
        }

    @pytest.mark.parametrize(
        ("status_value",),
        [("error",), ("failed",)],
        ids=["error_status", "failed_status"],
    )
    async def test_counts_failed_items_from_status(self, redis_client: FakeRedis, status_value: str) -> None:
        """Test that items returning status=error or status=failed increment failed counter."""
        items = [MockItem(1), MockItem(2)]

        async def process_func(item: MockItem) -> dict[str, Any]:
            if item.id == 1:
                return {"status": status_value, "message": "processing failed"}
            return {"data": "ok"}

        result = await execute_batch_tasks_with_progress(
            redis=redis_client,
            document_id=1,
            task_name="test",
            items=items,
            process_item_func=process_func,
        )

        assert result == {
            "document_id": 1,
            "results": {
                "item_1": {"message": "processing failed", "status": status_value},
                "item_2": {
                    "item_id": 2,
                    "result": {"data": "ok"},
                    "status": "completed",
                },
            },
            "stats": {"completed": 1, "failed": 1, "skipped": 0, "total": 2},
            "status": "completed",
        }

    async def test_handles_mixed_results_correctly(self, redis_client: FakeRedis) -> None:
        """Test processing items with mix of completed, skipped, and failed results."""
        items = [MockItem(1), MockItem(2), MockItem(3), MockItem(4)]

        async def process_func(item: MockItem) -> dict[str, Any]:
            if item.id == 1:
                return {"data": "success"}  # completed
            elif item.id == 2:
                return {"status": "skipped"}  # skipped
            elif item.id == 3:
                return {"status": "error", "message": "failed"}  # failed
            else:
                return {"status": "completed", "data": "explicit"}  # completed (explicit)

        result = await execute_batch_tasks_with_progress(
            redis=redis_client,
            document_id=1,
            task_name="test",
            items=items,
            process_item_func=process_func,
        )

        assert result == {
            "document_id": 1,
            "results": {
                "item_1": {"item_id": 1, "result": {"data": "success"}, "status": "completed"},
                "item_2": {"status": "skipped"},
                "item_3": {"message": "failed", "status": "error"},
                "item_4": {"item_id": 4, "result": {"data": "explicit", "status": "completed"}, "status": "completed"},
            },
            "stats": {"completed": 2, "failed": 1, "skipped": 1, "total": 4},
            "status": "completed",
        }


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteBatchTasksExceptionHandling:
    """Tests for exception handling during item processing."""

    async def test_catches_exception_and_counts_as_failed(self, redis_client: FakeRedis) -> None:
        """Test that exceptions are caught and item counted as failed."""
        items = [MockItem(1), MockItem(2)]

        async def process_func(item: MockItem) -> dict[str, Any]:
            if item.id == 1:
                raise ValueError("Processing error")
            return {"data": "ok"}

        result = await execute_batch_tasks_with_progress(
            redis=redis_client,
            document_id=1,
            task_name="test",
            items=items,
            process_item_func=process_func,
        )

        assert result["stats"]["failed"] == 1
        assert result["stats"]["completed"] == 1

    async def test_includes_error_message_in_result_when_exception(self, redis_client: FakeRedis) -> None:
        """Test that exception message is captured in results dict."""
        items = [MockItem(99)]

        async def process_func(item: MockItem) -> dict[str, Any]:
            raise RuntimeError("Something went wrong")

        result = await execute_batch_tasks_with_progress(
            redis=redis_client,
            document_id=1,
            task_name="test",
            items=items,
            process_item_func=process_func,
            item_name="item",
        )

        item_result = result["results"]["item_99"]
        assert item_result["status"] == "error"
        assert item_result["message"] == "Something went wrong"
        assert item_result["item_id"] == 99

    async def test_continues_processing_other_items_after_exception(self, redis_client: FakeRedis) -> None:
        """Test that other items are still processed after one throws exception."""
        items = [MockItem(1), MockItem(2), MockItem(3)]
        processed_ids: list[int] = []

        async def process_func(item: MockItem) -> dict[str, Any]:
            if item.id == 2:
                raise Exception("Fail for item 2")
            processed_ids.append(item.id)
            return {"ok": True}

        result = await execute_batch_tasks_with_progress(
            redis=redis_client,
            document_id=1,
            task_name="test",
            items=items,
            process_item_func=process_func,
            concurrency_limit=1,  # Sequential to verify order
        )

        assert result["stats"]["completed"] == 2
        assert result["stats"]["failed"] == 1
        assert 1 in processed_ids
        assert 3 in processed_ids


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteBatchTasksConcurrency:
    """Tests for concurrency control."""

    async def test_respects_concurrency_limit(self, redis_client: FakeRedis) -> None:
        """Test that concurrency limit restricts parallel execution."""
        items = [MockItem(i) for i in range(5)]
        max_concurrent = 0
        current_concurrent = 0
        lock = asyncio.Lock()

        async def process_func(item: MockItem) -> dict[str, Any]:
            nonlocal max_concurrent, current_concurrent
            async with lock:
                current_concurrent += 1
                if current_concurrent > max_concurrent:
                    max_concurrent = current_concurrent
            await asyncio.sleep(0.1)  # Simulate work
            async with lock:
                current_concurrent -= 1
            return {"done": True}

        await execute_batch_tasks_with_progress(
            redis=redis_client,
            document_id=1,
            task_name="test",
            items=items,
            process_item_func=process_func,
            concurrency_limit=2,
        )

        assert max_concurrent == 2

    async def test_uses_default_concurrency_of_5(self, redis_client: FakeRedis) -> None:
        """Test that default concurrency limit is 5."""
        items = [MockItem(i) for i in range(10)]
        max_concurrent = 0
        current_concurrent = 0
        lock = asyncio.Lock()

        async def process_func(item: MockItem) -> dict[str, Any]:
            nonlocal max_concurrent, current_concurrent
            async with lock:
                current_concurrent += 1
                if current_concurrent > max_concurrent:
                    max_concurrent = current_concurrent
            await asyncio.sleep(0.05)
            async with lock:
                current_concurrent -= 1
            return {"done": True}

        await execute_batch_tasks_with_progress(
            redis=redis_client,
            document_id=1,
            task_name="test",
            items=items,
            process_item_func=process_func,
        )

        assert max_concurrent == 5

    async def test_concurrency_limit_capped_to_items_count(self, redis_client: FakeRedis) -> None:
        """Test that concurrency is capped to items count when items < limit."""
        items = [MockItem(1), MockItem(2)]  # Only 2 items
        max_concurrent = 0
        current_concurrent = 0
        lock = asyncio.Lock()

        async def process_func(item: MockItem) -> dict[str, Any]:
            nonlocal max_concurrent, current_concurrent
            async with lock:
                current_concurrent += 1
                if current_concurrent > max_concurrent:
                    max_concurrent = current_concurrent
            await asyncio.sleep(0.05)
            async with lock:
                current_concurrent -= 1
            return {"done": True}

        await execute_batch_tasks_with_progress(
            redis=redis_client,
            document_id=1,
            task_name="test",
            items=items,
            process_item_func=process_func,
            concurrency_limit=10,  # Higher than items count
        )

        assert max_concurrent == 2


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteBatchTasksProgressTracking:
    """Tests for progress tracking during batch execution."""

    async def test_initializes_progress_to_zero(self, redis_client: FakeRedis) -> None:
        """Test that initial progress is set to 0."""
        items = [MockItem(1)]
        progress_at_start: int | None = None

        async def process_func(item: MockItem) -> dict[str, Any]:
            nonlocal progress_at_start
            # Capture progress at processing time (should be 20 after init)
            return {"done": True}

        with patch("src.app.core.utils.task_helpers.update_task_status", new_callable=AsyncMock) as mock_status:
            await execute_batch_tasks_with_progress(
                redis=redis_client,
                document_id=1,
                task_name="test",
                items=items,
                process_item_func=process_func,
            )

            # First call should have progress=0
            first_call = mock_status.call_args_list[0]
            assert first_call.kwargs["progress"] == 0

    async def test_updates_progress_to_20_after_finding_items(self, redis_client: FakeRedis) -> None:
        """Test that progress is set to 20 after counting items."""
        items = [MockItem(1), MockItem(2)]

        async def process_func(item: MockItem) -> dict[str, Any]:
            return {"done": True}

        with patch("src.app.core.utils.task_helpers.update_task_status", new_callable=AsyncMock) as mock_status:
            await execute_batch_tasks_with_progress(
                redis=redis_client,
                document_id=1,
                task_name="test",
                items=items,
                process_item_func=process_func,
            )

            # Second call should have progress=20
            second_call = mock_status.call_args_list[1]
            assert second_call.kwargs["progress"] == 20

    async def test_progress_capped_at_90_during_processing(self, redis_client: FakeRedis) -> None:
        """Test that progress during processing doesn't exceed 90."""
        items = [MockItem(i) for i in range(10)]

        async def process_func(item: MockItem) -> dict[str, Any]:
            return {"done": True}

        with patch("src.app.core.utils.task_helpers.update_task_status", new_callable=AsyncMock) as mock_status:
            await execute_batch_tasks_with_progress(
                redis=redis_client,
                document_id=1,
                task_name="test",
                items=items,
                process_item_func=process_func,
                concurrency_limit=1,  # Sequential for predictable progress
            )

            # Check all calls except first (init) and last (completion)
            for call_item in mock_status.call_args_list[2:-1]:
                progress = call_item.kwargs.get("progress", 0)
                assert progress <= 90

    async def test_progress_set_to_100_on_completion(self, redis_client: FakeRedis) -> None:
        """Test that final progress is set to 100."""
        items = [MockItem(1)]

        async def process_func(item: MockItem) -> dict[str, Any]:
            return {"done": True}

        with patch("src.app.core.utils.task_helpers.update_task_status", new_callable=AsyncMock) as mock_status:
            await execute_batch_tasks_with_progress(
                redis=redis_client,
                document_id=1,
                task_name="test",
                items=items,
                process_item_func=process_func,
            )

            # Last call should have progress=100 and status=completed
            last_call = mock_status.call_args_list[-1]
            assert last_call.kwargs["progress"] == 100
            assert last_call.kwargs["status"] == "completed"


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteBatchTasksRedisInitialization:
    """Tests for Redis task key initialization."""

    async def test_creates_task_key_with_correct_format(self, redis_client: FakeRedis) -> None:
        """Test that task key follows format task:document_{id}:{task_name}."""
        items = [MockItem(1)]

        async def process_func(item: MockItem) -> dict[str, Any]:
            return {"done": True}

        with patch("src.app.core.utils.task_helpers.update_task_status", new_callable=AsyncMock) as mock_status:
            await execute_batch_tasks_with_progress(
                redis=redis_client,
                document_id=789,
                task_name="my_batch_task",
                items=items,
                process_item_func=process_func,
            )

            # All calls should use the correct task key
            for call_item in mock_status.call_args_list:
                assert call_item.kwargs["task_key"] == "task:document_789:my_batch_task"

    async def test_deletes_existing_key_before_creating(self, redis_client: FakeRedis) -> None:
        """Test that existing task key is deleted before creating new one."""
        # Pre-create a task key
        task_key = "task:document_1:test"
        await cast(
            Awaitable[int],
            redis_client.hset(task_key, mapping={"status": "old_status"}),
        )

        items = [MockItem(1)]

        async def process_func(item: MockItem) -> dict[str, Any]:
            return {"done": True}

        await execute_batch_tasks_with_progress(
            redis=redis_client,
            document_id=1,
            task_name="test",
            items=items,
            process_item_func=process_func,
        )

        # Old status should be replaced
        status = await cast(
            Awaitable[str | None], redis_client.hget(task_key, "status")
        )
        assert status is not None
        assert status != b"old_status"

    async def test_sets_ttl_on_task_key(self, redis_client: FakeRedis) -> None:
        """Test that task key has 24-hour TTL set."""
        items = [MockItem(1)]

        async def process_func(item: MockItem) -> dict[str, Any]:
            return {"done": True}

        await execute_batch_tasks_with_progress(
            redis=redis_client,
            document_id=1,
            task_name="test",
            items=items,
            process_item_func=process_func,
        )

        task_key = "task:document_1:test"
        ttl = await redis_client.ttl(task_key)
        # TTL should be set and within 24 hours
        assert 0 < ttl <= 86400


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteBatchTasksMetadataUpdate:
    """Tests for brief metadata update functionality."""

    @freeze_time("2024-06-15 14:30:00+00:00")
    async def test_updates_brief_metadata_with_stats(self, redis_client: FakeRedis) -> None:
        """Test that update_brief_metadata is called with correct stats."""
        items = [MockItem(1), MockItem(2), MockItem(3)]

        async def process_func(item: MockItem) -> dict[str, Any]:
            if item.id == 2:
                return {"status": "skipped"}
            return {"done": True}

        with patch("src.app.core.utils.task_helpers.update_brief_metadata", new_callable=AsyncMock) as mock_metadata:
            await execute_batch_tasks_with_progress(
                redis=redis_client,
                document_id=123,
                task_name="batch_task",
                items=items,
                process_item_func=process_func,
            )

            mock_metadata.assert_called_once()
            call_args = mock_metadata.call_args
            assert call_args[0][0] == 123  # document_id
            metadata = call_args[0][1]
            assert metadata["batch_task_stats"] == {"total": 3, "completed": 2, "failed": 0, "skipped": 1}

    @freeze_time("2024-06-15 14:30:00+00:00")
    async def test_metadata_includes_completed_at_timestamp(self, redis_client: FakeRedis) -> None:
        """Test that metadata includes {task_name}_completed_at timestamp."""
        items = [MockItem(1)]

        async def process_func(item: MockItem) -> dict[str, Any]:
            return {"done": True}

        with patch("src.app.core.utils.task_helpers.update_brief_metadata", new_callable=AsyncMock) as mock_metadata:
            await execute_batch_tasks_with_progress(
                redis=redis_client,
                document_id=1,
                task_name="my_task",
                items=items,
                process_item_func=process_func,
            )

            metadata = mock_metadata.call_args[0][1]
            assert metadata["my_task_completed_at"] == "2024-06-15T14:30:00+00:00"

    async def test_continues_if_metadata_update_fails(self, redis_client: FakeRedis) -> None:
        """Test that function completes even if metadata update fails."""
        items = [MockItem(1)]

        async def process_func(item: MockItem) -> dict[str, Any]:
            return {"done": True}

        with patch(
            "src.app.core.utils.task_helpers.update_brief_metadata",
            new_callable=AsyncMock,
            side_effect=Exception("DB error"),
        ):
            result = await execute_batch_tasks_with_progress(
                redis=redis_client,
                document_id=1,
                task_name="test",
                items=items,
                process_item_func=process_func,
            )

            # Should still return successful result
            assert result["status"] == "completed"
            assert result["stats"]["completed"] == 1


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecuteBatchTasksItemIdentification:
    """Tests for item identification in results."""

    async def test_uses_item_id_attribute_when_available(self, redis_client: FakeRedis) -> None:
        """Test that items with .id attribute use that for result key."""
        items = [MockItem(42), MockItem(99)]

        async def process_func(item: MockItem) -> dict[str, Any]:
            return {"data": item.id}

        result = await execute_batch_tasks_with_progress(
            redis=redis_client,
            document_id=1,
            task_name="test",
            items=items,
            process_item_func=process_func,
            item_name="item",
        )

        assert "item_42" in result["results"]
        assert "item_99" in result["results"]
        assert result["results"]["item_42"]["item_id"] == 42
        assert result["results"]["item_99"]["item_id"] == 99

    async def test_uses_builtin_id_when_no_id_attribute(self, redis_client: FakeRedis) -> None:
        """Test that items without .id use builtin id() for result key."""
        # Use simple strings which don't have .id attribute
        items = ["item_a", "item_b"]

        async def process_func(item: str) -> dict[str, Any]:
            return {"value": item}

        result = await execute_batch_tasks_with_progress(
            redis=redis_client,
            document_id=1,
            task_name="test",
            items=items,
            process_item_func=process_func,
            item_name="string",
        )

        # Should have 2 results with builtin id as key
        assert len(result["results"]) == 2
        for key in result["results"]:
            assert key.startswith("string_")

    async def test_item_name_used_in_result_keys(self, redis_client: FakeRedis) -> None:
        """Test that item_name is used as prefix in result keys."""
        items = [MockItem(1)]

        async def process_func(item: MockItem) -> dict[str, Any]:
            return {"done": True}

        result = await execute_batch_tasks_with_progress(
            redis=redis_client,
            document_id=1,
            task_name="test",
            items=items,
            process_item_func=process_func,
            item_name="competitor",
        )

        assert "competitor_1" in result["results"]
        assert result["results"]["competitor_1"]["competitor_id"] == 1
