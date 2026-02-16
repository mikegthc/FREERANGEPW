"""Tests for process_ai_insights_for_graph function.

Tests the public entry point that wraps the core function with progress tracking.
"""

from unittest.mock import AsyncMock, patch

import pytest
from fakeredis.aioredis import FakeRedis

from src.app.core.worker.tasks.insights_tasks.insights_processing import (
    process_ai_insights_for_graph,
)

MODULE_PATH = "src.app.core.worker.tasks.insights_tasks.insights_processing"


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessAiInsightsForGraphContextHandling:
    """Tests for context/Redis handling behavior."""

    async def test_extracts_redis_from_dict_context(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Extracts Redis client when ctx_or_redis is dict with 'redis' key."""
        document_id = 123
        ctx = {"redis": redis_client, "other_key": "value"}

        with patch(
            f"{MODULE_PATH}.execute_task_with_progress",
            new_callable=AsyncMock,
            return_value={"status": "completed"},
        ) as mock_execute:
            result = await process_ai_insights_for_graph(ctx, document_id=document_id)

            assert result == {"status": "completed"}
            # Verify redis was extracted and passed
            call_kwargs = mock_execute.call_args[1]
            assert call_kwargs["redis"] is redis_client

    async def test_uses_redis_directly_when_passed_redis_instance(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Uses Redis directly when passed as redis instance instead of context dict."""
        document_id = 123

        with patch(
            f"{MODULE_PATH}.execute_task_with_progress",
            new_callable=AsyncMock,
            return_value={"status": "completed"},
        ) as mock_execute:
            result = await process_ai_insights_for_graph(redis_client, document_id=document_id)

            assert result == {"status": "completed"}
            call_kwargs = mock_execute.call_args[1]
            assert call_kwargs["redis"] is redis_client

    async def test_raises_assertion_error_when_redis_missing_from_dict(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Raises AssertionError when dict context lacks 'redis' key."""
        document_id = 123
        ctx = {"other_key": "value"}

        with pytest.raises(AssertionError, match="Redis client not found in context"):
            await process_ai_insights_for_graph(ctx, document_id=document_id)


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessAiInsightsForGraphTaskExecution:
    """Tests for task execution configuration."""

    async def test_calls_execute_task_with_progress_with_correct_params(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies execute_task_with_progress called with timeout=900, interval=5."""
        document_id = 123

        with patch(
            f"{MODULE_PATH}.execute_task_with_progress",
            new_callable=AsyncMock,
            return_value={"status": "completed"},
        ) as mock_execute:
            await process_ai_insights_for_graph(redis_client, document_id=document_id)

            mock_execute.assert_called_once()
            call_kwargs = mock_execute.call_args[1]
            assert call_kwargs["timeout"] == 900
            assert call_kwargs["progress_update_interval"] == 5
            assert call_kwargs["should_update_metadata"] is True
            assert call_kwargs["task_name"] == "ai_insights"
            assert call_kwargs["document_id"] == 123

    async def test_constructs_correct_task_key_format(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies task_key follows format: task:document_{document_id}:ai_insights."""
        document_id = 456

        with patch(
            f"{MODULE_PATH}.execute_task_with_progress",
            new_callable=AsyncMock,
            return_value={"status": "completed"},
        ) as mock_execute:
            await process_ai_insights_for_graph(redis_client, document_id=document_id)

            call_kwargs = mock_execute.call_args[1]
            assert call_kwargs["task_key"] == "task:document_456:ai_insights"

    async def test_passes_force_parameter_in_function_args(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies force parameter is passed in function_args to core function."""
        document_id = 123

        with patch(
            f"{MODULE_PATH}.execute_task_with_progress",
            new_callable=AsyncMock,
            return_value={"status": "completed"},
        ) as mock_execute:
            await process_ai_insights_for_graph(
                redis_client, document_id=document_id, force=True
            )

            call_kwargs = mock_execute.call_args[1]
            # function_args should be [redis, document_id, force]
            assert call_kwargs["function_args"][2] is True

    async def test_passes_force_false_by_default(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies force defaults to False when not specified."""
        document_id = 123

        with patch(
            f"{MODULE_PATH}.execute_task_with_progress",
            new_callable=AsyncMock,
            return_value={"status": "completed"},
        ) as mock_execute:
            await process_ai_insights_for_graph(redis_client, document_id=document_id)

            call_kwargs = mock_execute.call_args[1]
            assert call_kwargs["function_args"][2] is False

    async def test_returns_result_from_execute_task_with_progress(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Returns the result dict from execute_task_with_progress."""
        document_id = 123
        expected_result = {
            "status": "completed",
            "tracked_page_insights": {"count": 5},
            "competitor_insights": {"count": 3},
            "performance_insights": {"score": 85},
        }

        with patch(
            f"{MODULE_PATH}.execute_task_with_progress",
            new_callable=AsyncMock,
            return_value=expected_result,
        ):
            result = await process_ai_insights_for_graph(redis_client, document_id=document_id)

            assert result == expected_result
