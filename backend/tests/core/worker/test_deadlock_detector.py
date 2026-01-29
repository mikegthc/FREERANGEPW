"""Tests for DeadlockDetector implementation.

Tests cover:
- DeadlockDetector: Initialization, configuration
- _check_stuck_tasks: Task chain detection, threshold checking, malformed data handling
- _resolve_deadlock: Task chain cleanup, job re-enqueueing, database updates
- start_monitoring: Background task creation
- _monitor_loop: Error resilience, continuous monitoring
"""

import asyncio
from collections.abc import Awaitable
from datetime import UTC, datetime, timedelta
from typing import cast
from unittest.mock import AsyncMock, patch

import pytest
from arq import ArqRedis
from fakeredis.aioredis import FakeRedis
from freezegun import freeze_time
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.worker.deadlock_detector import DeadlockDetector
from src.app.models.tenant import Tenant
from src.app.models.user import User
from tests.factories import BriefFactory

# ---------------------------------------------------------------------------
# TestDeadlockDetectorInit
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestDeadlockDetectorInit:
    """Tests for DeadlockDetector.__init__() method."""

    def test_init_stores_redis_connection(self, arq_redis: ArqRedis) -> None:
        """Test that redis connection is stored correctly."""
        detector = DeadlockDetector(arq_redis)

        assert detector.redis is arq_redis

    def test_init_default_max_runtime_minutes(self, arq_redis: ArqRedis) -> None:
        """Test default max_runtime_minutes is 30."""
        detector = DeadlockDetector(arq_redis)

        assert detector.max_runtime_minutes == 30

    @pytest.mark.parametrize(
        "max_runtime",
        [10, 30, 60, 120],
        ids=["10_minutes", "30_minutes", "60_minutes", "120_minutes"],
    )
    def test_init_custom_max_runtime_minutes(
        self, arq_redis: ArqRedis, max_runtime: int
    ) -> None:
        """Test custom max_runtime_minutes values."""
        detector = DeadlockDetector(arq_redis, max_runtime_minutes=max_runtime)

        assert detector.max_runtime_minutes == max_runtime


# ---------------------------------------------------------------------------
# TestDeadlockDetectorCheckStuckTasks
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.asyncio
class TestDeadlockDetectorCheckStuckTasks:
    """Tests for DeadlockDetector._check_stuck_tasks() method."""

    async def test_check_stuck_tasks_no_task_chains_does_nothing(
        self, arq_redis: ArqRedis
    ) -> None:
        """Test no action when no task chains exist in Redis."""
        detector = DeadlockDetector(arq_redis)

        # Should complete without errors
        await detector._check_stuck_tasks()

    async def test_check_stuck_tasks_within_threshold_no_action(
        self, arq_redis: ArqRedis, redis_client: FakeRedis
    ) -> None:
        """Test tasks within max_runtime are not resolved."""
        detector = DeadlockDetector(arq_redis, max_runtime_minutes=30)
        brief_id = 123

        # Create task chain that started 10 minutes ago (within threshold)
        started_at = (datetime.now(UTC) - timedelta(minutes=10)).isoformat()
        task_key = f"document:{brief_id}:task_chain"
        await cast(
            Awaitable[int], redis_client.hset(task_key, "current_task", "process_keywords")
        )
        await cast(Awaitable[int], redis_client.hset(task_key, "started_at", started_at))

        with patch.object(
            detector, "_resolve_deadlock", new_callable=AsyncMock
        ) as mock_resolve:
            await detector._check_stuck_tasks()
            mock_resolve.assert_not_called()

    async def test_check_stuck_tasks_exceeded_threshold_triggers_resolve(
        self, arq_redis: ArqRedis, redis_client: FakeRedis
    ) -> None:
        """Test tasks exceeding max_runtime trigger deadlock resolution."""
        detector = DeadlockDetector(arq_redis, max_runtime_minutes=30)
        brief_id = 456

        # Create task chain that started 45 minutes ago (exceeds threshold)
        started_at = (datetime.now(UTC) - timedelta(minutes=45)).isoformat()
        task_key = f"document:{brief_id}:task_chain"
        await cast(
            Awaitable[int], redis_client.hset(task_key, "current_task", "competitor_scraping")
        )
        await cast(Awaitable[int], redis_client.hset(task_key, "started_at", started_at))

        with patch.object(
            detector, "_resolve_deadlock", new_callable=AsyncMock
        ) as mock_resolve:
            await detector._check_stuck_tasks()
            mock_resolve.assert_awaited_once_with(brief_id, "competitor_scraping")

    @pytest.mark.parametrize(
        ("minutes_elapsed", "max_runtime", "should_resolve"),
        [
            (29, 30, False),
            (30, 30, False),
            (31, 30, True),
            (60, 30, True),
            (10, 5, True),
        ],
        ids=["just_under", "exactly_at", "just_over", "well_over", "short_threshold"],
    )
    @freeze_time("2024-01-15 12:00:00", tz_offset=0)
    async def test_check_stuck_tasks_threshold_boundary(
        self,
        arq_redis: ArqRedis,
        redis_client: FakeRedis,
        minutes_elapsed: int,
        max_runtime: int,
        should_resolve: bool,
    ) -> None:
        """Test threshold boundary conditions."""
        detector = DeadlockDetector(arq_redis, max_runtime_minutes=max_runtime)
        brief_id = 789

        # With freezegun, datetime.now(UTC) is frozen at 2024-01-15 12:00:00 UTC
        started_at = (datetime.now(UTC) - timedelta(minutes=minutes_elapsed)).isoformat()
        task_key = f"document:{brief_id}:task_chain"
        await cast(Awaitable[int], redis_client.hset(task_key, "current_task", "test_task"))
        await cast(Awaitable[int], redis_client.hset(task_key, "started_at", started_at))

        with patch.object(
            detector, "_resolve_deadlock", new_callable=AsyncMock
        ) as mock_resolve:
            await detector._check_stuck_tasks()
            if should_resolve:
                mock_resolve.assert_awaited_once()
            else:
                mock_resolve.assert_not_called()

    async def test_check_stuck_tasks_multiple_task_chains(
        self, arq_redis: ArqRedis, redis_client: FakeRedis
    ) -> None:
        """Test handling multiple task chains with mixed statuses."""
        detector = DeadlockDetector(arq_redis, max_runtime_minutes=30)

        # Create 3 task chains: 2 stuck, 1 ok
        stuck_briefs = [100, 200]
        ok_brief = 300

        for brief_id in stuck_briefs:
            started_at = (datetime.now(UTC) - timedelta(minutes=45)).isoformat()
            task_key = f"document:{brief_id}:task_chain"
            await cast(
                Awaitable[int], redis_client.hset(task_key, "current_task", f"task_{brief_id}")
            )
            await cast(Awaitable[int], redis_client.hset(task_key, "started_at", started_at))

        # Ok brief - started 10 minutes ago
        started_at = (datetime.now(UTC) - timedelta(minutes=10)).isoformat()
        task_key = f"document:{ok_brief}:task_chain"
        await cast(Awaitable[int], redis_client.hset(task_key, "current_task", "task_300"))
        await cast(Awaitable[int], redis_client.hset(task_key, "started_at", started_at))

        with patch.object(
            detector, "_resolve_deadlock", new_callable=AsyncMock
        ) as mock_resolve:
            await detector._check_stuck_tasks()
            assert mock_resolve.await_count == 2
            # Verify correct briefs were resolved
            call_args = [call[0][0] for call in mock_resolve.await_args_list]
            assert set(call_args) == set(stuck_briefs)

    async def test_check_stuck_tasks_missing_current_task_skipped(
        self, arq_redis: ArqRedis, redis_client: FakeRedis
    ) -> None:
        """Test task chain without current_task is skipped."""
        detector = DeadlockDetector(arq_redis, max_runtime_minutes=30)
        brief_id = 111

        # Create task chain with only started_at
        started_at = (datetime.now(UTC) - timedelta(minutes=45)).isoformat()
        task_key = f"document:{brief_id}:task_chain"
        await cast(Awaitable[int], redis_client.hset(task_key, "started_at", started_at))

        with patch.object(
            detector, "_resolve_deadlock", new_callable=AsyncMock
        ) as mock_resolve:
            await detector._check_stuck_tasks()
            mock_resolve.assert_not_called()

    async def test_check_stuck_tasks_missing_started_at_skipped(
        self, arq_redis: ArqRedis, redis_client: FakeRedis
    ) -> None:
        """Test task chain without started_at is skipped."""
        detector = DeadlockDetector(arq_redis, max_runtime_minutes=30)
        brief_id = 222

        # Create task chain with only current_task
        task_key = f"document:{brief_id}:task_chain"
        await cast(Awaitable[int], redis_client.hset(task_key, "current_task", "some_task"))

        with patch.object(
            detector, "_resolve_deadlock", new_callable=AsyncMock
        ) as mock_resolve:
            await detector._check_stuck_tasks()
            mock_resolve.assert_not_called()

    async def test_check_stuck_tasks_malformed_brief_id_handled(
        self, arq_redis: ArqRedis, redis_client: FakeRedis
    ) -> None:
        """Test malformed task key with non-integer brief_id is handled."""
        detector = DeadlockDetector(arq_redis, max_runtime_minutes=30)

        # Create valid task chain to ensure processing continues after error
        valid_brief_id = 999
        started_at = (datetime.now(UTC) - timedelta(minutes=45)).isoformat()

        # Malformed key (non-integer brief_id)
        malformed_key = "document:not_an_int:task_chain"
        await cast(Awaitable[int], redis_client.hset(malformed_key, "current_task", "task"))
        await cast(Awaitable[int], redis_client.hset(malformed_key, "started_at", started_at))

        # Valid key
        valid_key = f"document:{valid_brief_id}:task_chain"
        await cast(Awaitable[int], redis_client.hset(valid_key, "current_task", "task"))
        await cast(Awaitable[int], redis_client.hset(valid_key, "started_at", started_at))

        with patch.object(
            detector, "_resolve_deadlock", new_callable=AsyncMock
        ) as mock_resolve:
            # Should not raise, should continue processing
            await detector._check_stuck_tasks()
            # Only valid brief should be resolved
            mock_resolve.assert_awaited_once_with(valid_brief_id, "task")

    async def test_check_stuck_tasks_malformed_datetime_handled(
        self, arq_redis: ArqRedis, redis_client: FakeRedis
    ) -> None:
        """Test malformed started_at datetime is handled gracefully."""
        detector = DeadlockDetector(arq_redis, max_runtime_minutes=30)
        brief_id = 333

        task_key = f"document:{brief_id}:task_chain"
        await cast(Awaitable[int], redis_client.hset(task_key, "current_task", "some_task"))
        await cast(
            Awaitable[int], redis_client.hset(task_key, "started_at", "not_a_valid_datetime")
        )

        with patch.object(
            detector, "_resolve_deadlock", new_callable=AsyncMock
        ) as mock_resolve:
            # Should not raise
            await detector._check_stuck_tasks()
            mock_resolve.assert_not_called()

    async def test_check_stuck_tasks_bytes_values_decoded(
        self, arq_redis: ArqRedis, redis_client: FakeRedis
    ) -> None:
        """Test that bytes values from Redis are properly decoded."""
        detector = DeadlockDetector(arq_redis, max_runtime_minutes=30)
        brief_id = 444

        started_at = (datetime.now(UTC) - timedelta(minutes=45)).isoformat()
        task_key = f"document:{brief_id}:task_chain"
        # Values stored as bytes in Redis
        await cast(Awaitable[int], redis_client.hset(task_key, "current_task", b"bytes_task"))
        await cast(Awaitable[int], redis_client.hset(task_key, "started_at", started_at.encode()))

        with patch.object(
            detector, "_resolve_deadlock", new_callable=AsyncMock
        ) as mock_resolve:
            await detector._check_stuck_tasks()
            mock_resolve.assert_awaited_once_with(brief_id, "bytes_task")


# ---------------------------------------------------------------------------
# TestDeadlockDetectorResolveDeadlock
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.asyncio
class TestDeadlockDetectorResolveDeadlock:
    """Tests for DeadlockDetector._resolve_deadlock() method."""

    async def test_resolve_deadlock_deletes_task_chain_key(
        self, arq_redis: ArqRedis, redis_client: FakeRedis
    ) -> None:
        """Test task chain key is deleted from Redis."""
        detector = DeadlockDetector(arq_redis)
        brief_id = 100

        # Create task chain key
        task_key = f"document:{brief_id}:task_chain"
        await cast(Awaitable[int], redis_client.hset(task_key, "current_task", "test"))

        # Verify key exists
        exists_before = await redis_client.exists(task_key)
        assert exists_before == 1

        with patch("src.app.core.worker.deadlock_detector.get_db_session") as mock_db:
            mock_session = AsyncMock()
            mock_session.get = AsyncMock(return_value=None)
            mock_db.return_value.__aenter__ = AsyncMock(return_value=mock_session)
            mock_db.return_value.__aexit__ = AsyncMock(return_value=None)

            await detector._resolve_deadlock(brief_id, "test_task")

        # Verify key deleted
        exists_after = await redis_client.exists(task_key)
        assert exists_after == 0

    async def test_resolve_deadlock_enqueues_job_with_correct_params(
        self, arq_redis: ArqRedis
    ) -> None:
        """Test process_brief_with_graph job is enqueued with correct parameters."""
        detector = DeadlockDetector(arq_redis)
        brief_id = 200

        with patch.object(arq_redis, "enqueue_job", new_callable=AsyncMock) as mock_enqueue:
            with patch("src.app.core.worker.deadlock_detector.get_db_session") as mock_db:
                mock_session = AsyncMock()
                mock_session.get = AsyncMock(return_value=None)
                mock_db.return_value.__aenter__ = AsyncMock(return_value=mock_session)
                mock_db.return_value.__aexit__ = AsyncMock(return_value=None)

                await detector._resolve_deadlock(brief_id, "stuck_task")

        mock_enqueue.assert_awaited_once_with(
            "process_brief_with_graph",
            brief_id,
            force=True,
            _job_id=f"brief_graph_{brief_id}",
        )

    async def test_resolve_deadlock_updates_brief_metadata(
        self,
        arq_redis: ArqRedis,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test brief analysis_metadata is updated with deadlock info."""
        # Create brief
        brief = BriefFactory.build(tenant=test_tenant, created_by=test_user)
        brief.analysis_metadata = {"existing": "data"}
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)
        brief_id = brief.id

        detector = DeadlockDetector(arq_redis)

        with patch("src.app.core.worker.deadlock_detector.get_db_session") as mock_db:
            mock_db.return_value.__aenter__ = AsyncMock(return_value=db_session)
            mock_db.return_value.__aexit__ = AsyncMock(return_value=None)

            await detector._resolve_deadlock(brief_id, "stuck_task")

        await db_session.refresh(brief)

        assert brief.analysis_metadata is not None
        assert brief.analysis_metadata["deadlock_resolved"] is True
        assert brief.analysis_metadata["deadlock_task"] == "stuck_task"
        assert "deadlock_resolved_at" in brief.analysis_metadata
        # Existing data preserved
        assert brief.analysis_metadata["existing"] == "data"

    async def test_resolve_deadlock_brief_not_found_no_error(
        self, arq_redis: ArqRedis
    ) -> None:
        """Test no error when brief doesn't exist in database."""
        detector = DeadlockDetector(arq_redis)
        non_existent_brief_id = 99999

        with patch("src.app.core.worker.deadlock_detector.get_db_session") as mock_db:
            mock_session = AsyncMock()
            mock_session.get = AsyncMock(return_value=None)  # Brief not found
            mock_session.commit = AsyncMock()
            mock_db.return_value.__aenter__ = AsyncMock(return_value=mock_session)
            mock_db.return_value.__aexit__ = AsyncMock(return_value=None)

            # Should not raise
            await detector._resolve_deadlock(non_existent_brief_id, "task")

        # Commit should not be called if brief not found
        mock_session.commit.assert_not_called()

    async def test_resolve_deadlock_with_null_analysis_metadata(
        self,
        arq_redis: ArqRedis,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test handling brief with null analysis_metadata."""
        brief = BriefFactory.build(tenant=test_tenant, created_by=test_user)
        brief.analysis_metadata = None
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)
        brief_id = brief.id

        detector = DeadlockDetector(arq_redis)

        with patch("src.app.core.worker.deadlock_detector.get_db_session") as mock_db:
            mock_db.return_value.__aenter__ = AsyncMock(return_value=db_session)
            mock_db.return_value.__aexit__ = AsyncMock(return_value=None)

            await detector._resolve_deadlock(brief_id, "task")

        await db_session.refresh(brief)

        assert brief.analysis_metadata is not None
        assert brief.analysis_metadata["deadlock_resolved"] is True

    async def test_resolve_deadlock_database_error_handled(
        self, arq_redis: ArqRedis
    ) -> None:
        """Test database errors are caught and logged."""
        detector = DeadlockDetector(arq_redis)
        brief_id = 500

        with patch("src.app.core.worker.deadlock_detector.get_db_session") as mock_db:
            mock_db.return_value.__aenter__ = AsyncMock(
                side_effect=Exception("Database connection failed")
            )

            # Should not raise - errors are caught
            await detector._resolve_deadlock(brief_id, "task")

    async def test_resolve_deadlock_redis_error_handled(self, arq_redis: ArqRedis) -> None:
        """Test Redis errors are caught and logged."""
        detector = DeadlockDetector(arq_redis)
        brief_id = 600

        with patch.object(
            arq_redis, "delete", new_callable=AsyncMock, side_effect=Exception("Redis error")
        ):
            # Should not raise - errors are caught
            await detector._resolve_deadlock(brief_id, "task")

    async def test_resolve_deadlock_enqueue_error_handled(self, arq_redis: ArqRedis) -> None:
        """Test job enqueue errors are caught and logged."""
        detector = DeadlockDetector(arq_redis)
        brief_id = 700

        with patch.object(
            arq_redis, "enqueue_job", new_callable=AsyncMock, side_effect=Exception("Enqueue failed")
        ):
            # Should not raise - errors are caught
            await detector._resolve_deadlock(brief_id, "task")


# ---------------------------------------------------------------------------
# TestDeadlockDetectorStartMonitoring
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.asyncio
class TestDeadlockDetectorStartMonitoring:
    """Tests for DeadlockDetector.start_monitoring() method."""

    async def test_start_monitoring_creates_background_task(
        self, arq_redis: ArqRedis
    ) -> None:
        """Test that start_monitoring creates an asyncio background task."""
        detector = DeadlockDetector(arq_redis)

        with patch("asyncio.create_task") as mock_create_task:
            await detector.start_monitoring()
            mock_create_task.assert_called_once()

    async def test_start_monitoring_passes_monitor_loop_coroutine(
        self, arq_redis: ArqRedis
    ) -> None:
        """Test that _monitor_loop coroutine is passed to create_task."""
        detector = DeadlockDetector(arq_redis)

        with patch("asyncio.create_task") as mock_create_task:
            await detector.start_monitoring()

            # Verify the argument is a coroutine
            call_args = mock_create_task.call_args[0][0]
            assert asyncio.iscoroutine(call_args)
            # Clean up the coroutine to avoid warning
            call_args.close()

    async def test_start_monitoring_returns_immediately(self, arq_redis: ArqRedis) -> None:
        """Test that start_monitoring returns without blocking."""
        detector = DeadlockDetector(arq_redis)

        with patch.object(detector, "_monitor_loop", new_callable=AsyncMock):
            # Should complete quickly (not wait for monitor loop)
            await asyncio.wait_for(detector.start_monitoring(), timeout=1.0)


# ---------------------------------------------------------------------------
# TestDeadlockDetectorMonitorLoop
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.asyncio
class TestDeadlockDetectorMonitorLoop:
    """Tests for DeadlockDetector._monitor_loop() method."""

    async def test_monitor_loop_calls_check_stuck_tasks(self, arq_redis: ArqRedis) -> None:
        """Test that _check_stuck_tasks is called in the loop."""
        detector = DeadlockDetector(arq_redis)
        call_count = 0

        async def mock_check() -> None:
            nonlocal call_count
            call_count += 1
            if call_count >= 2:
                raise asyncio.CancelledError()  # Stop the loop

        with patch.object(detector, "_check_stuck_tasks", side_effect=mock_check):
            with patch("asyncio.sleep", new_callable=AsyncMock):
                with pytest.raises(asyncio.CancelledError):
                    await detector._monitor_loop()

        assert call_count == 2

    async def test_monitor_loop_sleeps_60_seconds_between_checks(
        self, arq_redis: ArqRedis
    ) -> None:
        """Test that loop sleeps for 60 seconds between checks."""
        detector = DeadlockDetector(arq_redis)
        sleep_calls: list[float] = []

        async def mock_sleep(seconds: float) -> None:
            sleep_calls.append(seconds)
            if len(sleep_calls) >= 2:
                raise asyncio.CancelledError()

        with patch.object(detector, "_check_stuck_tasks", new_callable=AsyncMock):
            with patch("asyncio.sleep", side_effect=mock_sleep):
                with pytest.raises(asyncio.CancelledError):
                    await detector._monitor_loop()

        assert all(s == 60 for s in sleep_calls)

    async def test_monitor_loop_continues_after_check_error(
        self, arq_redis: ArqRedis
    ) -> None:
        """Test loop continues running after _check_stuck_tasks raises exception."""
        detector = DeadlockDetector(arq_redis)
        call_count = 0

        async def mock_check() -> None:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise ValueError("First call fails")
            if call_count >= 3:
                raise asyncio.CancelledError()

        with patch.object(detector, "_check_stuck_tasks", side_effect=mock_check):
            with patch("asyncio.sleep", new_callable=AsyncMock):
                with pytest.raises(asyncio.CancelledError):
                    await detector._monitor_loop()

        # Continued after first failure
        assert call_count == 3

    async def test_monitor_loop_logs_errors(self, arq_redis: ArqRedis) -> None:
        """Test that errors in _check_stuck_tasks are logged."""
        detector = DeadlockDetector(arq_redis)

        async def mock_check() -> None:
            raise ValueError("Test error message")

        with patch.object(detector, "_check_stuck_tasks", side_effect=mock_check):
            with patch("asyncio.sleep", side_effect=asyncio.CancelledError()):
                with patch(
                    "src.app.core.worker.deadlock_detector.logger"
                ) as mock_logger:
                    with pytest.raises(asyncio.CancelledError):
                        await detector._monitor_loop()

                    mock_logger.error.assert_called()
                    error_msg = mock_logger.error.call_args[0][0]
                    assert "Test error message" in error_msg

    async def test_monitor_loop_infinite_loop_structure(self, arq_redis: ArqRedis) -> None:
        """Test that loop runs indefinitely until cancelled."""
        detector = DeadlockDetector(arq_redis)
        iterations = 0
        max_iterations = 5

        async def mock_check() -> None:
            nonlocal iterations
            iterations += 1
            if iterations >= max_iterations:
                raise asyncio.CancelledError()

        with patch.object(detector, "_check_stuck_tasks", side_effect=mock_check):
            with patch("asyncio.sleep", new_callable=AsyncMock):
                with pytest.raises(asyncio.CancelledError):
                    await detector._monitor_loop()

        assert iterations == max_iterations


# ---------------------------------------------------------------------------
# TestDeadlockDetectorIntegration
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.asyncio
class TestDeadlockDetectorIntegration:
    """Integration tests for DeadlockDetector with real Redis operations."""

    async def test_full_deadlock_detection_and_resolution_flow(
        self,
        arq_redis: ArqRedis,
        redis_client: FakeRedis,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test complete flow: stuck task detection and resolution."""
        # Create brief
        brief = BriefFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)
        brief_id = brief.id

        # Create stuck task chain
        started_at = (datetime.now(UTC) - timedelta(minutes=45)).isoformat()
        task_key = f"document:{brief_id}:task_chain"
        await cast(Awaitable[int], redis_client.hset(task_key, "current_task", "stuck_task"))
        await cast(Awaitable[int], redis_client.hset(task_key, "started_at", started_at))

        detector = DeadlockDetector(arq_redis, max_runtime_minutes=30)

        with patch("src.app.core.worker.deadlock_detector.get_db_session") as mock_db:
            mock_db.return_value.__aenter__ = AsyncMock(return_value=db_session)
            mock_db.return_value.__aexit__ = AsyncMock(return_value=None)

            await detector._check_stuck_tasks()

        # Verify task chain deleted
        exists = await redis_client.exists(task_key)
        assert exists == 0

        # Verify brief metadata updated
        await db_session.refresh(brief)
        assert brief.analysis_metadata["deadlock_resolved"] is True
        assert brief.analysis_metadata["deadlock_task"] == "stuck_task"

    async def test_no_false_positives_on_active_tasks(
        self,
        arq_redis: ArqRedis,
        redis_client: FakeRedis,
    ) -> None:
        """Test that actively running tasks within threshold are not resolved."""
        detector = DeadlockDetector(arq_redis, max_runtime_minutes=30)
        brief_id = 888

        # Create recent task chain (5 minutes ago)
        started_at = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
        task_key = f"document:{brief_id}:task_chain"
        await cast(Awaitable[int], redis_client.hset(task_key, "current_task", "active_task"))
        await cast(Awaitable[int], redis_client.hset(task_key, "started_at", started_at))

        await detector._check_stuck_tasks()

        # Task chain should still exist
        exists = await redis_client.exists(task_key)
        assert exists == 1
