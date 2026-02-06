"""Tests for process_performance_insights_core function.

Tests the core implementation for processing performance metrics insights.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fakeredis.aioredis import FakeRedis

from src.app.core.worker.tasks.insights_tasks.insights_processing import (
    process_performance_insights_core,
)

MODULE_PATH = "src.app.core.worker.tasks.insights_tasks.insights_processing"


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessPerformanceInsightsCoreEmptyCases:
    """Tests for empty/no data scenarios."""

    async def test_returns_no_metrics_status_when_none_found(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Returns no_metrics status when no performance metrics found for document."""
        document_id = 123

        with patch(f"{MODULE_PATH}.CircuitBreaker") as mock_cb_class:
            mock_cb = MagicMock()
            mock_cb.execute = AsyncMock(return_value=None)
            mock_cb_class.return_value = mock_cb

            result = await process_performance_insights_core(redis_client, document_id)

            assert result == {"status": "no_metrics", "document_id": 123}

    async def test_uses_circuit_breaker_db_performance_insights(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies CircuitBreaker is created with 'db-performance-insights' name."""
        document_id = 456

        with patch(f"{MODULE_PATH}.CircuitBreaker") as mock_cb_class:
            mock_cb = MagicMock()
            mock_cb.execute = AsyncMock(return_value=None)
            mock_cb_class.return_value = mock_cb

            await process_performance_insights_core(redis_client, document_id)

            mock_cb_class.assert_called_once_with("db-performance-insights")


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessPerformanceInsightsCoreSuccessPath:
    """Tests for successful processing scenarios."""

    async def test_returns_success_with_result(
        self,
        redis_client: FakeRedis,
        mock_performance_metrics: MagicMock,
    ) -> None:
        """Returns success status with result from ARQ job."""
        document_id = 123
        job_result = {"insights": "performance data", "score": 85}

        with (
            patch(f"{MODULE_PATH}.CircuitBreaker") as mock_cb_class,
            patch(
                f"{MODULE_PATH}.execute_arq_job_with_progress",
                new_callable=AsyncMock,
                return_value=job_result,
            ),
            patch(f"{MODULE_PATH}.get_deterministic_job_id", return_value="job-123"),
        ):
            mock_cb = MagicMock()
            mock_cb.execute = AsyncMock(return_value=mock_performance_metrics)
            mock_cb_class.return_value = mock_cb

            result = await process_performance_insights_core(redis_client, document_id)

            assert result == {"status": "success", "result": job_result}

    async def test_returns_default_result_when_job_returns_none(
        self,
        redis_client: FakeRedis,
        mock_performance_metrics: MagicMock,
    ) -> None:
        """Returns default result with completed status when ARQ job returns None."""
        document_id = 123

        with (
            patch(f"{MODULE_PATH}.CircuitBreaker") as mock_cb_class,
            patch(
                f"{MODULE_PATH}.execute_arq_job_with_progress",
                new_callable=AsyncMock,
                return_value=None,
            ),
            patch(f"{MODULE_PATH}.get_deterministic_job_id", return_value="job-123"),
        ):
            mock_cb = MagicMock()
            mock_cb.execute = AsyncMock(return_value=mock_performance_metrics)
            mock_cb_class.return_value = mock_cb

            result = await process_performance_insights_core(redis_client, document_id)

            assert result == {
                "status": "success",
                "result": {"status": "completed", "metrics_id": 999},
            }

    async def test_enqueues_generate_performance_metrics_insights_job(
        self,
        redis_client: FakeRedis,
        mock_performance_metrics: MagicMock,
    ) -> None:
        """Verifies ARQ job is enqueued with correct function name."""
        document_id = 123

        with (
            patch(f"{MODULE_PATH}.CircuitBreaker") as mock_cb_class,
            patch(
                f"{MODULE_PATH}.execute_arq_job_with_progress",
                new_callable=AsyncMock,
                return_value={"status": "done"},
            ) as mock_execute_job,
            patch(f"{MODULE_PATH}.get_deterministic_job_id", return_value="job-123"),
        ):
            mock_cb = MagicMock()
            mock_cb.execute = AsyncMock(return_value=mock_performance_metrics)
            mock_cb_class.return_value = mock_cb

            await process_performance_insights_core(redis_client, document_id)

            mock_execute_job.assert_called_once()
            call_kwargs = mock_execute_job.call_args[1]
            assert call_kwargs["job_func_name"] == "generate_performance_metrics_insights"

    async def test_passes_metrics_id_in_job_args(
        self,
        redis_client: FakeRedis,
        mock_performance_metrics: MagicMock,
    ) -> None:
        """Verifies job_args contains metrics_id from retrieved metrics."""
        document_id = 123

        with (
            patch(f"{MODULE_PATH}.CircuitBreaker") as mock_cb_class,
            patch(
                f"{MODULE_PATH}.execute_arq_job_with_progress",
                new_callable=AsyncMock,
                return_value={"status": "done"},
            ) as mock_execute_job,
            patch(f"{MODULE_PATH}.get_deterministic_job_id", return_value="job-123"),
        ):
            mock_cb = MagicMock()
            mock_cb.execute = AsyncMock(return_value=mock_performance_metrics)
            mock_cb_class.return_value = mock_cb

            await process_performance_insights_core(redis_client, document_id)

            call_kwargs = mock_execute_job.call_args[1]
            assert call_kwargs["job_args"] == {"metrics_id": 999}

    async def test_uses_deterministic_job_id(
        self,
        redis_client: FakeRedis,
        mock_performance_metrics: MagicMock,
    ) -> None:
        """Verifies get_deterministic_job_id is called with correct parameters."""
        document_id = 123

        with (
            patch(f"{MODULE_PATH}.CircuitBreaker") as mock_cb_class,
            patch(
                f"{MODULE_PATH}.execute_arq_job_with_progress",
                new_callable=AsyncMock,
                return_value={"status": "done"},
            ),
            patch(
                f"{MODULE_PATH}.get_deterministic_job_id", return_value="job-123"
            ) as mock_get_job_id,
        ):
            mock_cb = MagicMock()
            mock_cb.execute = AsyncMock(return_value=mock_performance_metrics)
            mock_cb_class.return_value = mock_cb

            await process_performance_insights_core(redis_client, document_id)

            mock_get_job_id.assert_called_once_with("performance_insights", 999)


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessPerformanceInsightsCoreErrorHandling:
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

            result = await process_performance_insights_core(redis_client, document_id)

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
            mock_cb.execute = AsyncMock(side_effect=ValueError("Some unexpected error"))
            mock_cb_class.return_value = mock_cb

            result = await process_performance_insights_core(redis_client, document_id)

            assert result == {"status": "error", "message": "Some unexpected error"}
