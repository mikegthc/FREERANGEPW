"""Tests for worker utility functions.

Tests cover:
- get_deterministic_job_id: Job ID generation
- get_job_timeouts: Timeout configuration
- extract_domain: URL parsing
- get_tracked_pages: Database queries
- check_snapshot_age: Age verification
- batch_process_with_semaphore: Batch processing
- batch_insert_keywords: Bulk database operations
- wait_for_job_with_timeout: Job result handling
- get_task_status_safely: Redis hash retrieval
- get_batch_job_results: Multiple job handling
- get_job_status_safely: ARQ job status
- diagnose_redis_key: Redis key diagnostics
- queue_task: Task enqueueing
- is_valid_key_type: Redis type checking
- ensure_valid_hash_key: Hash key management
- create_task_monitor: Monitor factory
- process_analysis_document: Document processing
- get_analysis_processing_status: Status retrieval
"""

import asyncio
from collections.abc import Awaitable
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from unittest.mock import AsyncMock, Mock, patch

import pytest
from arq import ArqRedis
from arq.jobs import Job
from fakeredis.aioredis import FakeRedis
from freezegun import freeze_time
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.exceptions.generation_exceptions import GenerationFailedError
from src.app.core.worker.utils import (
    batch_insert_keywords,
    batch_process_with_semaphore,
    check_snapshot_age,
    create_task_monitor,
    diagnose_redis_key,
    ensure_valid_hash_key,
    extract_domain,
    get_analysis_processing_status,
    get_batch_job_results,
    get_deterministic_job_id,
    get_job_status_safely,
    get_job_timeouts,
    get_task_status_safely,
    get_tracked_pages,
    is_valid_key_type,
    process_analysis_document,
    queue_task,
    wait_for_job_with_timeout,
)
from src.app.models.seo import Brief, BriefKeyword
from src.app.models.serp import CompetitorPage, CompetitorSnapshot
from src.app.models.tracked_page import TrackedPage
from tests.factories.serp import CompetitorSnapshotFactory
from tests.factories.tracked_page import TrackedPageFactory

# ---------------------------------------------------------------------------
# TestGetDeterministicJobId
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestGetDeterministicJobId:
    """Tests for get_deterministic_job_id() function."""

    @pytest.mark.parametrize(
        ("job_type", "entity_id", "additional_context", "expected"),
        [
            ("analyze_content", 123, "", "analyze_content_123"),
            ("extract_headings", 456, "", "extract_headings_456"),
            ("process_keywords", 789, "primary", "process_keywords_789_primary"),
            ("scrape_page", 1, "retry_2", "scrape_page_1_retry_2"),
        ],
        ids=["without_context", "different_type", "with_context", "complex_context"],
    )
    def test_returns_expected_job_id_format(
        self, job_type: str, entity_id: int, additional_context: str, expected: str
    ) -> None:
        """Test deterministic job ID generation with various inputs."""
        result = get_deterministic_job_id(job_type, entity_id, additional_context)
        assert result == expected

    def test_same_inputs_produce_same_output(self) -> None:
        """Test that identical inputs always produce identical outputs (determinism)."""
        result1 = get_deterministic_job_id("test_job", 100, "ctx")
        result2 = get_deterministic_job_id("test_job", 100, "ctx")
        assert result1 == result2

    def test_different_entity_ids_produce_different_outputs(self) -> None:
        """Test that different entity_ids produce different job IDs."""
        result1 = get_deterministic_job_id("test_job", 100)
        result2 = get_deterministic_job_id("test_job", 200)
        assert result1 != result2


# ---------------------------------------------------------------------------
# TestGetJobTimeouts
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestGetJobTimeouts:
    """Tests for get_job_timeouts() function."""

    @pytest.mark.parametrize(
        ("job_type", "expected_job_timeout", "expected_http_timeout"),
        [
            ("extract_keywords", 1200.0, 180.0),
            ("process_keyword_placement_for_graph", 1200.0, 180.0),
            ("analyze_competitor_content", 900.0, 120.0),
            ("process_brief", 3600.0, 60.0),
            ("competitor_page_scrape", 600.0, 60.0),
            ("tracked_page_scrape", 600.0, 60.0),
            ("serp_api_search", 600.0, 60.0),
            ("extract_headings_from_snapshot", 300.0, 30.0),
            ("analyze_page_snapshot", 600.0, 60.0),
            ("attach_missing_sections", 300.0, 30.0),
            ("fetch_page_performance", 600.0, 60.0),
            ("unknown_job_type", 600.0, 30.0),
        ],
        ids=[
            "extract_keywords",
            "process_keyword_placement",
            "analyze_competitor_content",
            "process_brief",
            "competitor_page_scrape",
            "tracked_page_scrape",
            "serp_api_search",
            "extract_headings",
            "analyze_page_snapshot",
            "attach_missing_sections",
            "fetch_page_performance",
            "default_unknown",
        ],
    )
    def test_returns_correct_timeouts_for_job_types(
        self, job_type: str, expected_job_timeout: float, expected_http_timeout: float
    ) -> None:
        """Test timeout values for known and unknown job types."""
        job_timeout, http_timeout = get_job_timeouts(job_type)
        assert job_timeout == expected_job_timeout
        assert http_timeout == expected_http_timeout

    def test_returns_tuple_of_two_floats(self) -> None:
        """Test return type is tuple of two floats."""
        result = get_job_timeouts("any_job")
        assert isinstance(result, tuple)
        assert result == (600.0, 30.0)


# ---------------------------------------------------------------------------
# TestExtractDomain
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestExtractDomain:
    """Tests for extract_domain() function."""

    @pytest.mark.parametrize(
        ("url", "expected_domain"),
        [
            ("https://example.com/page", "example.com"),
            ("http://www.test.org/path/to/page", "www.test.org"),
            ("https://sub.domain.example.com", "sub.domain.example.com"),
            ("https://example.com:8080/page", "example.com:8080"),
            ("https://example.com", "example.com"),
            ("http://localhost:3000/api", "localhost:3000"),
        ],
        ids=[
            "https_with_path",
            "http_with_www",
            "subdomain",
            "with_port",
            "no_path",
            "localhost_with_port",
        ],
    )
    def test_extracts_domain_correctly(self, url: str, expected_domain: str) -> None:
        """Test domain extraction from various URL formats."""
        result = extract_domain(url)
        assert result == expected_domain

    def test_empty_url_returns_empty_string(self) -> None:
        """Test handling of empty URL."""
        result = extract_domain("")
        assert result == ""

    def test_url_without_scheme_returns_empty_netloc(self) -> None:
        """Test handling of URL without scheme."""
        result = extract_domain("example.com/page")
        assert result == ""


# ---------------------------------------------------------------------------
# TestGetTrackedPages
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.asyncio
class TestGetTrackedPages:
    """Tests for get_tracked_pages() function."""

    async def test_returns_tracked_pages_for_document(
        self,
        db_session: AsyncSession,
        test_tracked_page: TrackedPage,
    ) -> None:
        """Test retrieval of tracked pages for a document."""
        with patch("src.app.core.worker.utils.get_db_session") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=db_session)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=None)

            result = await get_tracked_pages(test_tracked_page.document_id) # type: ignore

            assert len(result) == 1
            assert result[0].id == test_tracked_page.id
            assert result[0].document_id == test_tracked_page.document_id

    async def test_excludes_deleted_tracked_pages(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        test_tenant: Any,
    ) -> None:
        """Test that soft-deleted tracked pages are excluded."""
        # Create a soft-deleted tracked page
        deleted_page: TrackedPage = TrackedPageFactory.build(
            tenant=test_tenant,
            document=test_brief,
            is_deleted=True,
        )
        db_session.add(deleted_page)
        await db_session.commit()

        with patch("src.app.core.worker.utils.get_db_session") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=db_session)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=None)

            result = await get_tracked_pages(test_brief.id)

            assert deleted_page.id not in [page.id for page in result]

    async def test_returns_empty_list_for_nonexistent_document(
        self, db_session: AsyncSession
    ) -> None:
        """Test empty list returned for document with no tracked pages."""
        with patch("src.app.core.worker.utils.get_db_session") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=db_session)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=None)

            result = await get_tracked_pages(0)

            assert len(result) == 0

    async def test_orders_by_created_at_descending(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        test_tenant: Any,
    ) -> None:
        """Test that results are ordered by created_at descending."""
        # Create multiple tracked pages with different created_at times
        older_page: TrackedPage = TrackedPageFactory.build(
            tenant=test_tenant,
            document=test_brief,
            created_at=datetime.now(UTC) - timedelta(days=2),
        )
        newer_page: TrackedPage = TrackedPageFactory.build(
            tenant=test_tenant,
            document=test_brief,
            created_at=datetime.now(UTC) - timedelta(days=1),
        )
        db_session.add(older_page)
        db_session.add(newer_page)
        await db_session.commit()

        with patch("src.app.core.worker.utils.get_db_session") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=db_session)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=None)

            result = await get_tracked_pages(test_brief.id)

            # Newer page should come first (descending order)
            assert len(result) == 2
            assert result[0] == newer_page
            assert result[1] == older_page


# ---------------------------------------------------------------------------
# TestCheckSnapshotAge
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.asyncio
class TestCheckSnapshotAge:
    """Tests for check_snapshot_age() function."""

    @freeze_time("2024-06-15 12:00:00", tz_offset=0)
    async def test_returns_true_for_recent_snapshot(
        self,
        db_session: AsyncSession,
        test_competitor_page: CompetitorPage,
        mock_logger: Mock,
    ) -> None:
        """Test returns (True, snapshot) for snapshot less than 3 months old."""
        # Create a snapshot from 30 days ago
        snapshot: CompetitorSnapshot = CompetitorSnapshotFactory.build(
            competitor_page=test_competitor_page,
            status="completed",
            created_at=datetime.now(UTC) - timedelta(days=30),
        )
        db_session.add(snapshot)
        await db_session.commit()
        await db_session.refresh(snapshot)

        should_skip, existing = await check_snapshot_age(
            test_competitor_page.id, db_session, mock_logger
        )

        assert should_skip is True
        assert existing is not None
        assert existing.id == snapshot.id

    @freeze_time("2024-06-15 12:00:00", tz_offset=0)
    async def test_returns_false_for_old_snapshot(
        self,
        db_session: AsyncSession,
        test_competitor_page: CompetitorPage,
        mock_logger: Mock,
    ) -> None:
        """Test returns (False, snapshot) for snapshot older than 3 months."""
        # Create a snapshot from 100 days ago
        snapshot: CompetitorSnapshot = CompetitorSnapshotFactory.build(
            competitor_page=test_competitor_page,
            status="completed",
            created_at=datetime.now(UTC) - timedelta(days=100),
        )
        db_session.add(snapshot)
        await db_session.commit()

        should_skip, existing = await check_snapshot_age(
            test_competitor_page.id, db_session, mock_logger
        )

        assert should_skip is False
        assert existing is not None
        assert existing.id == snapshot.id

    async def test_returns_false_when_no_snapshot_exists(
        self,
        db_session: AsyncSession,
        test_competitor_page: CompetitorPage,
        mock_logger: Mock,
    ) -> None:
        """Test returns (False, None) when no snapshot exists."""
        should_skip, existing = await check_snapshot_age(
            test_competitor_page.id, db_session, mock_logger
        )

        assert should_skip is False
        assert existing is None

    async def test_only_considers_completed_snapshots(
        self,
        db_session: AsyncSession,
        test_competitor_page: CompetitorPage,
        mock_logger: Mock,
    ) -> None:
        """Test that only completed snapshots are considered."""
        # Create a pending snapshot (not completed)
        pending_snapshot: CompetitorSnapshot = CompetitorSnapshotFactory.build(
            competitor_page=test_competitor_page,
            status="pending",
            created_at=datetime.now(UTC) - timedelta(days=1),
        )
        db_session.add(pending_snapshot)
        await db_session.commit()

        should_skip, existing = await check_snapshot_age(
            test_competitor_page.id, db_session, mock_logger
        )

        assert should_skip is False
        assert existing is None

    @pytest.mark.parametrize(
        ("days_ago", "should_skip"),
        [
            (30, True),
            (89, True),
            (91, False),
            (180, False),
        ],
        ids=["1_month_recent", "89_days_recent", "91_days_old", "6_months_old"],
    )
    @freeze_time("2024-06-15 12:00:00", tz_offset=0)
    async def test_snapshot_age_boundary_conditions(
        self,
        db_session: AsyncSession,
        test_competitor_page: CompetitorPage,
        mock_logger: Mock,
        days_ago: int,
        should_skip: bool,
    ) -> None:
        """Test boundary conditions for 3-month threshold."""
        snapshot: CompetitorSnapshot = CompetitorSnapshotFactory.build(
            competitor_page=test_competitor_page,
            status="completed",
            created_at=datetime.now(UTC) - timedelta(days=days_ago),
        )
        db_session.add(snapshot)
        await db_session.commit()

        result_skip, _ = await check_snapshot_age(
            test_competitor_page.id, db_session, mock_logger
        )

        assert result_skip is should_skip


# ---------------------------------------------------------------------------
# TestBatchProcessWithSemaphore
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.asyncio
class TestBatchProcessWithSemaphore:
    """Tests for batch_process_with_semaphore() function."""

    async def test_processes_all_items(self) -> None:
        """Test that all items are processed."""
        items = [1, 2, 3, 4, 5]
        processed: list[int] = []

        async def process_func(item: int) -> int:
            processed.append(item)
            return item * 2

        results = await batch_process_with_semaphore(items, process_func, batch_size=2)

        assert len(processed) == 5
        assert set(processed) == {1, 2, 3, 4, 5}
        assert len(results) == 5
        assert set(results) == {2, 4, 6, 8, 10}

    async def test_handles_exceptions_gracefully(self) -> None:
        """Test that exceptions in process_func don't stop processing."""
        items = [1, 2, 3, 4, 5]

        async def process_func(item: int) -> int:
            if item == 3:
                raise ValueError("Test error")
            return item * 2

        results = await batch_process_with_semaphore(items, process_func, batch_size=5)

        # Item 3 failed, so we should have 4 results
        assert len(results) == 4
        assert 6 not in results  # 3 * 2 = 6 should not be present

    async def test_returns_empty_list_for_empty_input(self) -> None:
        """Test handling of empty input list."""

        async def process_func(item: int) -> int:
            return item

        results = await batch_process_with_semaphore([], process_func)

        assert results == []

    async def test_filters_out_none_results(self) -> None:
        """Test that None results from failed processing are filtered."""
        items = [1, 2, 3]

        async def process_func(item: int) -> int | None:
            if item == 2:
                return None
            return item

        results = await batch_process_with_semaphore(items, process_func, batch_size=3)

        assert None not in results
        assert len(results) == 2

    @pytest.mark.parametrize(
        ("num_items", "batch_size", "max_concurrency"),
        [
            (10, 5, 3),
            (7, 3, 2),
            (5, 10, 5),
        ],
        ids=["10_items_batch5", "7_items_batch3", "5_items_batch10"],
    )
    async def test_respects_concurrency_limit(
        self, num_items: int, batch_size: int, max_concurrency: int
    ) -> None:
        """Test that max_concurrency is respected within batches."""
        items = list(range(num_items))
        concurrent_count = 0
        max_observed = 0

        async def process_func(item: int) -> int:
            nonlocal concurrent_count, max_observed
            concurrent_count += 1
            max_observed = max(max_observed, concurrent_count)
            await asyncio.sleep(0.01)
            concurrent_count -= 1
            return item

        await batch_process_with_semaphore(
            items, process_func, batch_size=batch_size, max_concurrency=max_concurrency
        )

        assert max_observed <= max_concurrency


# ---------------------------------------------------------------------------
# TestBatchInsertKeywords
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.asyncio
class TestBatchInsertKeywords:
    """Tests for batch_insert_keywords() function."""

    async def test_inserts_keywords_successfully(
        self, db_session: AsyncSession, test_brief: Brief
    ) -> None:
        """Test successful bulk keyword insertion."""
        keywords = ["keyword1", "keyword2", "keyword3"]

        result = await batch_insert_keywords(
            db_session, keywords, test_brief.id, "de"
        )

        stmt = select(BriefKeyword.keyword_id).where(BriefKeyword.document_id == test_brief.id)
        keyword_ids = await db_session.execute(stmt)
        keyword_ids = keyword_ids.scalars().all()

        assert set(result) == set(keyword_ids)

    async def test_returns_empty_list_for_empty_input(
        self, db_session: AsyncSession, test_brief: Brief
    ) -> None:
        """Test empty input returns empty list."""
        result = await batch_insert_keywords(db_session, [], test_brief.id, "de")

        assert result == []

    async def test_deduplicates_keywords(
        self, db_session: AsyncSession, test_brief: Brief
    ) -> None:
        """Test duplicate keywords are removed before insertion."""
        keywords = ["duplicate", "duplicate", "unique"]

        result = await batch_insert_keywords(
            db_session, keywords, test_brief.id, "de"
        )
        stmt = select(BriefKeyword.keyword_id).where(BriefKeyword.document_id == test_brief.id)
        keyword_ids = await db_session.execute(stmt)
        keyword_ids = keyword_ids.scalars().all()
        # Should only insert 2 unique keywords
        assert set(result) == set(keyword_ids)

    async def test_respects_ai_suggested_parameter(
        self, db_session: AsyncSession, test_brief: Brief
    ) -> None:
        """Test ai_suggested flag is correctly applied."""
        keywords = ["ai_keyword"]

        await batch_insert_keywords(
            db_session,
            keywords,
            test_brief.id,
            "de",
            ai_suggested=True,
        )

        stmt = select(BriefKeyword).where(BriefKeyword.document_id == test_brief.id)
        result = await db_session.execute(stmt)
        brief_keywords = result.scalars().all()

        ai_suggested_keywords = [bk for bk in brief_keywords if bk.ai_suggested is True]
        assert len(ai_suggested_keywords) == 1
        assert ai_suggested_keywords[0].keyword.keyword_text == "ai_keyword"

    async def test_respects_source_parameter(
        self, db_session: AsyncSession, test_brief: Brief
    ) -> None:
        """Test source field is correctly applied."""
        keywords = ["source_keyword"]

        await batch_insert_keywords(
            db_session,
            keywords,
            test_brief.id,
            "de",
            source="competitor",
        )

        from sqlalchemy import select

        stmt = select(BriefKeyword).where(BriefKeyword.document_id == test_brief.id)
        result = await db_session.execute(stmt)
        brief_keywords = result.scalars().all()

        source_keywords = [bk for bk in brief_keywords if bk.source == "competitor"]
        assert len(source_keywords) >= 1
        assert source_keywords[0].keyword.keyword_text == "source_keyword"


# ---------------------------------------------------------------------------
# TestWaitForJobWithTimeout
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.asyncio
class TestWaitForJobWithTimeout:
    """Tests for wait_for_job_with_timeout() function."""

    async def test_returns_result_on_success(self, mock_arq_job: Mock) -> None:
        """Test successful job result retrieval."""
        expected_result = {"status": "completed", "data": "test"}

        async def mock_result() -> dict[str, str]:
            return expected_result

        mock_arq_job.result = mock_result

        result = await wait_for_job_with_timeout(mock_arq_job, timeout=5.0)

        assert result == expected_result

    async def test_returns_default_on_timeout(self, mock_arq_job: Mock) -> None:
        """Test default value returned on timeout."""

        async def slow_result() -> None:
            await asyncio.sleep(10)

        mock_arq_job.result = slow_result

        result = await wait_for_job_with_timeout(
            mock_arq_job, timeout=0.01, default_value="timeout_default"
        )

        assert result == "timeout_default"

    async def test_reraises_generation_failed_error(self, mock_arq_job: Mock) -> None:
        """Test GenerationFailedError is re-raised."""

        async def failing_result() -> None:
            raise GenerationFailedError("Test generation failed")

        mock_arq_job.result = failing_result

        with pytest.raises(GenerationFailedError):
            await wait_for_job_with_timeout(mock_arq_job, timeout=5.0)

    async def test_returns_default_on_generic_exception(
        self, mock_arq_job: Mock
    ) -> None:
        """Test default returned on other exceptions."""

        async def failing_result() -> None:
            raise RuntimeError("Generic error")

        mock_arq_job.result = failing_result

        result = await wait_for_job_with_timeout(
            mock_arq_job, timeout=5.0, default_value="error_default"
        )

        assert result == "error_default"

    async def test_uses_none_as_default_value(self, mock_arq_job: Mock) -> None:
        """Test None is returned when no default specified and error occurs."""

        async def failing_result() -> None:
            raise RuntimeError("Error")

        mock_arq_job.result = failing_result

        result = await wait_for_job_with_timeout(mock_arq_job, timeout=5.0)

        assert result is None


# ---------------------------------------------------------------------------
# TestGetTaskStatusSafely
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.asyncio
class TestGetTaskStatusSafely:
    """Tests for get_task_status_safely() function."""

    async def test_returns_hash_data_for_valid_key(
        self, redis_client: FakeRedis
    ) -> None:
        """Test retrieval of hash data from valid key."""
        await cast(
            Awaitable[int],
            redis_client.hset(
                "test:status:key",
                mapping={"status": "running", "progress": "50"},
            ),
        )

        result = await get_task_status_safely(redis_client, "test:status:key")

        assert result.get("status") == "running"
        assert result.get("progress") == "50"

    async def test_returns_default_for_nonexistent_key(
        self, redis_client: FakeRedis
    ) -> None:
        """Test default returned for non-existent key."""
        default = {"status": "unknown"}

        result = await get_task_status_safely(
            redis_client, "nonexistent:key", default=default
        )

        assert result == default

    async def test_returns_default_for_wrong_type(
        self, redis_client: FakeRedis
    ) -> None:
        """Test default returned when key is wrong type."""
        await redis_client.set("string:key", "string_value")

        result = await get_task_status_safely(
            redis_client, "string:key", default={"default": True}
        )

        assert result == {"default": True}

    async def test_returns_empty_dict_when_no_default_provided(
        self, redis_client: FakeRedis
    ) -> None:
        """Test empty dict returned when no default specified."""
        result = await get_task_status_safely(redis_client, "nonexistent:key")

        assert result == {}


# ---------------------------------------------------------------------------
# TestGetBatchJobResults
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.asyncio
class TestGetBatchJobResults:
    """Tests for get_batch_job_results() function."""

    async def test_returns_results_for_all_jobs(self) -> None:
        """Test all job results are collected."""
        jobs = []
        for i in range(3):
            job = Mock(spec=Job)
            job.job_id = f"job-{i}"

            async def make_result(idx: int = i) -> dict[str, int]:
                return {"result": idx}

            job.result = make_result
            jobs.append(job)

        results = await get_batch_job_results(jobs, batch_size=2)

        assert len(results) == 3

    async def test_returns_empty_list_for_empty_input(self) -> None:
        """Test empty input returns empty list."""
        results = await get_batch_job_results([])

        assert results == []

    async def test_replaces_exceptions_with_default(self) -> None:
        """Test exceptions are replaced with default value."""
        job = Mock(spec=Job)
        job.job_id = "failing-job"

        async def failing_result() -> None:
            raise RuntimeError("Error")

        job.result = failing_result

        results = await get_batch_job_results(
            [job], batch_size=1, default_value="failed"
        )

        assert results == ["failed"]

    @pytest.mark.parametrize(
        ("num_jobs", "batch_size"),
        [(10, 5), (7, 3), (3, 10)],
        ids=["even_batches", "uneven_batches", "single_batch"],
    )
    async def test_processes_correct_number_of_jobs(
        self, num_jobs: int, batch_size: int
    ) -> None:
        """Test correct number of jobs are processed."""
        jobs = []
        for i in range(num_jobs):
            job = Mock(spec=Job)
            job.job_id = f"job-{i}"

            async def make_result(idx: int = i) -> int:
                return idx

            job.result = make_result
            jobs.append(job)

        results = await get_batch_job_results(jobs, batch_size=batch_size)

        assert len(results) == num_jobs


# ---------------------------------------------------------------------------
# TestGetJobStatusSafely
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.asyncio
class TestGetJobStatusSafely:
    """Tests for get_job_status_safely() function."""

    async def test_returns_status_from_hash_key(
        self, redis_client: FakeRedis
    ) -> None:
        """Test status retrieval from hash key."""
        await cast(
            Awaitable[int],
            redis_client.hset("arq:job:test-job", mapping={"status": "completed"}),
        )

        result = await get_job_status_safely("test-job", redis_client)

        assert result == "completed"

    async def test_handles_arq_job_prefix(self, redis_client: FakeRedis) -> None:
        """Test job_id with 'arq:job:' prefix is handled."""
        await cast(
            Awaitable[int],
            redis_client.hset("arq:job:prefixed-job", mapping={"status": "running"}),
        )

        result = await get_job_status_safely("arq:job:prefixed-job", redis_client)

        assert result == "running"

    async def test_returns_default_for_nonexistent_job(
        self, redis_client: FakeRedis
    ) -> None:
        """Test default status for non-existent job."""
        result = await get_job_status_safely("nonexistent-job", redis_client)

        assert result == "unknown"

    @pytest.mark.parametrize(
        "default_status",
        ["unknown", "pending", "failed"],
        ids=["unknown", "pending", "failed"],
    )
    async def test_uses_custom_default_status(
        self, redis_client: FakeRedis, default_status: str
    ) -> None:
        """Test custom default status is used."""
        result = await get_job_status_safely(
            "missing-job", redis_client, default_status=default_status
        )

        assert result == default_status


# ---------------------------------------------------------------------------
# TestDiagnoseRedisKey
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.asyncio
class TestDiagnoseRedisKey:
    """Tests for diagnose_redis_key() function."""

    async def test_diagnoses_nonexistent_key(
        self, redis_client: FakeRedis
    ) -> None:
        """Test diagnostics for non-existent key."""
        result = await diagnose_redis_key(redis_client, "nonexistent:key")

        assert result == {
            'key': 'nonexistent:key',
            'exists': False,
            'type': None,
            'ttl': None,
            'size': None,
            'sample_data': None,
            'issues': ['Key does not exist']
        }

    async def test_diagnoses_hash_key(self, redis_client: FakeRedis) -> None:
        """Test diagnostics for hash type key."""
        await cast(
            Awaitable[int],
            redis_client.hset("hash:key", mapping={"field1": "value1", "field2": "value2"}),
        )

        result = await diagnose_redis_key(redis_client, "hash:key")

        assert result == {
            'key': 'hash:key',
            'exists': True,
            'type': 'hash',
            'ttl': -1,
            'size': 2,
            'sample_data': {'field1': 'value1', 'field2': 'value2'},
            'issues': ['Key has no expiration']
        }

    async def test_diagnoses_string_key(self, redis_client: FakeRedis) -> None:
        """Test diagnostics for string type key."""
        await redis_client.set("string:key", "test_value")

        result = await diagnose_redis_key(redis_client, "string:key")

        assert result == {
            'key': 'string:key',
            'exists': True,
            'type': 'string',
            'ttl': -1,
            'size': 10,
            'sample_data': 'test_value',
            'issues': ['Key has no expiration']
        }

    async def test_diagnoses_list_key(self, redis_client: FakeRedis) -> None:
        """Test diagnostics for list type key."""
        await cast(Awaitable[int], redis_client.lpush("list:key", "item1", "item2"))

        expected = {
            'exists': True,
            'issues': ['Key has no expiration'],
            'key': 'list:key',
            'sample_data': ['item2', 'item1'],
            'size': 2,
            'ttl': -1,
            'type': 'list'
        }

        result = await diagnose_redis_key(redis_client, "list:key")

        assert result == expected

    async def test_diagnoses_set_key(self, redis_client: FakeRedis) -> None:
        """Test diagnostics for set type key."""
        await cast(Awaitable[int], redis_client.sadd("set:key", "member1", "member2"))

        result = await diagnose_redis_key(redis_client, "set:key")

        assert set(result.pop('sample_data')) == {'member1', 'member2'} # type: ignore
        assert result == {
            'exists': True,
            'issues': ['Key has no expiration'],
            'key': 'set:key',
            'size': 2,
            'ttl': -1,
            'type': 'set'
        }

    async def test_reports_no_expiration_issue(
        self, redis_client: FakeRedis
    ) -> None:
        """Test issue reported for keys without expiration."""
        await redis_client.set("no-ttl:key", "value")

        result = await diagnose_redis_key(redis_client, "no-ttl:key")

        assert result ==   {'exists': True,
            'issues': ['Key has no expiration'],
            'key': 'no-ttl:key',
            'sample_data': 'value',
            'size': 5,
            'ttl': -1,
            'type': 'string'
        }

    async def test_uses_custom_logger(
        self, redis_client: FakeRedis, mock_logger: Mock
    ) -> None:
        """Test custom logger is used when provided."""
        await redis_client.set("logged:key", "value")

        await diagnose_redis_key(redis_client, "logged:key", mock_logger)

        mock_logger.info.assert_called_with("Redis key 'logged:key' diagnostics: type=string, ttl=-1s, size=5")
        mock_logger.warning.assert_called_with("Redis key 'logged:key' issues: Key has no expiration")


# ---------------------------------------------------------------------------
# TestQueueTask
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.asyncio
class TestQueueTask:
    """Tests for queue_task() function."""

    async def test_queues_task_successfully(self, arq_redis: ArqRedis) -> None:
        """Test successful task queuing."""
        with patch("src.app.core.worker.utils.get_arq_redis") as mock_get_redis:
            mock_get_redis.return_value = arq_redis

            job_id = await queue_task(
                task_name="test_task",
                task_args=[123],
                job_id="custom-job-id",
            )

            assert job_id == "custom-job-id"

    async def test_generates_job_id_when_not_provided(
        self, arq_redis: ArqRedis
    ) -> None:
        """Test automatic job ID generation."""
        with patch("src.app.core.worker.utils.get_arq_redis") as mock_get_redis:
            mock_get_redis.return_value = arq_redis

            job_id = await queue_task(
                task_name="auto_id_task",
                task_args=[456],
            )

            assert job_id == "auto_id_task_456"

    async def test_raises_on_enqueue_failure(self, arq_redis: ArqRedis) -> None:
        """Test exception raised when enqueue fails."""
        with patch("src.app.core.worker.utils.get_arq_redis") as mock_get_redis:
            mock_arq = AsyncMock()
            mock_arq.enqueue_job.return_value = None
            mock_get_redis.return_value = mock_arq

            with pytest.raises(RuntimeError, match="Failed to enqueue task"):
                await queue_task(
                    task_name="failing_task",
                    task_args=[789],
                )


# ---------------------------------------------------------------------------
# TestIsValidKeyType
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.asyncio
class TestIsValidKeyType:
    """Tests for is_valid_key_type() function."""

    @pytest.mark.parametrize(
        ("expected_type", "setup_value"),
        [
            ("hash", {"field": "value"}),
            ("string", "string_value"),
        ],
        ids=["hash_type", "string_type"],
    )
    async def test_returns_true_for_matching_type(
        self, redis_client: FakeRedis, expected_type: str, setup_value: Any
    ) -> None:
        """Test True returned when key type matches expected."""
        key = f"test:{expected_type}:key"

        if expected_type == "hash":
            await cast(Awaitable[int], redis_client.hset(key, mapping=setup_value))
        elif expected_type == "string":
            await redis_client.set(key, setup_value)

        result = await is_valid_key_type(redis_client, key, expected_type)

        assert result is True

    async def test_returns_false_for_nonexistent_key(
        self, redis_client: FakeRedis
    ) -> None:
        """Test False returned for non-existent key."""
        result = await is_valid_key_type(redis_client, "nonexistent", "hash")

        assert result is False

    async def test_returns_false_for_wrong_type(
        self, redis_client: FakeRedis
    ) -> None:
        """Test False returned when key type doesn't match."""
        await redis_client.set("string:key", "value")

        result = await is_valid_key_type(redis_client, "string:key", "hash")

        assert result is False


# ---------------------------------------------------------------------------
# TestEnsureValidHashKey
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.asyncio
class TestEnsureValidHashKey:
    """Tests for ensure_valid_hash_key() function."""

    async def test_creates_hash_when_key_not_exists(
        self, redis_client: FakeRedis
    ) -> None:
        """Test hash creation when key doesn't exist."""
        initial_data = {"status": "new", "created": "now"}

        await ensure_valid_hash_key(redis_client, "new:hash:key", initial_data)

        key_type = await redis_client.type("new:hash:key")
        assert key_type == b"hash"

        data = await cast(Awaitable[dict], redis_client.hgetall("new:hash:key"))
        assert data == {b'created': b'now', b'status': b'new'}

    async def test_keeps_valid_hash_key(self, redis_client: FakeRedis) -> None:
        """Test valid hash key is preserved."""
        await cast(
            Awaitable[int],
            redis_client.hset("existing:hash", mapping={"existing": "data"}),
        )

        await ensure_valid_hash_key(
            redis_client, "existing:hash", {"new": "data"}
        )

        # Original data should still exist
        data = await cast(Awaitable[dict], redis_client.hgetall("existing:hash"))
        assert data == {b'existing': b'data'}

    async def test_recreates_wrong_type_key(self, redis_client: FakeRedis) -> None:
        """Test wrong type key is deleted and recreated as hash."""
        await redis_client.set("string:to:hash", "string_value")

        await ensure_valid_hash_key(
            redis_client, "string:to:hash", {"converted": "to_hash"}
        )

        key_type = await redis_client.type("string:to:hash")
        assert key_type == b"hash"

    async def test_uses_custom_logger(
        self, redis_client: FakeRedis, mock_logger: Mock
    ) -> None:
        """Test custom logger is used when provided."""
        await redis_client.set("logged:key", "value")

        await ensure_valid_hash_key(
            redis_client, "logged:key", {"data": "value"}, mock_logger
        )

        mock_logger.warning.assert_called_with(
            "Status key logged:key is not a hash or doesn't exist, recreating"
        )

# ---------------------------------------------------------------------------
# TestProcessAnalysisDocument
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.asyncio
class TestProcessAnalysisDocument:
    """Tests for process_analysis_document() function."""

    async def test_raises_404_for_nonexistent_document(
        self, db_session: AsyncSession, mock_get_document_func: Mock
    ) -> None:
        """Test HTTPException 404 for non-existent document."""
        from fastapi import HTTPException

        mock_get_document_func.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await process_analysis_document(
                document_id=0,
                document_type="Brief",
                task_name="process_brief",
                force=False,
                get_document_func=mock_get_document_func,
                db=db_session,
            )

        assert exc_info.value.status_code == 404
        assert exc_info.value.detail == "Brief not found"

    async def test_queues_task_and_returns_job_id(
        self, db_session: AsyncSession, test_brief: Brief, mock_get_document_func: Mock
    ) -> None:
        """Test successful task queuing returns job ID."""
        mock_get_document_func.return_value = test_brief

        with patch("src.app.core.worker.utils.queue_task") as mock_queue:
            mock_queue.return_value = "test-job-id-123"

            result = await process_analysis_document(
                document_id=test_brief.id,
                document_type="Brief",
                task_name="process_brief",
                force=False,
                get_document_func=mock_get_document_func,
                db=db_session,
            )

            assert result == {"job_id": "test-job-id-123", "message": f"Brief {test_brief.id} processing started"}

    async def test_raises_500_on_queue_failure(
        self, db_session: AsyncSession, test_brief: Brief, mock_get_document_func: Mock
    ) -> None:
        """Test HTTPException 500 when queuing fails."""
        from fastapi import HTTPException

        mock_get_document_func.return_value = test_brief

        with patch("src.app.core.worker.utils.queue_task") as mock_queue:
            mock_queue.side_effect = Exception("Queue failed")

            with pytest.raises(HTTPException) as exc_info:
                await process_analysis_document(
                    document_id=test_brief.id,
                    document_type="Brief",
                    task_name="process_brief",
                    force=False,
                    get_document_func=mock_get_document_func,
                    db=db_session,
                )

            assert exc_info.value.status_code == 500
            assert exc_info.value.detail == "Error starting Brief processing: Queue failed"


# ---------------------------------------------------------------------------
# TestGetAnalysisProcessingStatus
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.asyncio
class TestGetAnalysisProcessingStatus:
    """Tests for get_analysis_processing_status() function."""

    async def test_raises_404_for_nonexistent_document(
        self,
        db_session: AsyncSession,
        mock_request_with_redis: Mock,
        mock_get_document_func: Mock,
    ) -> None:
        """Test HTTPException 404 for non-existent document."""
        from fastapi import HTTPException

        mock_get_document_func.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await get_analysis_processing_status(
                document_id=99999,
                document_type="brief",
                context_prefix="brief",
                get_document_func=mock_get_document_func,
                request=mock_request_with_redis,
                db=db_session,
            )

        assert exc_info.value.status_code == 404
        assert exc_info.value.detail == "Brief not found"

    async def test_returns_status_for_valid_document(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        redis_client: FakeRedis,
        mock_request_with_redis: Mock,
        mock_get_document_func: Mock,
    ) -> None:
        """Test status retrieval for valid document."""
        mock_get_document_func.return_value = test_brief

        # Set up graph metadata in Redis
        graph_key = f"task_graph:brief_{test_brief.id}"
        await cast(
            Awaitable[int],
            redis_client.hset(
                graph_key,
                mapping={"status": "running", "task_count": "3"},
            ),
        )

        result = await get_analysis_processing_status(
            document_id=test_brief.id,
            document_type="brief",
            context_prefix="brief",
            get_document_func=mock_get_document_func,
            request=mock_request_with_redis,
            db=db_session,
        )

        assert result == {
            'document_id': test_brief.id,
            'document_type': 'brief',
            'status': 'running',
            'progress': 0,
            'tasks': {},
            'start_time': None,
            'end_time': None
        }

    async def test_calculates_progress_correctly(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        redis_client: FakeRedis,
        mock_request_with_redis: Mock,
        mock_get_document_func: Mock,
    ) -> None:
        """Test progress calculation from task statuses."""
        mock_get_document_func.return_value = test_brief

        context_id = f"brief_{test_brief.id}"
        graph_key = f"task_graph:{context_id}"

        # Set up graph with 4 tasks
        await cast(
            Awaitable[int],
            redis_client.hset(graph_key, mapping={"status": "running", "task_count": "4"}),
        )

        # Mark 2 of 4 tasks as completed
        for i in range(2):
            task_key = f"task:{context_id}:task{i}"
            await cast(
                Awaitable[int],
                redis_client.hset(task_key, mapping={"status": "completed"}),
            )

        # Mark 2 as running
        for i in range(2, 4):
            task_key = f"task:{context_id}:task{i}"
            await cast(
                Awaitable[int],
                redis_client.hset(task_key, mapping={"status": "running"}),
            )

        result = await get_analysis_processing_status(
            document_id=test_brief.id,
            document_type="brief",
            context_prefix="brief",
            get_document_func=mock_get_document_func,
            request=mock_request_with_redis,
            db=db_session,
        )

        # 2 completed out of 4 = 50%
        assert result == {
            'document_id': test_brief.id,
            'document_type': 'brief',
            'status': 'running',
            'progress': 50,
            'tasks': {
                'task0': {'status': 'completed'},
                'task1': {'status': 'completed'},
                'task2': {'status': 'running'},
                'task3': {'status': 'running'}
            },
            'start_time': None,
            'end_time': None
        }
