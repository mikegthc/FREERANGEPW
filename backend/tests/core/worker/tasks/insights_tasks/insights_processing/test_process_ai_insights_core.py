"""Tests for _process_ai_insights_core function.

Tests the core implementation that orchestrates AI insights processing using TaskGraph.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fakeredis.aioredis import FakeRedis

from src.app.core.worker.tasks.insights_tasks.insights_processing import (
    _process_ai_insights_core,
)

MODULE_PATH = "src.app.core.worker.tasks.insights_tasks.insights_processing"


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessAiInsightsCoreContextHandling:
    """Tests for context/Redis handling behavior."""

    async def test_extracts_redis_from_dict_context(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Extracts Redis client when ctx_or_redis is dict with 'redis' key."""
        document_id = 123
        ctx = {"redis": redis_client, "other_key": "value"}
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {"task1": None, "task2": None, "task3": None, "task4": None}
        mock_task_graph.execute = AsyncMock(
            return_value={
                "tracked_page_insights": {"status": "success"},
                "competitor_insights": {"status": "success"},
                "performance_insights": {"status": "success"},
                "update_metadata": True,
            }
        )

        with patch(f"{MODULE_PATH}.TaskGraph", return_value=mock_task_graph):
            result = await _process_ai_insights_core(ctx, document_id=document_id)

            assert result["status"] == "completed"

    async def test_raises_assertion_error_when_redis_missing(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Raises AssertionError when dict context lacks 'redis' key."""
        document_id = 123
        ctx = {"other_key": "value"}

        with pytest.raises(AssertionError, match="Redis client not found in context"):
            await _process_ai_insights_core(ctx, document_id=document_id)


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessAiInsightsCoreTaskGraphSetup:
    """Tests for TaskGraph creation and configuration."""

    async def test_creates_task_graph_with_correct_context_id(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies TaskGraph is created with context_id: ai_insights_{document_id}."""
        document_id = 555
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {}
        mock_task_graph.execute = AsyncMock(return_value={})

        with patch(
            f"{MODULE_PATH}.TaskGraph", return_value=mock_task_graph
        ) as mock_task_graph_class:
            await _process_ai_insights_core(redis_client, document_id=document_id)

            mock_task_graph_class.assert_called_once_with("ai_insights_555")

    async def test_adds_four_tasks_to_graph(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies four tasks are added: 3 insight tasks + update_metadata."""
        document_id = 123
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {}
        mock_task_graph.execute = AsyncMock(return_value={})

        with patch(f"{MODULE_PATH}.TaskGraph", return_value=mock_task_graph):
            await _process_ai_insights_core(redis_client, document_id=document_id)

            add_task_calls = mock_task_graph.add_task.call_args_list
            assert len(add_task_calls) == 4

            task_names = [call[0][0] for call in add_task_calls]
            assert "tracked_page_insights" in task_names
            assert "competitor_insights" in task_names
            assert "performance_insights" in task_names
            assert "update_metadata" in task_names

    async def test_sets_update_metadata_dependencies_correctly(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies update_metadata depends on all 3 insight tasks."""
        document_id = 123
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {}
        mock_task_graph.execute = AsyncMock(return_value={})

        with patch(f"{MODULE_PATH}.TaskGraph", return_value=mock_task_graph):
            await _process_ai_insights_core(redis_client, document_id=document_id)

            dependency_calls = mock_task_graph.add_dependency.call_args_list
            assert len(dependency_calls) == 3

            dependencies = [(call[0][0], call[0][1]) for call in dependency_calls]
            assert ("update_metadata", "tracked_page_insights") in dependencies
            assert ("update_metadata", "competitor_insights") in dependencies
            assert ("update_metadata", "performance_insights") in dependencies

    async def test_executes_graph_with_max_concurrency_three(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies TaskGraph.execute is called with max_concurrency=3."""
        document_id = 123
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {}
        mock_task_graph.execute = AsyncMock(return_value={})

        with patch(f"{MODULE_PATH}.TaskGraph", return_value=mock_task_graph):
            await _process_ai_insights_core(redis_client, document_id=document_id)

            mock_task_graph.execute.assert_called_once_with(redis_client, max_concurrency=3)


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessAiInsightsCoreResultProcessing:
    """Tests for result processing and status determination."""

    async def test_returns_completed_status_when_all_tasks_succeed(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Returns completed status when all tasks complete without errors."""
        document_id = 123
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {"t1": None, "t2": None, "t3": None, "t4": None}
        mock_task_graph.execute = AsyncMock(
            return_value={
                "tracked_page_insights": {"status": "success"},
                "competitor_insights": {"status": "success"},
                "performance_insights": {"status": "success"},
                "update_metadata": True,
            }
        )

        with patch(f"{MODULE_PATH}.TaskGraph", return_value=mock_task_graph):
            result = await _process_ai_insights_core(redis_client, document_id=document_id)

            assert result["status"] == "completed"
            assert result["errors"] == []
            assert result["completed_tasks"] == 4
            assert result["total_tasks"] == 4

    async def test_returns_completed_with_errors_when_some_tasks_fail(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Returns completed_with_errors when some tasks fail but others succeed."""
        document_id = 123
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {"t1": None, "t2": None, "t3": None, "t4": None}
        mock_task_graph.execute = AsyncMock(
            return_value={
                "tracked_page_insights": {"status": "success"},
                "competitor_insights": ValueError("API timeout"),
                "performance_insights": {"status": "success"},
                "update_metadata": True,
            }
        )

        with patch(f"{MODULE_PATH}.TaskGraph", return_value=mock_task_graph):
            result = await _process_ai_insights_core(redis_client, document_id=document_id)

            assert result["status"] == "completed_with_errors"
            assert result["completed_tasks"] == 3
            assert len(result["errors"]) == 1

    async def test_returns_failed_status_when_all_tasks_fail(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Returns failed status when all tasks fail."""
        document_id = 123
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {"t1": None, "t2": None, "t3": None, "t4": None}
        mock_task_graph.execute = AsyncMock(
            return_value={
                "tracked_page_insights": ValueError("Error 1"),
                "competitor_insights": ValueError("Error 2"),
                "performance_insights": RuntimeError("Error 3"),
                "update_metadata": Exception("Error 4"),
            }
        )

        with patch(f"{MODULE_PATH}.TaskGraph", return_value=mock_task_graph):
            result = await _process_ai_insights_core(redis_client, document_id=document_id)

            assert result["status"] == "failed"
            assert result["completed_tasks"] == 0
            assert len(result["errors"]) == 4

    async def test_collects_errors_with_task_name_and_timestamp(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Errors include task name, error message, and ISO timestamp."""
        document_id = 123
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {"t1": None, "t2": None, "t3": None, "t4": None}
        mock_task_graph.execute = AsyncMock(
            return_value={
                "tracked_page_insights": {"status": "success"},
                "competitor_insights": ValueError("Connection failed"),
                "performance_insights": {"status": "success"},
                "update_metadata": True,
            }
        )

        with patch(f"{MODULE_PATH}.TaskGraph", return_value=mock_task_graph):
            result = await _process_ai_insights_core(redis_client, document_id=document_id)

            assert len(result["errors"]) == 1
            error = result["errors"][0]
            assert error["task"] == "competitor_insights"
            assert error["error"] == "Connection failed"
            assert "timestamp" in error
            # Verify ISO format (contains T separator)
            assert "T" in error["timestamp"]

    async def test_includes_individual_task_results_in_response(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Response includes results for each insight type."""
        document_id = 123
        mock_task_graph = MagicMock()
        mock_task_graph.results = {}
        mock_task_graph.tasks = {"t1": None, "t2": None, "t3": None, "t4": None}
        tracked_result = {"status": "success", "count": 5}
        competitor_result = {"status": "success", "count": 3}
        performance_result = {"status": "success", "score": 85}
        mock_task_graph.execute = AsyncMock(
            return_value={
                "tracked_page_insights": tracked_result,
                "competitor_insights": competitor_result,
                "performance_insights": performance_result,
                "update_metadata": True,
            }
        )

        with patch(f"{MODULE_PATH}.TaskGraph", return_value=mock_task_graph):
            result = await _process_ai_insights_core(redis_client, document_id=document_id)

            assert result["tracked_page_insights"] == tracked_result
            assert result["competitor_insights"] == competitor_result
            assert result["performance_insights"] == performance_result


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessAiInsightsCoreErrorHandling:
    """Tests for top-level error handling."""

    async def test_returns_failed_on_task_graph_execute_exception(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Returns failed status when TaskGraph.execute raises exception."""
        document_id = 123
        mock_task_graph = MagicMock()
        mock_task_graph.execute = AsyncMock(side_effect=RuntimeError("Graph execution failed"))

        with patch(f"{MODULE_PATH}.TaskGraph", return_value=mock_task_graph):
            result = await _process_ai_insights_core(redis_client, document_id=document_id)

            assert result == {
                "status": "failed",
                "message": "Error processing AI insights: Graph execution failed",
                "error": "Graph execution failed",
            }
