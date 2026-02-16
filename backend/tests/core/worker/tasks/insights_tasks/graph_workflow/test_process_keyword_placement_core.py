"""Tests for _process_keyword_placement_core function.

Tests the core implementation that checks dependencies and executes TaskGraph.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fakeredis.aioredis import FakeRedis

from src.app.core.worker.tasks.insights_tasks.graph_workflow import (
    _process_keyword_placement_core,
)


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessKeywordPlacementCoreDependencyCheck:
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
            result = await _process_keyword_placement_core(redis_client, document_id=document_id, force=False)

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
            result = await _process_keyword_placement_core(redis_client, document_id=document_id, force=False)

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
            result = await _process_keyword_placement_core(redis_client, document_id=document_id, force=True)

            # Assert - get_task_status_safely should not be called
            mock_get_status.assert_not_called()
            assert result["status"] == "completed"

    async def test_checks_correct_extraction_key_format(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies extraction key follows format: task:document_{document_id}:keyword_extraction."""
        # Arrange
        document_id = 999

        with patch(
            "src.app.core.worker.tasks.insights_tasks.graph_workflow.get_task_status_safely",
            new_callable=AsyncMock,
            return_value={"status": "pending"},
        ) as mock_get_status:
            # Act
            await _process_keyword_placement_core(redis_client, document_id=document_id)

            # Assert
            mock_get_status.assert_called_once_with(redis_client, "task:document_999:keyword_extraction", {})


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessKeywordPlacementCoreTaskGraphExecution:
    """Tests for TaskGraph execution and result processing."""

    async def test_returns_skipped_when_placements_already_exist(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Returns skipped status when check_existing_placements returns False."""
        # Arrange
        document_id = 123
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {"task1": None}
        mock_task_graph.execute = AsyncMock(
            return_value={
                "check_existing_placements": False,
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
            result = await _process_keyword_placement_core(redis_client, document_id=document_id)

            # Assert
            assert result == {
                "status": "skipped",
                "message": "Placements already exist for brief 123",
                "placements_created": 0,
            }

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
            result = await _process_keyword_placement_core(redis_client, document_id=document_id)

            # Assert
            assert result == {
                "status": "completed",
                "message": "Created 10 placements for brief 123",
                "placements_created": 10,
                "tasks_completed": 3,
                "total_tasks": 3,
                "errors": [],
            }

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
            result = await _process_keyword_placement_core(redis_client, document_id=document_id)

            # Assert
            assert result["status"] == "failed"
            assert result["errors"] == [{"task": "get_keyword_suggestions", "error": "API error"}]
            assert result["tasks_completed"] == 2  # 2 non-exception results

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
            result = await _process_keyword_placement_core(redis_client, document_id=document_id)

            # Assert
            assert result == {
                "status": "failed",
                "message": "Error processing keyword placements: Graph execution failed",
                "placements_created": 0,
                "error": "Graph execution failed",
            }


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessKeywordPlacementCoreTaskGraphSetup:
    """Tests for TaskGraph setup and configuration."""

    async def test_creates_task_graph_with_correct_context_id(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies TaskGraph is created with context_id: keyword_placement_{document_id}."""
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
            await _process_keyword_placement_core(redis_client, document_id=document_id)

            # Assert
            mock_task_graph_class.assert_called_once_with("keyword_placement_555")

    async def test_adds_three_tasks_to_graph(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies three tasks are added: check_existing_placements, get_keyword_suggestions, create_placements."""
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
            await _process_keyword_placement_core(redis_client, document_id=document_id, force=True, only_missing=True)

            # Assert - verify add_task calls
            add_task_calls = mock_task_graph.add_task.call_args_list
            assert len(add_task_calls) == 3

            # First task: check_existing_placements
            assert add_task_calls[0][0][0] == "check_existing_placements"
            assert add_task_calls[0][0][1] is mock_check
            assert add_task_calls[0][0][2] == 123  # document_id
            assert add_task_calls[0][0][3] is True  # force

            # Second task: get_keyword_suggestions
            assert add_task_calls[1][0][0] == "get_keyword_suggestions"
            assert add_task_calls[1][0][1] is mock_get_suggestions
            assert add_task_calls[1][0][2] == 123  # document_id
            assert add_task_calls[1][0][3] is True  # only_missing
            assert add_task_calls[1][0][4] is redis_client  # redis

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
            await _process_keyword_placement_core(redis_client, document_id=document_id)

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
            await _process_keyword_placement_core(redis_client, document_id=document_id)

            # Assert
            mock_task_graph.execute.assert_called_once_with(redis_client, max_concurrency=2)
