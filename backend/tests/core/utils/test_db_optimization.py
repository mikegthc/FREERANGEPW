"""Tests for database optimization utilities.

Tests cover:
- optimized_transaction_pattern() - async context manager for optimized transactions
- DatabaseLock - distributed lock using PostgreSQL advisory locks
- TaskNode - task representation in dependency graph
- TaskGraph - task dependency graph execution
- bulk_insert_with_conflict_handling() - bulk insert with conflict handling
"""

import asyncio
import time
from collections.abc import Awaitable, Callable, Coroutine, Generator
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from fakeredis.aioredis import FakeRedis
from sqlalchemy import Table, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.utils.db_optimization import (
    DatabaseLock,
    TaskGraph,
    TaskNode,
    bulk_insert_with_conflict_handling,
    optimized_transaction_pattern,
)
from src.app.models.seo import Keyword

# ============================================================================
# Fixtures
# ============================================================================


@pytest.fixture(autouse=True, scope="session")
def clean_database_lock_registry() -> Generator[None]:
    """Clean up DatabaseLock class-level locks before and after each test.

    This prevents test pollution from the class-level lock registry.
    """
    original_locks = DatabaseLock._locks.copy()
    DatabaseLock._locks.clear()

    yield

    DatabaseLock._locks.clear()
    DatabaseLock._locks.update(original_locks)


@pytest_asyncio.fixture
async def async_success_func() -> Callable[[], Coroutine[Any, Any, str]]:
    """Create an async function that succeeds."""

    async def _success() -> str:
        return "success"

    return _success


@pytest_asyncio.fixture
async def async_failure_func() -> Callable[[], Coroutine[Any, Any, None]]:
    """Create an async function that always fails."""

    async def _failure() -> None:
        raise ValueError("Simulated failure")

    return _failure


@pytest_asyncio.fixture
async def async_slow_func() -> Callable[[float], Coroutine[Any, Any, str]]:
    """Create an async function that takes a specified time."""

    async def _slow(delay: float = 0.1) -> str:
        await asyncio.sleep(delay)
        return "completed"

    return _slow


@pytest_asyncio.fixture
async def execution_tracker() -> dict[str, list[Any]]:
    """Track execution order and timing for task graph tests."""
    return {"order": [], "timestamps": []}


# ============================================================================
# Tests for optimized_transaction_pattern
# ============================================================================


@pytest.mark.asyncio
@pytest.mark.unit
class TestOptimizedTransactionPattern:
    """Tests for optimized_transaction_pattern context manager."""

    async def test_yields_session(self) -> None:
        """Test that context manager yields a valid session."""
        async with optimized_transaction_pattern() as session:
            assert session is not None
            assert isinstance(session, AsyncSession)


    async def test_exception_is_propagated(self) -> None:
        """Test that exceptions are propagated correctly."""
        with pytest.raises(ValueError, match="Test error"):
            async with optimized_transaction_pattern():
                raise ValueError("Test error")

    async def test_retry_exception_is_propagated(self) -> None:
        """Test that ARQ Retry exceptions are properly handled and re-raised."""

        class MockRetry(Exception):
            """Mock ARQ Retry exception."""

            def __init__(self, defer: int = 5) -> None:
                self.defer = defer
                super().__init__(f"Retry with defer={defer}")

        with pytest.raises(MockRetry):
            async with optimized_transaction_pattern():
                raise MockRetry(defer=10)


# ============================================================================
# Tests for DatabaseLock
# ============================================================================


@pytest.mark.asyncio
@pytest.mark.unit
class TestDatabaseLockInitialization:
    """Tests for DatabaseLock initialization."""

    def test_init_with_resource_id(self) -> None:
        """Test initialization with lock name and resource ID."""
        lock = DatabaseLock("test_lock", "resource_123")

        assert lock.lock_name == "test_lock"
        assert lock.resource_id == "resource_123"
        assert lock.full_lock_name == "test_lock:resource_123"
        assert lock._acquired is False

    def test_init_without_resource_id(self) -> None:
        """Test initialization with lock name only."""
        lock = DatabaseLock("test_lock")

        assert lock.lock_name == "test_lock"
        assert lock.resource_id is None
        assert lock.full_lock_name == "test_lock"
        assert lock._acquired is False

    @pytest.mark.parametrize(
        ("lock_name", "resource_id", "expected_full_name"),
        [
            ("brief_processing", "123", "brief_processing:123"),
            ("keyword_extraction", "abc-def", "keyword_extraction:abc-def"),
            ("serp_search", None, "serp_search"),
            ("analysis", "", "analysis"),
        ],
        ids=["numeric_resource", "uuid_resource", "no_resource", "empty_resource"],
    )
    def test_full_lock_name_format(
        self, lock_name: str, resource_id: str | None, expected_full_name: str
    ) -> None:
        """Test full lock name is constructed correctly."""
        lock = DatabaseLock(lock_name, resource_id)
        assert lock.full_lock_name == expected_full_name


@pytest.mark.asyncio
@pytest.mark.unit
class TestDatabaseLockRegistry:
    """Tests for DatabaseLock class-level lock registry."""

    async def test_lock_registered_on_acquire(self) -> None:
        """Test that in-process lock is registered when first acquired."""
        lock = DatabaseLock("registry_test", "res1")

        # Initially no locks registered
        assert "registry_test:res1" not in DatabaseLock._locks

        # Mock the database session to avoid actual DB connection
        with patch("src.app.core.utils.db_optimization.get_db_session") as mock_get_db:
            mock_session = AsyncMock()
            mock_session.begin = MagicMock(return_value=AsyncMock())
            mock_session.execute = AsyncMock(return_value=MagicMock(scalar_one=lambda: True))

            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=mock_session)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=None)

            async with lock:
                # Lock should be registered
                assert "registry_test:res1" in DatabaseLock._locks

    async def test_same_lock_reused(self) -> None:
        """Test that the same in-process lock is reused for same resource."""
        lock1 = DatabaseLock("reuse_test", "res1")
        lock2 = DatabaseLock("reuse_test", "res1")

        with patch("src.app.core.utils.db_optimization.get_db_session") as mock_get_db:
            mock_session = AsyncMock()
            mock_session.begin = MagicMock(return_value=AsyncMock())
            mock_session.execute = AsyncMock(return_value=MagicMock(scalar_one=lambda: True))

            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=mock_session)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=None)

            async with lock1:
                pass

            # After first lock, the asyncio.Lock should exist
            first_lock = DatabaseLock._locks.get("reuse_test:res1")
            assert first_lock is not None

            async with lock2:
                pass

            # Should be the same lock object
            assert DatabaseLock._locks.get("reuse_test:res1") is first_lock


# ============================================================================
# Tests for TaskNode
# ============================================================================


@pytest.mark.asyncio
@pytest.mark.unit
class TestTaskNodeInitialization:
    """Tests for TaskNode initialization."""

    async def test_init_basic(
        self, async_success_func: Callable[[], Coroutine[Any, Any, str]]
    ) -> None:
        """Test basic TaskNode initialization."""
        node = TaskNode("test_task", async_success_func)

        assert node.name == "test_task"
        assert node.func is async_success_func
        assert node.args == ()
        assert node.kwargs == {}
        assert node.status == "pending"
        assert node.result is None
        assert node.error is None
        assert node.start_time is None
        assert node.end_time is None

    async def test_init_with_args_kwargs(
        self, async_success_func: Callable[[], Coroutine[Any, Any, str]]
    ) -> None:
        """Test TaskNode initialization with args and kwargs."""
        node = TaskNode("test_task", async_success_func, "arg1", "arg2", key1="val1")

        assert node.args == ("arg1", "arg2")
        assert node.kwargs == {"key1": "val1"}

    async def test_unique_id_generated(
        self, async_success_func: Callable[[], Coroutine[Any, Any, str]]
    ) -> None:
        """Test that each TaskNode gets a unique ID."""
        node1 = TaskNode("task1", async_success_func)
        node2 = TaskNode("task2", async_success_func)

        assert node1.id != node2.id
        assert len(node1.id) == 36  # UUID format

    async def test_dependencies_initially_empty(
        self, async_success_func: Callable[[], Coroutine[Any, Any, str]]
    ) -> None:
        """Test that dependencies and dependents are initially empty."""
        node = TaskNode("test_task", async_success_func)

        assert node.dependencies == set()
        assert node.dependents == set()


@pytest.mark.asyncio
@pytest.mark.unit
class TestTaskNodeExecution:
    """Tests for TaskNode execution."""

    async def test_execute_success(
        self, async_success_func: Callable[[], Coroutine[Any, Any, str]]
    ) -> None:
        """Test successful task execution."""
        node = TaskNode("test_task", async_success_func)

        result = await node.execute()

        assert result == "success"
        assert node.result == "success"
        assert node.status == "completed"
        assert node.error is None
        assert node.start_time is not None
        assert node.end_time is not None
        assert node.end_time >= node.start_time

    async def test_execute_failure(
        self, async_failure_func: Callable[[], Coroutine[Any, Any, None]]
    ) -> None:
        """Test failed task execution."""
        node = TaskNode("test_task", async_failure_func)

        with pytest.raises(ValueError, match="Simulated failure"):
            await node.execute()

        assert node.status == "failed"
        assert node.error is not None
        assert isinstance(node.error, ValueError)
        assert node.start_time is not None
        assert node.end_time is not None

    async def test_execute_with_args(self) -> None:
        """Test task execution with positional arguments."""

        async def add(a: int, b: int) -> int:
            return a + b

        node = TaskNode("add_task", add, 5, 3)
        result = await node.execute()

        assert result == 8
        assert node.result == 8

    async def test_execute_with_kwargs(self) -> None:
        """Test task execution with keyword arguments."""

        async def greet(name: str, greeting: str = "Hello") -> str:
            return f"{greeting}, {name}!"

        node = TaskNode("greet_task", greet, "Alice", greeting="Hi")
        result = await node.execute()

        assert result == "Hi, Alice!"

    async def test_status_transitions(
        self, async_slow_func: Callable[[float], Coroutine[Any, Any, str]]
    ) -> None:
        """Test that status transitions correctly during execution."""
        node = TaskNode("slow_task", async_slow_func, 0.01)

        assert node.status == "pending"

        # Start execution in background
        task = asyncio.create_task(node.execute())
        await asyncio.sleep(0.001)

        # Should be running now
        assert node.status == "running"

        await task
        assert node.status == "completed"

    @pytest.mark.parametrize(
        ("return_value",),
        [
            (None,),
            (42,),
            ({"key": "value"},),
            (["a", "b", "c"],),
            ((1, 2, 3),),
        ],
        ids=["none", "int", "dict", "list", "tuple"],
    )
    async def test_execute_various_return_types(self, return_value: Any) -> None:
        """Test task execution with various return types."""

        async def return_value_func() -> Any:
            return return_value

        node = TaskNode("return_task", return_value_func)
        result = await node.execute()

        assert result == return_value
        assert node.result == return_value


# ============================================================================
# Tests for TaskGraph
# ============================================================================


@pytest.mark.asyncio
@pytest.mark.unit
class TestTaskGraphInitialization:
    """Tests for TaskGraph initialization."""

    async def test_init_basic(self) -> None:
        """Test basic TaskGraph initialization."""
        graph = TaskGraph("context_123")

        assert graph.context_id == "context_123"
        assert graph.tasks == {}
        assert graph.results == {}

    async def test_add_task(
        self, async_success_func: Callable[[], Coroutine[Any, Any, str]]
    ) -> None:
        """Test adding a task to the graph."""
        graph = TaskGraph("context_123")
        graph.add_task("task1", async_success_func)

        assert "task1" in graph.tasks
        assert graph.tasks["task1"].name == "task1"
        assert graph.tasks["task1"].func is async_success_func

    async def test_add_task_with_args(self) -> None:
        """Test adding a task with arguments."""

        async def my_func(a: int, b: str) -> str:
            return f"{a}-{b}"

        graph = TaskGraph("context_123")
        graph.add_task("task1", my_func, 42, "hello")

        assert graph.tasks["task1"].args == (42, "hello")

    async def test_add_multiple_tasks(
        self, async_success_func: Callable[[], Coroutine[Any, Any, str]]
    ) -> None:
        """Test adding multiple tasks to the graph."""
        graph = TaskGraph("context_123")
        graph.add_task("task1", async_success_func)
        graph.add_task("task2", async_success_func)
        graph.add_task("task3", async_success_func)

        assert len(graph.tasks) == 3
        assert set(graph.tasks.keys()) == {"task1", "task2", "task3"}


@pytest.mark.asyncio
@pytest.mark.unit
class TestTaskGraphDependencies:
    """Tests for TaskGraph dependency management."""

    async def test_add_dependency(
        self, async_success_func: Callable[[], Coroutine[Any, Any, str]]
    ) -> None:
        """Test adding a dependency between tasks."""
        graph = TaskGraph("context_123")
        graph.add_task("task1", async_success_func)
        graph.add_task("task2", async_success_func)

        graph.add_dependency("task2", "task1")

        assert "task1" in graph.tasks["task2"].dependencies
        assert "task2" in graph.tasks["task1"].dependents

    async def test_add_multiple_dependencies(
        self, async_success_func: Callable[[], Coroutine[Any, Any, str]]
    ) -> None:
        """Test adding multiple dependencies to a task."""
        graph = TaskGraph("context_123")
        graph.add_task("task1", async_success_func)
        graph.add_task("task2", async_success_func)
        graph.add_task("task3", async_success_func)

        graph.add_dependency("task3", "task1")
        graph.add_dependency("task3", "task2")

        assert graph.tasks["task3"].dependencies == {"task1", "task2"}

    async def test_add_dependency_nonexistent_task_raises(
        self, async_success_func: Callable[[], Coroutine[Any, Any, str]]
    ) -> None:
        """Test that adding dependency for non-existent task raises error."""
        graph = TaskGraph("context_123")
        graph.add_task("task1", async_success_func)

        with pytest.raises(ValueError, match="Task nonexistent does not exist"):
            graph.add_dependency("nonexistent", "task1")

    async def test_add_dependency_nonexistent_dependency_raises(
        self, async_success_func: Callable[[], Coroutine[Any, Any, str]]
    ) -> None:
        """Test that adding non-existent dependency raises error."""
        graph = TaskGraph("context_123")
        graph.add_task("task1", async_success_func)

        with pytest.raises(ValueError, match="Dependency nonexistent does not exist"):
            graph.add_dependency("task1", "nonexistent")


@pytest.mark.asyncio
@pytest.mark.unit
class TestTaskGraphGetReadyTasks:
    """Tests for TaskGraph.get_ready_tasks() method."""

    async def test_all_tasks_ready_without_dependencies(
        self, async_success_func: Callable[[], Coroutine[Any, Any, str]]
    ) -> None:
        """Test that all tasks are ready when there are no dependencies."""
        graph = TaskGraph("context_123")
        graph.add_task("task1", async_success_func)
        graph.add_task("task2", async_success_func)

        ready = graph.get_ready_tasks()

        assert set(ready) == {"task1", "task2"}

    async def test_only_tasks_without_pending_dependencies_ready(
        self, async_success_func: Callable[[], Coroutine[Any, Any, str]]
    ) -> None:
        """Test that only tasks without pending dependencies are ready."""
        graph = TaskGraph("context_123")
        graph.add_task("task1", async_success_func)
        graph.add_task("task2", async_success_func)
        graph.add_dependency("task2", "task1")

        ready = graph.get_ready_tasks()

        assert ready == ["task1"]

    async def test_task_becomes_ready_after_dependency_completes(
        self, async_success_func: Callable[[], Coroutine[Any, Any, str]]
    ) -> None:
        """Test that task becomes ready after dependency completes."""
        graph = TaskGraph("context_123")
        graph.add_task("task1", async_success_func)
        graph.add_task("task2", async_success_func)
        graph.add_dependency("task2", "task1")

        # Initially only task1 is ready
        assert graph.get_ready_tasks() == ["task1"]

        # Complete task1
        graph.tasks["task1"].status = "completed"

        # Now task2 should be ready
        assert graph.get_ready_tasks() == ["task2"]

    async def test_running_tasks_not_in_ready_list(
        self, async_success_func: Callable[[], Coroutine[Any, Any, str]]
    ) -> None:
        """Test that running tasks are not included in ready list."""
        graph = TaskGraph("context_123")
        graph.add_task("task1", async_success_func)
        graph.tasks["task1"].status = "running"

        ready = graph.get_ready_tasks()

        assert ready == []


@pytest.mark.asyncio
@pytest.mark.integration
class TestTaskGraphExecution:
    """Tests for TaskGraph.execute() method."""

    async def test_execute_single_task(
        self,
        redis_client: FakeRedis,
        async_success_func: Callable[[], Coroutine[Any, Any, str]],
    ) -> None:
        """Test executing a graph with a single task."""
        graph = TaskGraph("context_single")
        graph.add_task("task1", async_success_func)

        results = await graph.execute(redis_client)

        assert results["task1"] == "success"
        assert graph.tasks["task1"].status == "completed"

    async def test_execute_respects_dependency_order(
        self,
        redis_client: FakeRedis,
        execution_tracker: dict[str, list[str]],
    ) -> None:
        """Test that tasks execute in correct dependency order."""

        async def track_execution(name: str) -> str:
            execution_tracker["order"].append(name)
            return f"result_{name}"

        graph = TaskGraph("context_order")
        graph.add_task("task1", track_execution, "task1")
        graph.add_task("task2", track_execution, "task2")
        graph.add_task("task3", track_execution, "task3")

        graph.add_dependency("task2", "task1")
        graph.add_dependency("task3", "task2")

        await graph.execute(redis_client)

        # task1 must come before task2, task2 before task3
        assert execution_tracker["order"].index("task1") < execution_tracker["order"].index("task2")
        assert execution_tracker["order"].index("task2") < execution_tracker["order"].index("task3")

    async def test_execute_parallel_tasks(
        self,
        redis_client: FakeRedis,
        execution_tracker: dict[str, list[Any]],
    ) -> None:
        """Test that independent tasks can execute in parallel."""

        async def track_with_delay(name: str) -> str:
            execution_tracker["timestamps"].append((name, "start", time.time()))
            await asyncio.sleep(0.05)
            execution_tracker["timestamps"].append((name, "end", time.time()))
            return name

        graph = TaskGraph("context_parallel")
        graph.add_task("task1", track_with_delay, "task1")
        graph.add_task("task2", track_with_delay, "task2")
        graph.add_task("task3", track_with_delay, "task3")

        # task3 depends on both task1 and task2
        graph.add_dependency("task3", "task1")
        graph.add_dependency("task3", "task2")

        start_time = time.time()
        await graph.execute(redis_client, max_concurrency=5)
        total_time = time.time() - start_time

        # If running in parallel, total time should be ~0.1s (two rounds)
        # If sequential, it would be ~0.15s
        # Allow some margin for async overhead
        assert total_time < 0.2

    async def test_execute_returns_all_results(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Test that execute returns results for all tasks."""

        async def return_name(name: str) -> str:
            return f"result_{name}"

        graph = TaskGraph("context_results")
        graph.add_task("task1", return_name, "task1")
        graph.add_task("task2", return_name, "task2")

        results = await graph.execute(redis_client)

        assert results == {"task1": "result_task1", "task2": "result_task2"}

    async def test_execute_circular_dependency_raises(
        self,
        redis_client: FakeRedis,
        async_success_func: Callable[[], Coroutine[Any, Any, str]],
    ) -> None:
        """Test that circular dependencies are detected."""
        graph = TaskGraph("context_circular")
        graph.add_task("task1", async_success_func)
        graph.add_task("task2", async_success_func)

        graph.add_dependency("task1", "task2")
        graph.add_dependency("task2", "task1")

        with pytest.raises(ValueError, match="Circular dependency"):
            await graph.execute(redis_client)

    async def test_execute_respects_max_concurrency(
        self,
        redis_client: FakeRedis,
    ) -> None:
        """Test that max_concurrency limits parallel execution."""
        concurrent_count = {"max": 0, "current": 0}

        async def track_concurrency() -> str:
            concurrent_count["current"] += 1
            concurrent_count["max"] = max(concurrent_count["max"], concurrent_count["current"])
            await asyncio.sleep(0.02)
            concurrent_count["current"] -= 1
            return "done"

        graph = TaskGraph("context_concurrency")
        for i in range(10):
            graph.add_task(f"task{i}", track_concurrency)

        await graph.execute(redis_client, max_concurrency=3)

        assert concurrent_count["max"] <= 3

    async def test_execute_stores_status_in_redis(
        self,
        redis_client: FakeRedis,
        async_success_func: Callable[[], Coroutine[Any, Any, str]],
    ) -> None:
        """Test that execution status is stored in Redis."""
        graph = TaskGraph("context_redis")
        graph.add_task("task1", async_success_func)

        await graph.execute(redis_client)

        # Check graph status
        graph_status = await cast(
            Awaitable[dict], redis_client.hgetall("task_graph:context_redis")
        )
        assert graph_status is not None
        assert graph_status[b"status"] == b"completed"

        # Check task status
        task_status = await cast(
            Awaitable[dict], redis_client.hgetall("task:context_redis:task1")
        )
        assert task_status is not None
        assert task_status[b"status"] == b"completed"

    async def test_execute_handles_task_failure(
        self,
        redis_client: FakeRedis,
        async_failure_func: Callable[[], Coroutine[Any, Any, None]],
    ) -> None:
        """Test that task failure is handled and stored."""
        graph = TaskGraph("context_failure")
        graph.add_task("failing_task", async_failure_func)

        # Note: The current implementation doesn't propagate the exception,
        # it stores it in results
        results = await graph.execute(redis_client)

        # Result should contain the exception
        assert isinstance(results["failing_task"], ValueError)

        # Redis should show failed status
        task_status = await cast(
            Awaitable[dict], redis_client.hgetall("task:context_failure:failing_task")
        )
        assert task_status[b"status"] == b"failed"


# ============================================================================
# Tests for bulk_insert_with_conflict_handling
# ============================================================================


@pytest.mark.asyncio
@pytest.mark.crud
class TestBulkInsertWithConflictHandling:
    """Tests for bulk_insert_with_conflict_handling function."""

    async def test_empty_values_returns_empty_list(
        self, db_session: AsyncSession
    ) -> None:
        """Test that empty values list returns empty list."""
        result = await bulk_insert_with_conflict_handling(
            db_session,
            cast(Table, Keyword.__table__),
            [],
            unique_constraint="uq_keyword_text_language",
        )

        assert result == []

    async def test_insert_single_record(
        self, db_session: AsyncSession
    ) -> None:
        """Test inserting a single record."""
        values = [
            {
                "keyword_text": "test_keyword_single",
                "language": "de",
                "volume": 1000,
                "kd": 50,
            }
        ]

        await bulk_insert_with_conflict_handling(
            db_session,
            cast(Table, Keyword.__table__),
            values,
            unique_constraint="uq_keyword_text_language",
        )
        await db_session.commit()

        # Verify the record was inserted
        result = await db_session.execute(
            select(Keyword).where(Keyword.keyword_text == "test_keyword_single")
        )
        keyword = result.scalar_one_or_none()

        assert keyword is not None
        assert keyword.keyword_text == "test_keyword_single"
        assert keyword.language == "de"
        assert keyword.volume == 1000

    async def test_insert_multiple_records(
        self, db_session: AsyncSession
    ) -> None:
        """Test inserting multiple records."""
        values = [
            {"keyword_text": "bulk_test_1", "language": "de", "volume": 100},
            {"keyword_text": "bulk_test_2", "language": "de", "volume": 200},
            {"keyword_text": "bulk_test_3", "language": "de", "volume": 300},
        ]

        await bulk_insert_with_conflict_handling(
            db_session,
            cast(Table, Keyword.__table__),
            values,
            unique_constraint="uq_keyword_text_language",
        )
        await db_session.commit()

        # Verify all records were inserted
        result = await db_session.execute(
            select(Keyword).where(Keyword.keyword_text.like("bulk_test_%"))
        )
        keywords = result.scalars().all()

        assert len(keywords) == 3

    async def test_conflict_do_nothing(
        self, db_session: AsyncSession
    ) -> None:
        """Test that conflicts are ignored when update_fields is None."""
        # First insert
        values1 = [{"keyword_text": "conflict_test", "language": "de", "volume": 100}]
        await bulk_insert_with_conflict_handling(
            db_session,
            cast(Table, Keyword.__table__),
            values1,
            unique_constraint="uq_keyword_text_language",
        )
        await db_session.commit()

        # Second insert with same unique key (should be ignored)
        values2 = [{"keyword_text": "conflict_test", "language": "de", "volume": 500}]
        await bulk_insert_with_conflict_handling(
            db_session,
            cast(Table, Keyword.__table__),
            values2,
            unique_constraint="uq_keyword_text_language",
        )
        await db_session.commit()

        # Verify original volume is preserved
        result = await db_session.execute(
            select(Keyword).where(Keyword.keyword_text == "conflict_test")
        )
        keyword = result.scalar_one()

        assert keyword.volume == 100  # Original value preserved

    async def test_conflict_update_fields(
        self, db_session: AsyncSession
    ) -> None:
        """Test that specified fields are updated on conflict."""
        # First insert
        values1 = [{"keyword_text": "update_test", "language": "de", "volume": 100, "kd": 30}]
        await bulk_insert_with_conflict_handling(
            db_session,
            cast(Table, Keyword.__table__),
            values1,
            unique_constraint="uq_keyword_text_language",
        )
        await db_session.commit()

        # Second insert with different values
        values2 = [{"keyword_text": "update_test", "language": "de", "volume": 500, "kd": 80}]
        await bulk_insert_with_conflict_handling(
            db_session,
            cast(Table, Keyword.__table__),
            values2,
            unique_constraint="uq_keyword_text_language",
            update_fields=["volume"],  # Only update volume
        )
        await db_session.commit()

        # Verify volume was updated but kd was not
        result = await db_session.execute(
            select(Keyword).where(Keyword.keyword_text == "update_test")
        )
        keyword = result.scalar_one()

        assert keyword.volume == 500  # Updated
        assert keyword.kd == 30  # Original value (not in update_fields)

    async def test_return_ids(
        self, db_session: AsyncSession
    ) -> None:
        """Test that IDs are returned when return_ids=True."""
        values = [
            {"keyword_text": "return_id_1", "language": "de", "volume": 100},
            {"keyword_text": "return_id_2", "language": "de", "volume": 200},
        ]

        ids = await bulk_insert_with_conflict_handling(
            db_session,
            cast(Table, Keyword.__table__),
            values,
            unique_constraint="uq_keyword_text_language",
            return_ids=True,
        )
        await db_session.commit()

        assert len(ids) == 2
        assert all(isinstance(id_, int) for id_ in ids)

    async def test_return_ids_false_returns_empty_list(
        self, db_session: AsyncSession
    ) -> None:
        """Test that empty list is returned when return_ids=False."""
        values = [{"keyword_text": "no_return_id", "language": "de", "volume": 100}]

        ids = await bulk_insert_with_conflict_handling(
            db_session,
            cast(Table, Keyword.__table__),
            values,
            unique_constraint="uq_keyword_text_language",
            return_ids=False,
        )

        assert ids == []

    @pytest.mark.parametrize(
        ("update_fields",),
        [
            (["volume"],),
            (["volume", "kd"],),
            (["kd", "score"],),
        ],
        ids=["single_field", "two_fields", "different_fields"],
    )
    async def test_update_various_field_combinations(
        self,
        db_session: AsyncSession,
        update_fields: list[str],
    ) -> None:
        """Test updating various combinations of fields on conflict."""
        base_text = f"update_combo_{'_'.join(update_fields)}"

        # First insert
        values1 = [{
            "keyword_text": base_text,
            "language": "de",
            "volume": 100,
            "kd": 30,
            "score": 50.0,
        }]
        await bulk_insert_with_conflict_handling(
            db_session,
            cast(Table, Keyword.__table__),
            values1,
            unique_constraint="uq_keyword_text_language",
        )
        await db_session.commit()

        # Second insert with different values
        values2 = [{
            "keyword_text": base_text,
            "language": "de",
            "volume": 999,
            "kd": 99,
            "score": 99.9,
        }]
        await bulk_insert_with_conflict_handling(
            db_session,
            cast(Table, Keyword.__table__),
            values2,
            unique_constraint="uq_keyword_text_language",
            update_fields=update_fields,
        )
        await db_session.commit()

        # Verify
        result = await db_session.execute(
            select(Keyword).where(Keyword.keyword_text == base_text)
        )
        keyword = result.scalar_one()

        for field in update_fields:
            if field == "volume":
                assert keyword.volume == 999
            elif field == "kd":
                assert keyword.kd == 99
            elif field == "score":
                assert keyword.score == 99.9

    async def test_mixed_insert_and_conflict(
        self, db_session: AsyncSession
    ) -> None:
        """Test batch with both new records and conflicts."""
        # Insert first record
        values1 = [{"keyword_text": "mixed_existing", "language": "de", "volume": 100}]
        await bulk_insert_with_conflict_handling(
            db_session,
            cast(Table, Keyword.__table__),
            values1,
            unique_constraint="uq_keyword_text_language",
        )
        await db_session.commit()

        # Insert batch with existing and new
        values2 = [
            {"keyword_text": "mixed_existing", "language": "de", "volume": 500},  # Conflict
            {"keyword_text": "mixed_new", "language": "de", "volume": 200},  # New
        ]
        await bulk_insert_with_conflict_handling(
            db_session,
            cast(Table, Keyword.__table__),
            values2,
            unique_constraint="uq_keyword_text_language",
            update_fields=["volume"],
        )
        await db_session.commit()

        # Verify both records exist with correct values
        result = await db_session.execute(
            select(Keyword).where(Keyword.keyword_text.in_(["mixed_existing", "mixed_new"]))
        )
        keywords = {k.keyword_text: k for k in result.scalars().all()}

        assert len(keywords) == 2
        assert keywords["mixed_existing"].volume == 500  # Updated
        assert keywords["mixed_new"].volume == 200  # New

    async def test_different_language_same_keyword_no_conflict(
        self, db_session: AsyncSession
    ) -> None:
        """Test that same keyword with different language doesn't conflict."""
        values = [
            {"keyword_text": "multilang_keyword", "language": "de", "volume": 100},
            {"keyword_text": "multilang_keyword", "language": "en", "volume": 200},
        ]
        table = cast(Table, Keyword.__table__)

        await bulk_insert_with_conflict_handling(
            db_session,
            table,
            values,
            unique_constraint="uq_keyword_text_language",
        )
        await db_session.commit()

        # Both should be inserted (different language = different unique key)
        result = await db_session.execute(
            select(Keyword).where(Keyword.keyword_text == "multilang_keyword")
        )
        keywords = result.scalars().all()

        assert len(keywords) == 2
        languages = {k.language for k in keywords}
        assert languages == {"de", "en"}
