"""Tests for analyze_and_create_keyword_placements_core function.

Tests the alternative entry point that uses a different task_key and doesn't update metadata.
"""

from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from fakeredis.aioredis import FakeRedis

from src.app.core.worker.tasks.insights_tasks.graph_workflow import (
    analyze_and_create_keyword_placements_core,
)


@pytest.mark.integration
@pytest.mark.asyncio
class TestAnalyzeAndCreateKeywordPlacementsCoreRedisExtraction:
    """Tests for Redis extraction from context."""

    async def test_extracts_redis_from_dict_context(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Extracts Redis client from dict context with 'redis' key."""
        # Arrange
        ctx = {"redis": redis_client, "other_key": "value"}
        mock_result = {"status": "completed", "placements_created": 5}

        with patch(
            "src.app.core.worker.tasks.insights_tasks.graph_workflow.execute_task_with_progress",
            new_callable=AsyncMock,
            return_value=mock_result,
        ) as mock_execute:
            # Act
            result = await analyze_and_create_keyword_placements_core(ctx, document_id=123)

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
            result = await analyze_and_create_keyword_placements_core(redis_client, document_id=456)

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
            await analyze_and_create_keyword_placements_core(ctx_without_redis, document_id=123)


@pytest.mark.integration
@pytest.mark.asyncio
class TestAnalyzeAndCreateKeywordPlacementsCoreTaskExecution:
    """Tests for task execution parameters."""

    async def test_passes_correct_task_key_format(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies task_key follows format: task:document_{document_id}:keyword_placement_core."""
        # Arrange
        document_id = 789

        with patch(
            "src.app.core.worker.tasks.insights_tasks.graph_workflow.execute_task_with_progress",
            new_callable=AsyncMock,
            return_value={"status": "completed"},
        ) as mock_execute:
            # Act
            await analyze_and_create_keyword_placements_core(redis_client, document_id=document_id)

            # Assert
            call_kwargs = mock_execute.call_args.kwargs
            assert call_kwargs["task_key"] == "task:document_789:keyword_placement_core"

    async def test_passes_should_update_metadata_false(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies should_update_metadata is set to False."""
        # Arrange
        document_id = 100

        with patch(
            "src.app.core.worker.tasks.insights_tasks.graph_workflow.execute_task_with_progress",
            new_callable=AsyncMock,
            return_value={"status": "completed"},
        ) as mock_execute:
            # Act
            await analyze_and_create_keyword_placements_core(
                redis_client, document_id=document_id
            )

            # Assert
            call_kwargs = mock_execute.call_args.kwargs
            assert call_kwargs["should_update_metadata"] is False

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
            await analyze_and_create_keyword_placements_core(
                redis_client, document_id=document_id, force=True
            )

            # Assert
            call_kwargs = mock_execute.call_args.kwargs
            assert call_kwargs["task_name"] == "keyword_placement_core"
            assert call_kwargs["document_id"] == 100
            assert call_kwargs["timeout"] == 600
            assert call_kwargs["progress_update_interval"] == 5
            assert call_kwargs["function_args"] == [redis_client, 100, True]

    @pytest.mark.parametrize(
        ("force", "expected_args"),
        [
            (False, [None, 123, False]),  # Redis placeholder
            (True, [None, 123, True]),
        ],
        ids=["force_false", "force_true"],
    )
    async def test_passes_force_flag_correctly(
        self,
        redis_client: FakeRedis,
        force: bool,
        expected_args: list[Any],
    ) -> None:
        """Verifies force flag is passed to function_args."""
        # Arrange
        with patch(
            "src.app.core.worker.tasks.insights_tasks.graph_workflow.execute_task_with_progress",
            new_callable=AsyncMock,
            return_value={"status": "completed"},
        ) as mock_execute:
            # Act
            await analyze_and_create_keyword_placements_core(
                redis_client, document_id=123, force=force
            )

            # Assert
            call_kwargs = mock_execute.call_args.kwargs
            # Replace None placeholder with actual redis client
            expected_args[0] = redis_client
            assert call_kwargs["function_args"] == expected_args


@pytest.mark.integration
@pytest.mark.asyncio
class TestAnalyzeAndCreateKeywordPlacementsCoreComparisonWithMainEntry:
    """Tests highlighting differences from process_keyword_placement_for_graph."""

    async def test_does_not_include_completion_metadata(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies completion_metadata is not passed (unlike process_keyword_placement_for_graph)."""
        # Arrange
        with patch(
            "src.app.core.worker.tasks.insights_tasks.graph_workflow.execute_task_with_progress",
            new_callable=AsyncMock,
            return_value={"status": "completed"},
        ) as mock_execute:
            # Act
            await analyze_and_create_keyword_placements_core(
                redis_client, document_id=123, force=True
            )

            # Assert
            call_kwargs = mock_execute.call_args.kwargs
            assert "completion_metadata" not in call_kwargs

    async def test_does_not_pass_only_missing_parameter(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies only_missing is not included in function_args (unlike process_keyword_placement_for_graph)."""
        # Arrange
        with patch(
            "src.app.core.worker.tasks.insights_tasks.graph_workflow.execute_task_with_progress",
            new_callable=AsyncMock,
            return_value={"status": "completed"},
        ) as mock_execute:
            # Act
            await analyze_and_create_keyword_placements_core(
                redis_client, document_id=123, force=False
            )

            # Assert
            call_kwargs = mock_execute.call_args.kwargs
            # function_args should only have 3 elements: [redis, document_id, force]
            assert len(call_kwargs["function_args"]) == 3
