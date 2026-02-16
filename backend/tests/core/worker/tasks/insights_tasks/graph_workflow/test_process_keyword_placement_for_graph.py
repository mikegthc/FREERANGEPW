"""Tests for process_keyword_placement_for_graph function.

Tests the entry point function that extracts Redis from context and calls execute_task_with_progress.
"""

from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from fakeredis.aioredis import FakeRedis

from src.app.core.worker.tasks.insights_tasks.graph_workflow import (
    process_keyword_placement_for_graph,
)


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessKeywordPlacementForGraphRedisExtraction:
    """Tests for Redis extraction from context."""

    async def test_extracts_redis_from_mapping_context(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Extracts Redis client from Mapping context with 'redis' key."""
        # Arrange
        ctx = {"redis": redis_client, "other_key": "value"}
        mock_result = {"status": "completed", "placements_created": 5}

        with patch(
            "src.app.core.worker.tasks.insights_tasks.graph_workflow.execute_task_with_progress",
            new_callable=AsyncMock,
            return_value=mock_result,
        ) as mock_execute:
            # Act
            result = await process_keyword_placement_for_graph(ctx, document_id=123)

            # Assert
            assert result == {"status": "completed", "placements_created": 5}
            mock_execute.assert_called_once()
            call_kwargs = mock_execute.call_args.kwargs
            assert call_kwargs["redis"] is redis_client

    async def test_accepts_redis_object_directly(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Accepts Redis object directly as ctx_or_redis parameter."""
        # Arrange
        mock_result = {"status": "completed", "placements_created": 3}

        with patch(
            "src.app.core.worker.tasks.insights_tasks.graph_workflow.execute_task_with_progress",
            new_callable=AsyncMock,
            return_value=mock_result,
        ) as mock_execute:
            # Act
            result = await process_keyword_placement_for_graph(redis_client, document_id=456)

            # Assert
            assert result == {"status": "completed", "placements_created": 3}
            mock_execute.assert_called_once()
            call_kwargs = mock_execute.call_args.kwargs
            assert call_kwargs["redis"] is redis_client

    async def test_raises_assertion_error_when_redis_not_in_context(self) -> None:
        """Raises AssertionError when Redis client not found in context."""
        # Arrange
        ctx_without_redis: dict[str, Any] = {"other_key": "value"}

        # Act & Assert
        with pytest.raises(AssertionError, match="Redis client not found in context"):
            await process_keyword_placement_for_graph(ctx_without_redis, document_id=123)

    async def test_raises_assertion_error_when_context_is_none(self) -> None:
        """Raises AssertionError when ctx_or_redis is None."""
        # Act & Assert
        with pytest.raises(AssertionError, match="Redis client not found in context"):
            await process_keyword_placement_for_graph(None, document_id=123)


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessKeywordPlacementForGraphTaskExecution:
    """Tests for task execution parameters."""

    async def test_passes_correct_task_key_format(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies task_key follows format: task:document_{document_id}:keyword_placement."""
        # Arrange
        document_id = 789

        with patch(
            "src.app.core.worker.tasks.insights_tasks.graph_workflow.execute_task_with_progress",
            new_callable=AsyncMock,
            return_value={"status": "completed"},
        ) as mock_execute:
            # Act
            await process_keyword_placement_for_graph(redis_client, document_id=document_id)

            # Assert
            call_kwargs = mock_execute.call_args.kwargs
            assert call_kwargs["task_key"] == "task:document_789:keyword_placement"

    async def test_passes_correct_execution_parameters(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies all required parameters are passed to execute_task_with_progress."""
        # Arrange
        document_id = 100

        with patch(
            "src.app.core.worker.tasks.insights_tasks.graph_workflow.execute_task_with_progress",
            new_callable=AsyncMock,
            return_value={"status": "completed"},
        ) as mock_execute:
            # Act
            await process_keyword_placement_for_graph(
                redis_client, document_id=document_id, force=True, only_missing=True
            )

            # Assert
            call_kwargs = mock_execute.call_args.kwargs
            assert call_kwargs["task_name"] == "keyword_placement"
            assert call_kwargs["document_id"] == 100
            assert call_kwargs["timeout"] == 600
            assert call_kwargs["progress_update_interval"] == 5
            assert call_kwargs["should_update_metadata"] is True
            assert call_kwargs["completion_metadata"] == {"force_reprocessing": True}
            assert call_kwargs["function_args"] == [redis_client, 100, True, True]

    @pytest.mark.parametrize(
        ("force", "only_missing", "expected_args"),
        [
            (False, False, [None, 123, False, False]),  # Redis placeholder
            (True, False, [None, 123, True, False]),
            (False, True, [None, 123, False, True]),
            (True, True, [None, 123, True, True]),
        ],
        ids=["default_flags", "force_true", "only_missing_true", "both_flags_true"],
    )
    async def test_passes_force_and_only_missing_flags_correctly(
        self,
        redis_client: FakeRedis,
        force: bool,
        only_missing: bool,
        expected_args: list[Any],
    ) -> None:
        """Verifies force and only_missing flags are passed to function_args."""
        # Arrange
        with patch(
            "src.app.core.worker.tasks.insights_tasks.graph_workflow.execute_task_with_progress",
            new_callable=AsyncMock,
            return_value={"status": "completed"},
        ) as mock_execute:
            # Act
            await process_keyword_placement_for_graph(
                redis_client, document_id=123, force=force, only_missing=only_missing
            )

            # Assert
            call_kwargs = mock_execute.call_args.kwargs
            # Replace None placeholder with actual redis client
            expected_args[0] = redis_client
            assert call_kwargs["function_args"] == expected_args
