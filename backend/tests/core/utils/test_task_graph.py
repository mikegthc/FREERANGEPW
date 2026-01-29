"""Tests for TaskGraph implementation.

Tests cover:
- TaskNode: Initialization, execution, status tracking
- TaskGraph: Task management, dependency handling, execution orchestration
- Concurrency: Semaphore limits, concurrent updates
- Error handling: GenerationFailedError propagation, circular dependencies
- Redis integration: Status tracking, result storage
"""

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from typing import Any, cast

import pytest
from fakeredis.aioredis import FakeRedis

from src.app.core.exceptions.generation_exceptions import GenerationFailedError
from src.app.core.utils.task_graph import TaskGraph, TaskNode


# ---------------------------------------------------------------------------
# Local Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def task_graph() -> TaskGraph:
    """Create a TaskGraph instance for testing."""
    return TaskGraph(context_id="test-context-123")


@pytest.fixture
def async_success_func() -> Callable[..., Awaitable[str]]:
    """Create an async function that succeeds."""

    async def _success(*_args: Any, **_kwargs: Any) -> str:
        return "success"

    return _success


@pytest.fixture
def async_failure_func() -> Callable[..., Awaitable[None]]:
    """Create an async function that always fails."""

    async def _failure(*_args: Any, **_kwargs: Any) -> None:
        raise ValueError("Simulated failure")

    return _failure


@pytest.fixture
def async_generation_failure_func() -> Callable[..., Awaitable[None]]:
    """Create an async function that raises GenerationFailedError."""

    async def _gen_failure(*_args: Any, **_kwargs: Any) -> None:
        raise GenerationFailedError("Generation failed")

    return _gen_failure


@pytest.fixture
def async_slow_func() -> Callable[..., Awaitable[str]]:
    """Create an async function that takes time."""

    async def _slow(*_args: Any, **_kwargs: Any) -> str:
        await asyncio.sleep(0.05)
        return "slow_result"

    return _slow


@pytest.fixture
def async_tracking_func() -> tuple[Callable[..., Awaitable[str]], list[float]]:
    """Create an async function that tracks execution times."""
    execution_times: list[float] = []

    async def _tracking(*_args: Any, **_kwargs: Any) -> str:
        import time

        execution_times.append(time.time())
        await asyncio.sleep(0.05)
        return "tracked"

    return _tracking, execution_times


# ---------------------------------------------------------------------------
# TestTaskNodeInit
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestTaskNodeInit:
    """Tests for TaskNode.__init__() method."""

    def test_init_sets_name_func_args_kwargs(
        self, async_success_func: Callable[..., Awaitable[str]]
    ) -> None:
        """Test that name, func, args, and kwargs are correctly stored."""
        node = TaskNode("test_task", async_success_func, "arg1", "arg2", key="value")

        assert node.name == "test_task"
        assert node.func is async_success_func
        assert node.args == ("arg1", "arg2")
        assert node.kwargs == {"key": "value"}

    def test_init_generates_unique_uuid(
        self, async_success_func: Callable[..., Awaitable[str]]
    ) -> None:
        """Test that id is a valid UUID4 string."""
        node = TaskNode("test_task", async_success_func)

        # Validate it's a valid UUID
        parsed_uuid = uuid.UUID(node.id)
        assert str(parsed_uuid) == node.id
        assert parsed_uuid.version == 4

    def test_init_default_attributes(
        self, async_success_func: Callable[..., Awaitable[str]]
    ) -> None:
        """Test default values for tracking attributes."""
        node = TaskNode("test_task", async_success_func)

        assert node.dependencies == set()
        assert node.dependents == set()
        assert node.result is None
        assert node.error is None
        assert node.status == "pending"
        assert node.start_time is None
        assert node.end_time is None

    def test_init_multiple_nodes_have_unique_ids(
        self, async_success_func: Callable[..., Awaitable[str]]
    ) -> None:
        """Test that each TaskNode gets a unique id."""
        nodes = [TaskNode(f"task_{i}", async_success_func) for i in range(5)]
        ids = [node.id for node in nodes]

        assert len(set(ids)) == 5


# ---------------------------------------------------------------------------
# TestTaskNodeExecute
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.asyncio
class TestTaskNodeExecute:
    """Tests for TaskNode.execute() async method."""

    async def test_execute_success_returns_result_and_sets_completed_status(
        self, async_success_func: Callable[..., Awaitable[str]]
    ) -> None:
        """Test successful execution returns result and sets completed status."""
        node = TaskNode("test_task", async_success_func)

        result = await node.execute()

        assert result == "success"
        assert node.result == "success"
        assert node.status == "completed"

    async def test_execute_success_sets_start_and_end_time(
        self, async_success_func: Callable[..., Awaitable[str]]
    ) -> None:
        """Test that start_time and end_time are set on success."""
        node = TaskNode("test_task", async_success_func)

        await node.execute()

        assert node.start_time is not None
        assert node.end_time is not None
        assert node.end_time >= node.start_time

    async def test_execute_failure_raises_and_sets_failed_status(
        self, async_failure_func: Callable[..., Awaitable[None]]
    ) -> None:
        """Test that exception is re-raised and status is set to failed."""
        node = TaskNode("test_task", async_failure_func)

        with pytest.raises(ValueError, match="Simulated failure"):
            await node.execute()

        assert node.status == "failed"

    async def test_execute_failure_stores_error_and_sets_end_time(
        self, async_failure_func: Callable[..., Awaitable[None]]
    ) -> None:
        """Test that error is stored and end_time is set on failure."""
        node = TaskNode("test_task", async_failure_func)

        with pytest.raises(ValueError):
            await node.execute()

        assert node.error is not None
        assert isinstance(node.error, ValueError)
        assert node.end_time is not None

    async def test_execute_passes_args_and_kwargs_to_function(self) -> None:
        """Test that args and kwargs are passed to the function."""
        received_args: list[Any] = []
        received_kwargs: dict[str, Any] = {}

        async def capture_func(*args: Any, **kwargs: Any) -> str:
            received_args.extend(args)
            received_kwargs.update(kwargs)
            return "captured"

        node = TaskNode("test_task", capture_func, "arg1", "arg2", key1="val1", key2="val2")
        await node.execute()

        assert received_args == ["arg1", "arg2"]
        assert received_kwargs == {"key1": "val1", "key2": "val2"}

    @pytest.mark.parametrize(
        "return_value",
        [None, "string", {"key": "value"}, [1, 2, 3], 42],
        ids=["none", "string", "dict", "list", "int"],
    )
    async def test_execute_with_various_return_types(self, return_value: Any) -> None:
        """Test execution with different return types."""

        async def return_func() -> Any:
            return return_value

        node = TaskNode("test_task", return_func)
        result = await node.execute()

        assert result == return_value
        assert node.result == return_value


# ---------------------------------------------------------------------------
# TestTaskGraphInit
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestTaskGraphInit:
    """Tests for TaskGraph.__init__() method."""

    def test_init_sets_context_id_and_empty_collections(self) -> None:
        """Test that context_id is set and collections are empty."""
        graph = TaskGraph(context_id="my-context-456")

        assert graph.context_id == "my-context-456"
        assert graph.tasks == {}
        assert graph.results == {}

    def test_init_creates_asyncio_lock(self) -> None:
        """Test that _lock is an asyncio.Lock instance."""
        graph = TaskGraph(context_id="test")

        assert isinstance(graph._lock, asyncio.Lock)


# ---------------------------------------------------------------------------
# TestTaskGraphAddTask
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestTaskGraphAddTask:
    """Tests for TaskGraph.add_task() method."""

    def test_add_task_creates_task_node(
        self, task_graph: TaskGraph, async_success_func: Callable[..., Awaitable[str]]
    ) -> None:
        """Test that TaskNode is created and added to tasks dict."""
        task_graph.add_task("my_task", async_success_func)

        assert "my_task" in task_graph.tasks
        assert isinstance(task_graph.tasks["my_task"], TaskNode)
        assert task_graph.tasks["my_task"].name == "my_task"

    def test_add_task_with_args_and_kwargs(
        self, task_graph: TaskGraph, async_success_func: Callable[..., Awaitable[str]]
    ) -> None:
        """Test that args and kwargs are passed to TaskNode."""
        task_graph.add_task("my_task", async_success_func, "arg1", key="value")

        node = task_graph.tasks["my_task"]
        assert node.args == ("arg1",)
        assert node.kwargs == {"key": "value"}

    def test_add_task_overwrites_existing_same_name(
        self, task_graph: TaskGraph, async_success_func: Callable[..., Awaitable[str]]
    ) -> None:
        """Test that adding task with same name overwrites existing."""
        task_graph.add_task("my_task", async_success_func, "first")
        first_id = task_graph.tasks["my_task"].id

        task_graph.add_task("my_task", async_success_func, "second")
        second_id = task_graph.tasks["my_task"].id

        assert first_id != second_id
        assert task_graph.tasks["my_task"].args == ("second",)


# ---------------------------------------------------------------------------
# TestTaskGraphAddDependency
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestTaskGraphAddDependency:
    """Tests for TaskGraph.add_dependency() method."""

    def test_add_dependency_updates_both_sets(
        self, task_graph: TaskGraph, async_success_func: Callable[..., Awaitable[str]]
    ) -> None:
        """Test that dependency is added to both task's dependencies and dependent's dependents."""
        task_graph.add_task("task_a", async_success_func)
        task_graph.add_task("task_b", async_success_func)

        task_graph.add_dependency("task_b", "task_a")

        assert "task_a" in task_graph.tasks["task_b"].dependencies
        assert "task_b" in task_graph.tasks["task_a"].dependents

    @pytest.mark.parametrize(
        ("task_name", "dep_name", "expected_error"),
        [
            ("missing_task", "task_a", "Task missing_task does not exist"),
            ("task_a", "missing_dep", "Dependency missing_dep does not exist"),
        ],
        ids=["missing_task", "missing_dependency"],
    )
    def test_add_dependency_nonexistent_raises_valueerror(
        self,
        task_graph: TaskGraph,
        async_success_func: Callable[..., Awaitable[str]],
        task_name: str,
        dep_name: str,
        expected_error: str,
    ) -> None:
        """Test ValueError when task or dependency doesn't exist."""
        task_graph.add_task("task_a", async_success_func)

        with pytest.raises(ValueError, match=expected_error):
            task_graph.add_dependency(task_name, dep_name)

    def test_add_multiple_dependencies_chain(
        self, task_graph: TaskGraph, async_success_func: Callable[..., Awaitable[str]]
    ) -> None:
        """Test A->B->C dependency chain."""
        task_graph.add_task("task_a", async_success_func)
        task_graph.add_task("task_b", async_success_func)
        task_graph.add_task("task_c", async_success_func)

        task_graph.add_dependency("task_b", "task_a")
        task_graph.add_dependency("task_c", "task_b")

        assert task_graph.tasks["task_b"].dependencies == {"task_a"}
        assert task_graph.tasks["task_c"].dependencies == {"task_b"}
        assert task_graph.tasks["task_a"].dependents == {"task_b"}
        assert task_graph.tasks["task_b"].dependents == {"task_c"}


# ---------------------------------------------------------------------------
# TestTaskGraphGetReadyTasks
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestTaskGraphGetReadyTasks:
    """Tests for TaskGraph.get_ready_tasks() method."""

    def test_get_ready_tasks_no_dependencies_all_pending(
        self, task_graph: TaskGraph, async_success_func: Callable[..., Awaitable[str]]
    ) -> None:
        """Test all pending tasks with no dependencies are ready."""
        task_graph.add_task("task_a", async_success_func)
        task_graph.add_task("task_b", async_success_func)
        task_graph.add_task("task_c", async_success_func)

        ready = task_graph.get_ready_tasks()

        assert set(ready) == {"task_a", "task_b", "task_c"}

    def test_get_ready_tasks_with_completed_dependencies(
        self, task_graph: TaskGraph, async_success_func: Callable[..., Awaitable[str]]
    ) -> None:
        """Test tasks are ready when all dependencies completed."""
        task_graph.add_task("task_a", async_success_func)
        task_graph.add_task("task_b", async_success_func)
        task_graph.add_dependency("task_b", "task_a")

        # Initially only task_a is ready
        assert task_graph.get_ready_tasks() == ["task_a"]

        # Mark task_a completed
        task_graph.tasks["task_a"].status = "completed"

        # Now task_b is ready
        assert task_graph.get_ready_tasks() == ["task_b"]

    @pytest.mark.parametrize(
        "status",
        ["running", "completed", "failed"],
        ids=["running", "completed", "failed"],
    )
    def test_get_ready_tasks_excludes_non_pending(
        self,
        task_graph: TaskGraph,
        async_success_func: Callable[..., Awaitable[str]],
        status: str,
    ) -> None:
        """Test that non-pending tasks are excluded from ready list."""
        task_graph.add_task("task_a", async_success_func)
        task_graph.tasks["task_a"].status = status

        ready = task_graph.get_ready_tasks()

        assert "task_a" not in ready

    def test_get_ready_tasks_partial_dependencies_not_ready(
        self, task_graph: TaskGraph, async_success_func: Callable[..., Awaitable[str]]
    ) -> None:
        """Test task not ready if only some dependencies completed."""
        task_graph.add_task("task_a", async_success_func)
        task_graph.add_task("task_b", async_success_func)
        task_graph.add_task("task_c", async_success_func)
        task_graph.add_dependency("task_c", "task_a")
        task_graph.add_dependency("task_c", "task_b")

        # Only task_a completed
        task_graph.tasks["task_a"].status = "completed"

        ready = task_graph.get_ready_tasks()

        assert "task_c" not in ready
        assert "task_b" in ready

    def test_get_ready_tasks_empty_graph(self, task_graph: TaskGraph) -> None:
        """Test empty graph returns empty list."""
        ready = task_graph.get_ready_tasks()

        assert ready == []


# ---------------------------------------------------------------------------
# TestTaskGraphUpdateTaskStatus
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.asyncio
class TestTaskGraphUpdateTaskStatus:
    """Tests for TaskGraph.update_task_status() method."""

    async def test_update_task_status_completed(
        self, task_graph: TaskGraph, redis_client: FakeRedis
    ) -> None:
        """Test Redis updated with completed status."""
        result = await task_graph.update_task_status(
            redis_client, "my_task", completed=True
        )

        assert result is True
        task_key = f"task:{task_graph.context_id}:my_task"
        status = await cast(Awaitable[bytes | None], redis_client.hget(task_key, "status"))
        assert status == b"completed"

    async def test_update_task_status_with_error(
        self, task_graph: TaskGraph, redis_client: FakeRedis
    ) -> None:
        """Test error message stored in Redis."""
        await task_graph.update_task_status(
            redis_client, "my_task", completed=False, error="Something went wrong"
        )

        task_key = f"task:{task_graph.context_id}:my_task"
        status = await cast(Awaitable[bytes | None], redis_client.hget(task_key, "status"))
        assert status == b"failed"

    async def test_update_task_status_key_format(
        self, task_graph: TaskGraph, redis_client: FakeRedis
    ) -> None:
        """Test Redis key format is task:{context_id}:{task_name}."""
        await task_graph.update_task_status(redis_client, "my_task", completed=True)

        expected_key = f"task:{task_graph.context_id}:my_task"
        exists = await redis_client.exists(expected_key)
        assert exists == 1

    @pytest.mark.parametrize(
        ("completed", "expected_progress"),
        [(True, 100), (False, 0)],
        ids=["completed_100", "not_completed_0"],
    )
    async def test_update_task_status_progress_values(
        self,
        task_graph: TaskGraph,
        redis_client: FakeRedis,
        completed: bool,
        expected_progress: int,
    ) -> None:
        """Test progress is 100 when completed, 0 otherwise."""
        await task_graph.update_task_status(redis_client, "my_task", completed=completed)

        task_key = f"task:{task_graph.context_id}:my_task"
        progress = await cast(Awaitable[bytes | None], redis_client.hget(task_key, "progress"))
        assert progress == str(expected_progress).encode()


# ---------------------------------------------------------------------------
# TestTaskGraphExecute
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.asyncio
class TestTaskGraphExecute:
    """Tests for TaskGraph.execute() async method."""

    async def test_execute_single_task_success(
        self,
        task_graph: TaskGraph,
        redis_client: FakeRedis,
        async_success_func: Callable[..., Awaitable[str]],
    ) -> None:
        """Test execute single task and verify result."""
        task_graph.add_task("task_a", async_success_func)

        results = await task_graph.execute(redis_client)

        assert results == {"task_a": "success"}

    async def test_execute_multiple_independent_tasks(
        self,
        task_graph: TaskGraph,
        redis_client: FakeRedis,
        async_success_func: Callable[..., Awaitable[str]],
    ) -> None:
        """Test execute parallel tasks and verify all results."""
        task_graph.add_task("task_a", async_success_func)
        task_graph.add_task("task_b", async_success_func)
        task_graph.add_task("task_c", async_success_func)

        results = await task_graph.execute(redis_client)

        assert set(results.keys()) == {"task_a", "task_b", "task_c"}
        assert all(v == "success" for v in results.values())

    async def test_execute_sequential_dependencies(
        self, task_graph: TaskGraph, redis_client: FakeRedis
    ) -> None:
        """Test execute A->B->C chain in correct order."""
        execution_order: list[str] = []

        async def track_a() -> str:
            execution_order.append("a")
            return "a_result"

        async def track_b() -> str:
            execution_order.append("b")
            return "b_result"

        async def track_c() -> str:
            execution_order.append("c")
            return "c_result"

        task_graph.add_task("task_a", track_a)
        task_graph.add_task("task_b", track_b)
        task_graph.add_task("task_c", track_c)
        task_graph.add_dependency("task_b", "task_a")
        task_graph.add_dependency("task_c", "task_b")

        await task_graph.execute(redis_client)

        assert execution_order == ["a", "b", "c"]

    async def test_execute_diamond_dependencies(
        self, task_graph: TaskGraph, redis_client: FakeRedis
    ) -> None:
        """Test diamond pattern: A->B,C->D."""
        execution_order: list[str] = []

        async def track(name: str) -> str:
            execution_order.append(name)
            await asyncio.sleep(0.01)
            return f"{name}_result"

        task_graph.add_task("task_a", track, "a")
        task_graph.add_task("task_b", track, "b")
        task_graph.add_task("task_c", track, "c")
        task_graph.add_task("task_d", track, "d")

        task_graph.add_dependency("task_b", "task_a")
        task_graph.add_dependency("task_c", "task_a")
        task_graph.add_dependency("task_d", "task_b")
        task_graph.add_dependency("task_d", "task_c")

        await task_graph.execute(redis_client)

        # A must be first, D must be last
        assert execution_order[0] == "a"
        assert execution_order[-1] == "d"
        # B and C must be between A and D
        assert set(execution_order[1:3]) == {"b", "c"}

    @pytest.mark.parametrize(
        "max_concurrency",
        [1, 3, 10],
        ids=["concurrency_1", "concurrency_3", "concurrency_10"],
    )
    async def test_execute_respects_max_concurrency(
        self,
        task_graph: TaskGraph,
        redis_client: FakeRedis,
        max_concurrency: int,
    ) -> None:
        """Test that max_concurrency limits parallel execution."""
        concurrent_count = 0
        max_concurrent = 0
        lock = asyncio.Lock()

        async def track_concurrent() -> str:
            nonlocal concurrent_count, max_concurrent
            async with lock:
                concurrent_count += 1
                max_concurrent = max(max_concurrent, concurrent_count)
            await asyncio.sleep(0.02)
            async with lock:
                concurrent_count -= 1
            return "done"

        for i in range(5):
            task_graph.add_task(f"task_{i}", track_concurrent)

        await task_graph.execute(redis_client, max_concurrency=max_concurrency)

        assert max_concurrent <= max_concurrency

    async def test_execute_stores_graph_metadata_in_redis(
        self,
        task_graph: TaskGraph,
        redis_client: FakeRedis,
        async_success_func: Callable[..., Awaitable[str]],
    ) -> None:
        """Test task_graph:{context_id} hash created in Redis."""
        task_graph.add_task("task_a", async_success_func)

        await task_graph.execute(redis_client)

        graph_key = f"task_graph:{task_graph.context_id}"
        exists = await redis_client.exists(graph_key)
        assert exists == 1

        status = await cast(Awaitable[bytes | None], redis_client.hget(graph_key, "status"))
        assert status == b"completed"

    async def test_execute_generation_failed_error_propagates(
        self,
        task_graph: TaskGraph,
        redis_client: FakeRedis,
        async_generation_failure_func: Callable[..., Awaitable[None]],
    ) -> None:
        """Test GenerationFailedError is re-raised."""
        task_graph.add_task("task_a", async_generation_failure_func)

        with pytest.raises(GenerationFailedError, match="Generation failed"):
            await task_graph.execute(redis_client)

    async def test_execute_regular_exception_does_not_stop_graph(
        self,
        task_graph: TaskGraph,
        redis_client: FakeRedis,
        async_failure_func: Callable[..., Awaitable[None]],
        async_success_func: Callable[..., Awaitable[str]],
    ) -> None:
        """Test that regular exceptions don't stop entire graph execution."""
        task_graph.add_task("failing_task", async_failure_func)
        task_graph.add_task("success_task", async_success_func)

        results = await task_graph.execute(redis_client)

        # Failing task stores exception, success task completes
        assert isinstance(results["failing_task"], ValueError)
        assert results["success_task"] == "success"

    async def test_execute_circular_dependency_raises_valueerror(
        self, task_graph: TaskGraph, redis_client: FakeRedis
    ) -> None:
        """Test circular dependency detection raises ValueError."""

        async def dummy() -> str:
            return "dummy"

        task_graph.add_task("task_a", dummy)
        task_graph.add_task("task_b", dummy)
        task_graph.add_dependency("task_a", "task_b")
        task_graph.add_dependency("task_b", "task_a")

        with pytest.raises(ValueError, match="Circular dependency"):
            await task_graph.execute(redis_client)

    async def test_execute_returns_results_dict(
        self,
        task_graph: TaskGraph,
        redis_client: FakeRedis,
        async_success_func: Callable[..., Awaitable[str]],
    ) -> None:
        """Test execute returns dict with task names as keys."""
        task_graph.add_task("task_a", async_success_func)
        task_graph.add_task("task_b", async_success_func)

        results = await task_graph.execute(redis_client)

        assert isinstance(results, dict)
        assert "task_a" in results
        assert "task_b" in results

    async def test_execute_empty_graph(
        self, task_graph: TaskGraph, redis_client: FakeRedis
    ) -> None:
        """Test execute empty graph returns empty results."""
        results = await task_graph.execute(redis_client)

        assert results == {}


# ---------------------------------------------------------------------------
# TestTaskGraphExecuteTask
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.asyncio
class TestTaskGraphExecuteTask:
    """Tests for TaskGraph._execute_task() private method."""

    async def test_execute_task_success_stores_result_and_updates_redis(
        self,
        task_graph: TaskGraph,
        redis_client: FakeRedis,
        async_success_func: Callable[..., Awaitable[str]],
    ) -> None:
        """Test result stored in self.results and Redis updated."""
        task_graph.add_task("task_a", async_success_func)
        semaphore = asyncio.Semaphore(5)

        await task_graph._execute_task("task_a", semaphore, redis_client)

        assert task_graph.results["task_a"] == "success"
        task_key = f"task:{task_graph.context_id}:task_a"
        status = await cast(Awaitable[bytes | None], redis_client.hget(task_key, "status"))
        assert status == b"completed"

    async def test_execute_task_failure_stores_exception_and_updates_redis(
        self,
        task_graph: TaskGraph,
        redis_client: FakeRedis,
        async_failure_func: Callable[..., Awaitable[None]],
    ) -> None:
        """Test exception stored in results and Redis updated with failed status."""
        task_graph.add_task("task_a", async_failure_func)
        semaphore = asyncio.Semaphore(5)

        await task_graph._execute_task("task_a", semaphore, redis_client)

        assert isinstance(task_graph.results["task_a"], ValueError)
        task_key = f"task:{task_graph.context_id}:task_a"
        status = await cast(Awaitable[bytes | None], redis_client.hget(task_key, "status"))
        assert status == b"failed"

    async def test_execute_task_generation_failed_error_reraises(
        self,
        task_graph: TaskGraph,
        redis_client: FakeRedis,
        async_generation_failure_func: Callable[..., Awaitable[None]],
    ) -> None:
        """Test GenerationFailedError is re-raised."""
        task_graph.add_task("task_a", async_generation_failure_func)
        semaphore = asyncio.Semaphore(5)

        with pytest.raises(GenerationFailedError, match="Generation failed"):
            await task_graph._execute_task("task_a", semaphore, redis_client)

    async def test_execute_task_regular_exception_does_not_reraise(
        self,
        task_graph: TaskGraph,
        redis_client: FakeRedis,
        async_failure_func: Callable[..., Awaitable[None]],
    ) -> None:
        """Test regular exceptions don't re-raise from _execute_task."""
        task_graph.add_task("task_a", async_failure_func)
        semaphore = asyncio.Semaphore(5)

        # Should not raise - exception is stored but not propagated
        await task_graph._execute_task("task_a", semaphore, redis_client)

        assert isinstance(task_graph.results["task_a"], ValueError)


# ---------------------------------------------------------------------------
# TestTaskGraphGetStatus
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.asyncio
class TestTaskGraphGetStatus:
    """Tests for TaskGraph.get_status() async method."""

    async def test_get_status_returns_context_and_graph_status(
        self,
        task_graph: TaskGraph,
        redis_client: FakeRedis,
        async_success_func: Callable[..., Awaitable[str]],
    ) -> None:
        """Test context_id and status in response."""
        task_graph.add_task("task_a", async_success_func)
        await task_graph.execute(redis_client)

        status = await task_graph.get_status(redis_client)

        assert status["context_id"] == task_graph.context_id
        assert status["status"] == "completed"

    @pytest.mark.parametrize(
        ("completed_count", "total_count", "expected_progress"),
        [(0, 3, 0), (1, 3, 33), (2, 3, 66), (3, 3, 100)],
        ids=["zero", "one_third", "two_thirds", "all"],
    )
    async def test_get_status_calculates_overall_progress(
        self,
        redis_client: FakeRedis,
        completed_count: int,
        total_count: int,
        expected_progress: int,
    ) -> None:
        """Test progress percentage calculation."""
        graph = TaskGraph(context_id="progress-test")

        async def dummy() -> str:
            return "done"

        for i in range(total_count):
            graph.add_task(f"task_{i}", dummy)
            if i < completed_count:
                graph.tasks[f"task_{i}"].status = "completed"

        # Set up Redis with task statuses
        for i in range(total_count):
            task_key = f"task:{graph.context_id}:task_{i}"
            status = "completed" if i < completed_count else "pending"
            await cast(Awaitable[int], redis_client.hset(task_key, "status", status))
            await cast(Awaitable[int], redis_client.hset(task_key, "progress", "100" if status == "completed" else "0"))

        result = await graph.get_status(redis_client)

        assert result["progress"] == expected_progress

    async def test_get_status_identifies_current_running_task(
        self,
        task_graph: TaskGraph,
        redis_client: FakeRedis,
        async_success_func: Callable[..., Awaitable[str]],
    ) -> None:
        """Test current_task field identifies running task."""
        task_graph.add_task("task_a", async_success_func)
        task_graph.add_task("task_b", async_success_func)

        # Set task_a as running in Redis
        task_key_a = f"task:{task_graph.context_id}:task_a"
        await cast(Awaitable[int], redis_client.hset(task_key_a, "status", "running"))
        task_key_b = f"task:{task_graph.context_id}:task_b"
        await cast(Awaitable[int], redis_client.hset(task_key_b, "status", "pending"))

        status = await task_graph.get_status(redis_client)

        assert status["current_task"] == "task_a"

    async def test_get_status_default_task_data_when_not_in_redis(
        self,
        task_graph: TaskGraph,
        redis_client: FakeRedis,
        async_success_func: Callable[..., Awaitable[str]],
    ) -> None:
        """Test fallback to in-memory task status when not in Redis."""
        task_graph.add_task("task_a", async_success_func)
        task_graph.tasks["task_a"].status = "completed"

        # Don't populate Redis - should fall back to in-memory status
        status = await task_graph.get_status(redis_client)

        assert "task_a" in status["tasks"]
        assert status["tasks"]["task_a"]["status"] == "completed"
        assert status["tasks"]["task_a"]["completed"] is True

    async def test_get_status_error_returns_error_response(
        self, task_graph: TaskGraph, redis_client: FakeRedis
    ) -> None:
        """Test error handling returns error status."""
        task_graph.add_task("task_a", lambda: None)
        excepted =  {
            'context_id': 'test-context-123',
            'current_task': '',
            'end_time': None,
            'error': None,
            'progress': 0,
            'start_time': None,
            'status': 'unknown',
            'tasks': {
                'task_a': {
                    'completed': False,
                    'name': 'task_a',
                    'progress': 0,
                    'status': 'pending'
                }
            }
        }

        # Force an error by closing the redis client
        await redis_client.close()

        status = await task_graph.get_status(redis_client)

        assert status == excepted


# ---------------------------------------------------------------------------
# TestTaskGraphEdgeCases
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.asyncio
class TestTaskGraphEdgeCases:
    """Edge cases and boundary conditions."""

    async def test_circular_dependency_two_nodes(
        self, task_graph: TaskGraph, redis_client: FakeRedis
    ) -> None:
        """Test A->B->A circular dependency detection."""

        async def dummy() -> str:
            return "dummy"

        task_graph.add_task("task_a", dummy)
        task_graph.add_task("task_b", dummy)
        task_graph.add_dependency("task_a", "task_b")
        task_graph.add_dependency("task_b", "task_a")

        with pytest.raises(ValueError, match="Circular dependency"):
            await task_graph.execute(redis_client)

    async def test_circular_dependency_three_nodes(
        self, task_graph: TaskGraph, redis_client: FakeRedis
    ) -> None:
        """Test A->B->C->A circular dependency detection."""

        async def dummy() -> str:
            return "dummy"

        task_graph.add_task("task_a", dummy)
        task_graph.add_task("task_b", dummy)
        task_graph.add_task("task_c", dummy)
        task_graph.add_dependency("task_b", "task_a")
        task_graph.add_dependency("task_c", "task_b")
        task_graph.add_dependency("task_a", "task_c")

        with pytest.raises(ValueError, match="Circular dependency"):
            await task_graph.execute(redis_client)

    async def test_task_returning_none(
        self, task_graph: TaskGraph, redis_client: FakeRedis
    ) -> None:
        """Test None result handled correctly."""

        async def return_none() -> None:
            return None

        task_graph.add_task("task_a", return_none)

        results = await task_graph.execute(redis_client)

        assert results["task_a"] is None
        assert task_graph.tasks["task_a"].status == "completed"
