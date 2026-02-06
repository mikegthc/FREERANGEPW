"""Tests for process_competitor_insights_core function.

Tests the core implementation for processing competitor insights with batch processing.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fakeredis.aioredis import FakeRedis

from src.app.core.worker.tasks.insights_tasks.insights_processing import (
    process_competitor_insights_core,
)

MODULE_PATH = "src.app.core.worker.tasks.insights_tasks.insights_processing"


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessCompetitorInsightsCoreEmptyCases:
    """Tests for empty/no data scenarios."""

    async def test_returns_no_competitors_status_when_empty(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Returns no_competitors status when no competitors found for document."""
        document_id = 123

        with patch(f"{MODULE_PATH}.CircuitBreaker") as mock_cb_class:
            mock_cb = MagicMock()
            mock_cb.execute = AsyncMock(return_value=[])
            mock_cb_class.return_value = mock_cb

            result = await process_competitor_insights_core(redis_client, document_id)

            assert result == {"status": "no_competitors", "document_id": 123}

    async def test_uses_circuit_breaker_db_competitor_insights(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies CircuitBreaker is created with 'db-competitor-insights' name."""
        document_id = 456

        with patch(f"{MODULE_PATH}.CircuitBreaker") as mock_cb_class:
            mock_cb = MagicMock()
            mock_cb.execute = AsyncMock(return_value=[])
            mock_cb_class.return_value = mock_cb

            await process_competitor_insights_core(redis_client, document_id)

            mock_cb_class.assert_called_once_with("db-competitor-insights")


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessCompetitorInsightsCoreSuccessPath:
    """Tests for successful processing scenarios."""

    async def test_returns_success_with_formatted_results(
        self,
        redis_client: FakeRedis,
        mock_competitors: list[MagicMock],
    ) -> None:
        """Returns success status with formatted results from batch processing."""
        document_id = 123
        batch_results = {
            "status": "completed",
            "results": {
                "competitor_100": {"insights": "data1"},
                "competitor_101": {"insights": "data2"},
                "competitor_102": {"insights": "data3"},
            },
        }

        with (
            patch(f"{MODULE_PATH}.CircuitBreaker") as mock_cb_class,
            patch(
                f"{MODULE_PATH}.execute_batch_tasks_with_progress",
                new_callable=AsyncMock,
                return_value=batch_results,
            ),
            patch(f"{MODULE_PATH}.get_deterministic_job_id", return_value="job-123"),
        ):
            mock_cb = MagicMock()
            mock_cb.execute = AsyncMock(return_value=mock_competitors)
            mock_cb_class.return_value = mock_cb

            result = await process_competitor_insights_core(redis_client, document_id)

            assert result["status"] == "success"
            assert "results" in result

    async def test_processes_with_concurrency_limit_three(
        self,
        redis_client: FakeRedis,
        mock_competitors: list[MagicMock],
    ) -> None:
        """Verifies batch processing is called with concurrency_limit=3."""
        document_id = 123

        with (
            patch(f"{MODULE_PATH}.CircuitBreaker") as mock_cb_class,
            patch(
                f"{MODULE_PATH}.execute_batch_tasks_with_progress",
                new_callable=AsyncMock,
                return_value={"status": "completed", "results": {}},
            ) as mock_batch,
            patch(f"{MODULE_PATH}.get_deterministic_job_id", return_value="job-123"),
        ):
            mock_cb = MagicMock()
            mock_cb.execute = AsyncMock(return_value=mock_competitors)
            mock_cb_class.return_value = mock_cb

            await process_competitor_insights_core(redis_client, document_id)

            mock_batch.assert_called_once()
            call_kwargs = mock_batch.call_args[1]
            assert call_kwargs["concurrency_limit"] == 3

    async def test_extracts_results_from_mapping_with_results_key(
        self,
        redis_client: FakeRedis,
        mock_competitors: list[MagicMock],
    ) -> None:
        """Correctly extracts results when batch returns dict with 'results' key."""
        document_id = 123
        expected_results = {
            "competitor_100": {"insight": "value1"},
            "competitor_101": {"insight": "value2"},
        }

        with (
            patch(f"{MODULE_PATH}.CircuitBreaker") as mock_cb_class,
            patch(
                f"{MODULE_PATH}.execute_batch_tasks_with_progress",
                new_callable=AsyncMock,
                return_value={"status": "completed", "results": expected_results},
            ),
            patch(f"{MODULE_PATH}.get_deterministic_job_id", return_value="job-123"),
        ):
            mock_cb = MagicMock()
            mock_cb.execute = AsyncMock(return_value=mock_competitors)
            mock_cb_class.return_value = mock_cb

            result = await process_competitor_insights_core(redis_client, document_id)

            assert result["results"] == expected_results

    async def test_formats_results_by_competitor_id(
        self,
        redis_client: FakeRedis,
        mock_competitors: list[MagicMock],
    ) -> None:
        """Results are keyed by competitor_{competitor.id} format in sequence fallback."""
        document_id = 123
        sequence_results = [{"data": "a"}, {"data": "b"}, {"data": "c"}]

        with (
            patch(f"{MODULE_PATH}.CircuitBreaker") as mock_cb_class,
            patch(
                f"{MODULE_PATH}.execute_batch_tasks_with_progress",
                new_callable=AsyncMock,
                return_value=sequence_results,
            ),
            patch(f"{MODULE_PATH}.get_deterministic_job_id", return_value="job-123"),
        ):
            mock_cb = MagicMock()
            mock_cb.execute = AsyncMock(return_value=mock_competitors)
            mock_cb_class.return_value = mock_cb

            result = await process_competitor_insights_core(redis_client, document_id)

            assert "competitor_100" in result["results"]
            assert "competitor_101" in result["results"]
            assert "competitor_102" in result["results"]


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessCompetitorInsightsCoreArqJobEnqueue:
    """Tests for ARQ job enqueueing behavior."""

    async def test_enqueues_generate_competitor_ai_insights_job(
        self,
        redis_client: FakeRedis,
        mock_competitors: list[MagicMock],
    ) -> None:
        """Verifies process_competitor function enqueues correct ARQ job."""
        document_id = 123
        captured_calls: list[dict] = []

        async def capture_execute_arq_job(**kwargs):
            captured_calls.append(kwargs)
            return {"status": "done"}

        with (
            patch(f"{MODULE_PATH}.CircuitBreaker") as mock_cb_class,
            patch(
                f"{MODULE_PATH}.execute_batch_tasks_with_progress",
                new_callable=AsyncMock,
            ) as mock_batch,
            patch(
                f"{MODULE_PATH}.execute_arq_job_with_progress",
                side_effect=capture_execute_arq_job,
            ),
            patch(f"{MODULE_PATH}.get_deterministic_job_id", return_value="job-123"),
        ):
            mock_cb = MagicMock()
            mock_cb.execute = AsyncMock(return_value=mock_competitors)
            mock_cb_class.return_value = mock_cb

            async def run_process_func(*args, **kwargs):
                process_func = kwargs.get("process_item_func") or args[4]
                for competitor in mock_competitors:
                    await process_func(competitor)
                return {"status": "completed", "results": {}}

            mock_batch.side_effect = run_process_func

            await process_competitor_insights_core(redis_client, document_id)

            assert len(captured_calls) == 3
            assert all(
                call["job_func_name"] == "generate_competitor_ai_insights"
                for call in captured_calls
            )

    async def test_passes_brief_competitor_id_in_job_args(
        self,
        redis_client: FakeRedis,
        mock_competitors: list[MagicMock],
    ) -> None:
        """Verifies job_args contains brief_competitor_id for each competitor."""
        document_id = 123
        captured_calls: list[dict] = []

        async def capture_execute_arq_job(**kwargs):
            captured_calls.append(kwargs)
            return {"status": "done"}

        with (
            patch(f"{MODULE_PATH}.CircuitBreaker") as mock_cb_class,
            patch(
                f"{MODULE_PATH}.execute_batch_tasks_with_progress",
                new_callable=AsyncMock,
            ) as mock_batch,
            patch(
                f"{MODULE_PATH}.execute_arq_job_with_progress",
                side_effect=capture_execute_arq_job,
            ),
            patch(f"{MODULE_PATH}.get_deterministic_job_id", return_value="job-123"),
        ):
            mock_cb = MagicMock()
            mock_cb.execute = AsyncMock(return_value=mock_competitors)
            mock_cb_class.return_value = mock_cb

            async def run_process_func(*args, **kwargs):
                process_func = kwargs.get("process_item_func") or args[4]
                for competitor in mock_competitors:
                    await process_func(competitor)
                return {"status": "completed", "results": {}}

            mock_batch.side_effect = run_process_func

            await process_competitor_insights_core(redis_client, document_id)

            expected_ids = {100, 101, 102}
            actual_ids = {call["job_args"]["brief_competitor_id"] for call in captured_calls}
            assert actual_ids == expected_ids


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessCompetitorInsightsCoreErrorHandling:
    """Tests for error handling scenarios."""

    async def test_returns_circuit_breaker_error_on_circuit_exception(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Returns database unavailable message when CircuitBreaker error occurs."""
        document_id = 123

        with patch(f"{MODULE_PATH}.CircuitBreaker") as mock_cb_class:
            mock_cb = MagicMock()
            mock_cb.execute = AsyncMock(
                side_effect=Exception("CircuitBreakerOpen: Service unavailable")
            )
            mock_cb_class.return_value = mock_cb

            result = await process_competitor_insights_core(redis_client, document_id)

            assert result["status"] == "error"
            assert "Database service unavailable" in result["message"]

    async def test_returns_generic_error_on_exception(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Returns generic error status with message on non-circuit exception."""
        document_id = 123

        with patch(f"{MODULE_PATH}.CircuitBreaker") as mock_cb_class:
            mock_cb = MagicMock()
            mock_cb.execute = AsyncMock(side_effect=ValueError("Unexpected DB error"))
            mock_cb_class.return_value = mock_cb

            result = await process_competitor_insights_core(redis_client, document_id)

            assert result == {"status": "error", "message": "Unexpected DB error"}
