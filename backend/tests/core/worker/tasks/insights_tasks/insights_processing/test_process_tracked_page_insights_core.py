"""Tests for process_tracked_page_insights_core function.

Tests the core implementation for processing tracked page insights with batch processing.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fakeredis.aioredis import FakeRedis

from src.app.core.worker.tasks.insights_tasks.insights_processing import (
    process_tracked_page_insights_core,
)

MODULE_PATH = "src.app.core.worker.tasks.insights_tasks.insights_processing"


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessTrackedPageInsightsCoreEmptyCases:
    """Tests for empty/no data scenarios."""

    async def test_returns_no_tracked_pages_status_when_empty(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Returns no_tracked_pages status when no tracked pages found for document."""
        document_id = 123

        with patch(f"{MODULE_PATH}.CircuitBreaker") as mock_cb_class:
            mock_cb = MagicMock()
            mock_cb.execute = AsyncMock(return_value=[])
            mock_cb_class.return_value = mock_cb

            result = await process_tracked_page_insights_core(redis_client, document_id)

            assert result == {"status": "no_tracked_pages", "document_id": 123}

    async def test_uses_circuit_breaker_db_tracked_page_insights(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Verifies CircuitBreaker is created with 'db-tracked-page-insights' name."""
        document_id = 456

        with patch(f"{MODULE_PATH}.CircuitBreaker") as mock_cb_class:
            mock_cb = MagicMock()
            mock_cb.execute = AsyncMock(return_value=[])
            mock_cb_class.return_value = mock_cb

            await process_tracked_page_insights_core(redis_client, document_id)

            mock_cb_class.assert_called_once_with("db-tracked-page-insights")


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessTrackedPageInsightsCoreSuccessPath:
    """Tests for successful processing scenarios."""

    async def test_returns_success_with_formatted_results(
        self,
        redis_client: FakeRedis,
        mock_tracked_pages: list[MagicMock],
    ) -> None:
        """Returns success status with formatted results from batch processing."""
        document_id = 123
        batch_results = {
            "status": "completed",
            "results": {
                "page_1": {"insights": "data1"},
                "page_2": {"insights": "data2"},
                "page_3": {"insights": "data3"},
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
            mock_cb.execute = AsyncMock(return_value=mock_tracked_pages)
            mock_cb_class.return_value = mock_cb

            result = await process_tracked_page_insights_core(redis_client, document_id)

            assert result["status"] == "success"
            assert "results" in result

    async def test_processes_with_concurrency_limit_three(
        self,
        redis_client: FakeRedis,
        mock_tracked_pages: list[MagicMock],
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
            mock_cb.execute = AsyncMock(return_value=mock_tracked_pages)
            mock_cb_class.return_value = mock_cb

            await process_tracked_page_insights_core(redis_client, document_id)

            mock_batch.assert_called_once()
            call_kwargs = mock_batch.call_args[1]
            assert call_kwargs["concurrency_limit"] == 3

    async def test_extracts_results_from_mapping_with_results_key(
        self,
        redis_client: FakeRedis,
        mock_tracked_pages: list[MagicMock],
    ) -> None:
        """Correctly extracts results when batch returns dict with 'results' key."""
        document_id = 123
        expected_results = {
            "page_1": {"insight": "value1"},
            "page_2": {"insight": "value2"},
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
            mock_cb.execute = AsyncMock(return_value=mock_tracked_pages)
            mock_cb_class.return_value = mock_cb

            result = await process_tracked_page_insights_core(redis_client, document_id)

            assert result["results"] == expected_results

    async def test_extracts_results_from_sequence_fallback(
        self,
        redis_client: FakeRedis,
        mock_tracked_pages: list[MagicMock],
    ) -> None:
        """Falls back to sequence indexing when results is not a mapping with 'results'."""
        document_id = 123
        sequence_results = [{"insight": "val1"}, {"insight": "val2"}, {"insight": "val3"}]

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
            mock_cb.execute = AsyncMock(return_value=mock_tracked_pages)
            mock_cb_class.return_value = mock_cb

            result = await process_tracked_page_insights_core(redis_client, document_id)

            assert result["status"] == "success"
            assert result["results"]["page_1"] == {"insight": "val1"}
            assert result["results"]["page_2"] == {"insight": "val2"}
            assert result["results"]["page_3"] == {"insight": "val3"}

    async def test_formats_results_by_page_id(
        self,
        redis_client: FakeRedis,
        mock_tracked_pages: list[MagicMock],
    ) -> None:
        """Results are keyed by page_{tracked_page.id} format."""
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
            mock_cb.execute = AsyncMock(return_value=mock_tracked_pages)
            mock_cb_class.return_value = mock_cb

            result = await process_tracked_page_insights_core(redis_client, document_id)

            assert "page_1" in result["results"]
            assert "page_2" in result["results"]
            assert "page_3" in result["results"]


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessTrackedPageInsightsCoreArqJobEnqueue:
    """Tests for ARQ job enqueueing behavior."""

    async def test_enqueues_generate_tracked_page_ai_insights_job(
        self,
        redis_client: FakeRedis,
        mock_tracked_pages: list[MagicMock],
    ) -> None:
        """Verifies process_page function enqueues correct ARQ job."""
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
            mock_cb.execute = AsyncMock(return_value=mock_tracked_pages)
            mock_cb_class.return_value = mock_cb

            # Execute batch will call our process_page function
            async def run_process_func(*args, **kwargs):
                process_func = kwargs.get("process_item_func") or args[4]
                for page in mock_tracked_pages:
                    await process_func(page)
                return {"status": "completed", "results": {}}

            mock_batch.side_effect = run_process_func

            await process_tracked_page_insights_core(redis_client, document_id)

            assert len(captured_calls) == 3
            assert all(
                call["job_func_name"] == "generate_tracked_page_ai_insights"
                for call in captured_calls
            )

    async def test_passes_tracked_page_id_in_job_args(
        self,
        redis_client: FakeRedis,
        mock_tracked_pages: list[MagicMock],
    ) -> None:
        """Verifies job_args contains tracked_page_id for each page."""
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
            mock_cb.execute = AsyncMock(return_value=mock_tracked_pages)
            mock_cb_class.return_value = mock_cb

            async def run_process_func(*args, **kwargs):
                process_func = kwargs.get("process_item_func") or args[4]
                for page in mock_tracked_pages:
                    await process_func(page)
                return {"status": "completed", "results": {}}

            mock_batch.side_effect = run_process_func

            await process_tracked_page_insights_core(redis_client, document_id)

            expected_ids = {1, 2, 3}
            actual_ids = {call["job_args"]["tracked_page_id"] for call in captured_calls}
            assert actual_ids == expected_ids


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessTrackedPageInsightsCoreErrorHandling:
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

            result = await process_tracked_page_insights_core(redis_client, document_id)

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

            result = await process_tracked_page_insights_core(redis_client, document_id)

            assert result == {"status": "error", "message": "Unexpected DB error"}
