"""Tests for _run_keyword_placement_graph function.

Tests the graph runner with different skip logic than _process_keyword_placement_core.
"""

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fakeredis.aioredis import FakeRedis

from src.app.core.worker.tasks.insights_tasks.graph_workflow import (
    _run_keyword_placement_graph,
)


@pytest.mark.integration
@pytest.mark.asyncio
class TestRunKeywordPlacementGraphRedisExtraction:
    """Tests for Redis extraction from context."""

    async def test_extracts_redis_from_dict_context(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Extracts Redis client from dict context with 'redis' key."""
        # Arrange
        ctx = {"redis": redis_client, "other_key": "value"}
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {}
        mock_task_graph.execute = AsyncMock(return_value={"check_existing_placements": False})

        with (
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.get_task_status_safely",
                new_callable=AsyncMock,
                return_value={"status": "completed"},
            ),
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.TaskGraph",
                return_value=mock_task_graph,
            ),
        ):
            # Act
            result = await _run_keyword_placement_graph(ctx, document_id=123)

            # Assert
            assert result["status"] == "skipped"

    async def test_accepts_redis_object_directly(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Accepts Redis object directly as ctx_or_redis parameter."""
        # Arrange
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {}
        mock_task_graph.execute = AsyncMock(return_value={"check_existing_placements": False})

        with (
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.get_task_status_safely",
                new_callable=AsyncMock,
                return_value={"status": "completed"},
            ),
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.TaskGraph",
                return_value=mock_task_graph,
            ),
        ):
            # Act
            result = await _run_keyword_placement_graph(redis_client, document_id=456)

            # Assert
            assert result["status"] == "skipped"

    async def test_raises_assertion_error_when_redis_not_in_context(self) -> None:
        """Raises AssertionError when Redis client not found in context."""
        # Arrange
        ctx_without_redis: dict[str, Any] = {"other_key": "value"}

        # Act & Assert
        with pytest.raises(AssertionError, match="Redis client not found in context"):
            await _run_keyword_placement_graph(ctx_without_redis, document_id=123)


@pytest.mark.integration
@pytest.mark.asyncio
class TestRunKeywordPlacementGraphDependencyCheck:
    """Tests for dependency checking behavior."""

    async def test_returns_dependency_not_met_when_extraction_not_completed(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Returns dependency_not_met status when keyword_extraction task is not completed."""
        # Arrange
        document_id = 123

        with patch(
            "src.app.core.worker.tasks.insights_tasks.graph_workflow.get_task_status_safely",
            new_callable=AsyncMock,
            return_value={"status": "running"},
        ):
            # Act
            result = await _run_keyword_placement_graph(
                redis_client, document_id=document_id, force=False
            )

            # Assert
            assert result == {
                "status": "dependency_not_met",
                "message": "Keyword extraction must be completed first",
                "document_id": 123,
            }

    async def test_returns_dependency_not_met_when_extraction_status_empty(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Returns dependency_not_met status when extraction status is empty dict."""
        # Arrange
        document_id = 456

        with patch(
            "src.app.core.worker.tasks.insights_tasks.graph_workflow.get_task_status_safely",
            new_callable=AsyncMock,
            return_value={},
        ):
            # Act
            result = await _run_keyword_placement_graph(
                redis_client, document_id=document_id, force=False
            )

            # Assert
            assert result == {
                "status": "dependency_not_met",
                "message": "Keyword extraction must be completed first",
                "document_id": 456,
            }

    async def test_skips_dependency_check_when_force_true(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Skips dependency check and proceeds with task graph when force=True."""
        # Arrange
        document_id = 789
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {"task1": None, "task2": None, "task3": None}
        mock_task_graph.execute = AsyncMock(
            return_value={
                "check_existing_placements": True,
                "get_keyword_suggestions": [],
                "create_placements": 5,
            }
        )

        with (
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.get_task_status_safely",
                new_callable=AsyncMock,
            ) as mock_get_status,
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.TaskGraph",
                return_value=mock_task_graph,
            ),
        ):
            # Act
            result = await _run_keyword_placement_graph(
                redis_client, document_id=document_id, force=True
            )

            # Assert - get_task_status_safely should not be called
            mock_get_status.assert_not_called()
            assert result["status"] == "completed"


@pytest.mark.integration
@pytest.mark.asyncio
class TestRunKeywordPlacementGraphSkipConditions:
    """Tests for skip conditions - different from _process_keyword_placement_core."""

    async def test_returns_skipped_when_check_existing_placements_not_in_results(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Returns skipped when check_existing_placements key is not in results."""
        # Arrange
        document_id = 123
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {}
        mock_task_graph.execute = AsyncMock(
            return_value={
                "get_keyword_suggestions": [],
                "create_placements": 0,
            }
        )

        with (
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.get_task_status_safely",
                new_callable=AsyncMock,
                return_value={"status": "completed"},
            ),
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.TaskGraph",
                return_value=mock_task_graph,
            ),
        ):
            # Act
            result = await _run_keyword_placement_graph(redis_client, document_id=document_id)

            # Assert
            assert result == {
                "status": "skipped",
                "message": "Placements already exist for brief 123",
                "placements_created": 0,
            }

    async def test_returns_skipped_when_check_existing_placements_is_false(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Returns skipped when check_existing_placements returns False."""
        # Arrange
        document_id = 123
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {}
        mock_task_graph.execute = AsyncMock(
            return_value={
                "check_existing_placements": False,
                "get_keyword_suggestions": [],
                "create_placements": 0,
            }
        )

        with (
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.get_task_status_safely",
                new_callable=AsyncMock,
                return_value={"status": "completed"},
            ),
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.TaskGraph",
                return_value=mock_task_graph,
            ),
        ):
            # Act
            result = await _run_keyword_placement_graph(redis_client, document_id=document_id)

            # Assert
            assert result == {
                "status": "skipped",
                "message": "Placements already exist for brief 123",
                "placements_created": 0,
            }


@pytest.mark.integration
@pytest.mark.asyncio
class TestRunKeywordPlacementGraphTaskGraphExecution:
    """Tests for TaskGraph execution and result processing."""

    async def test_returns_completed_with_placements_count(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Returns completed status with correct placements_created count."""
        # Arrange
        document_id = 123
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {"task1": None, "task2": None, "task3": None}
        mock_task_graph.execute = AsyncMock(
            return_value={
                "check_existing_placements": True,
                "get_keyword_suggestions": [{"keyword": "test"}],
                "create_placements": 10,
            }
        )

        with (
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.get_task_status_safely",
                new_callable=AsyncMock,
                return_value={"status": "completed"},
            ),
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.TaskGraph",
                return_value=mock_task_graph,
            ),
        ):
            # Act
            result = await _run_keyword_placement_graph(redis_client, document_id=document_id)

            # Assert
            assert result == {
                "status": "completed",
                "message": "Created 10 placements for brief 123",
                "placements_created": 10,
                "tasks_completed": 3,
                "total_tasks": 3,
                "errors": None,  # Note: None, not empty list
            }

    async def test_returns_errors_none_when_no_errors(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Returns errors: None when no errors occur (different from _process_keyword_placement_core)."""
        # Arrange
        document_id = 123
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {"task1": None}
        mock_task_graph.execute = AsyncMock(
            return_value={
                "check_existing_placements": True,
                "create_placements": 5,
            }
        )

        with (
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.get_task_status_safely",
                new_callable=AsyncMock,
                return_value={"status": "completed"},
            ),
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.TaskGraph",
                return_value=mock_task_graph,
            ),
        ):
            # Act
            result = await _run_keyword_placement_graph(redis_client, document_id=document_id)

            # Assert - errors should be None, not empty list
            assert result["errors"] is None

    async def test_collects_errors_from_failed_tasks(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Collects error details when tasks fail with exceptions."""
        # Arrange
        document_id = 123
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {"task1": None, "task2": None, "task3": None}
        mock_task_graph.execute = AsyncMock(
            return_value={
                "check_existing_placements": True,
                "get_keyword_suggestions": ValueError("API error"),
                "create_placements": 0,
            }
        )

        with (
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.get_task_status_safely",
                new_callable=AsyncMock,
                return_value={"status": "completed"},
            ),
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.TaskGraph",
                return_value=mock_task_graph,
            ),
        ):
            # Act
            result = await _run_keyword_placement_graph(redis_client, document_id=document_id)

            # Assert
            assert result["status"] == "failed"
            assert result["errors"] == [{"task": "get_keyword_suggestions", "error": "API error"}]
            assert result["tasks_completed"] == 2

    async def test_returns_failed_status_on_exception(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Returns failed status when TaskGraph.execute raises exception."""
        # Arrange
        document_id = 123
        mock_task_graph = MagicMock()
        mock_task_graph.execute = AsyncMock(side_effect=RuntimeError("Graph execution failed"))

        with (
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.get_task_status_safely",
                new_callable=AsyncMock,
                return_value={"status": "completed"},
            ),
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.TaskGraph",
                return_value=mock_task_graph,
            ),
        ):
            # Act
            result = await _run_keyword_placement_graph(redis_client, document_id=document_id)

            # Assert
            assert result == {
                "status": "failed",
                "message": "Error in keyword placement analysis: Graph execution failed",
                "placements_created": 0,
                "error": "Graph execution failed",
            }


@pytest.mark.integration
@pytest.mark.asyncio
class TestRunKeywordPlacementGraphTaskGraphSetup:
    """Tests for TaskGraph setup and configuration."""

    async def test_creates_task_graph_with_correct_context_id(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies TaskGraph is created with context_id: keyword_placement_core_{document_id}."""
        # Arrange
        document_id = 555
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {}
        mock_task_graph.execute = AsyncMock(return_value={"check_existing_placements": False})

        with (
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.get_task_status_safely",
                new_callable=AsyncMock,
                return_value={"status": "completed"},
            ),
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.TaskGraph",
                return_value=mock_task_graph,
            ) as mock_task_graph_class,
        ):
            # Act
            await _run_keyword_placement_graph(redis_client, document_id=document_id)

            # Assert
            mock_task_graph_class.assert_called_once_with("keyword_placement_core_555")

    async def test_adds_tasks_with_different_args_than_process_core(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies get_keyword_suggestions is called with different args (document_id, redis only)."""
        # Arrange
        document_id = 123
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {}
        mock_task_graph.execute = AsyncMock(return_value={"check_existing_placements": False})

        with (
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.get_task_status_safely",
                new_callable=AsyncMock,
                return_value={"status": "completed"},
            ),
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.TaskGraph",
                return_value=mock_task_graph,
            ),
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.check_existing_placements",
            ) as mock_check,
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.get_keyword_suggestions",
            ) as mock_get_suggestions,
        ):
            # Act
            await _run_keyword_placement_graph(redis_client, document_id=document_id, force=True)

            # Assert - verify add_task calls
            add_task_calls = mock_task_graph.add_task.call_args_list
            assert len(add_task_calls) == 3

            # First task: check_existing_placements
            assert add_task_calls[0][0][0] == "check_existing_placements"
            assert add_task_calls[0][0][1] is mock_check
            assert add_task_calls[0][0][2] == 123  # document_id
            assert add_task_calls[0][0][3] is True  # force

            # Second task: get_keyword_suggestions - only 2 args (document_id, redis)
            assert add_task_calls[1][0][0] == "get_keyword_suggestions"
            assert add_task_calls[1][0][1] is mock_get_suggestions
            assert add_task_calls[1][0][2] == 123  # document_id
            assert add_task_calls[1][0][3] is redis_client  # redis
            # Note: no only_missing parameter like in _process_keyword_placement_core

            # Third task: create_placements (wrapper function)
            assert add_task_calls[2][0][0] == "create_placements"

    async def test_sets_correct_task_dependencies(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies task dependencies are set correctly."""
        # Arrange
        document_id = 123
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {}
        mock_task_graph.execute = AsyncMock(return_value={"check_existing_placements": False})

        with (
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.get_task_status_safely",
                new_callable=AsyncMock,
                return_value={"status": "completed"},
            ),
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.TaskGraph",
                return_value=mock_task_graph,
            ),
        ):
            # Act
            await _run_keyword_placement_graph(redis_client, document_id=document_id)

            # Assert - verify dependency calls
            dependency_calls = mock_task_graph.add_dependency.call_args_list
            assert len(dependency_calls) == 2

            # get_keyword_suggestions depends on check_existing_placements
            assert dependency_calls[0][0] == ("get_keyword_suggestions", "check_existing_placements")

            # create_placements depends on get_keyword_suggestions
            assert dependency_calls[1][0] == ("create_placements", "get_keyword_suggestions")

    async def test_executes_graph_with_max_concurrency_two(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies TaskGraph.execute is called with max_concurrency=2."""
        # Arrange
        document_id = 123
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {}
        mock_task_graph.execute = AsyncMock(return_value={"check_existing_placements": False})

        with (
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.get_task_status_safely",
                new_callable=AsyncMock,
                return_value={"status": "completed"},
            ),
            patch(
                "src.app.core.worker.tasks.insights_tasks.graph_workflow.TaskGraph",
                return_value=mock_task_graph,
            ),
        ):
            # Act
            await _run_keyword_placement_graph(redis_client, document_id=document_id)

            # Assert
            mock_task_graph.execute.assert_called_once_with(redis_client, max_concurrency=2)
