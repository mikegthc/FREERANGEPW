"""
Database optimization utilities for the AI Marketing Suite.

This module provides utilities for optimizing database operations, including:
- Optimized transaction patterns
- Batch operations
- Retry logic
- Distributed locking
- Task graph for dependency management
"""

import asyncio
import time
import uuid
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import TracebackType
from typing import Any, Optional, cast

from loguru import logger
from redis.asyncio import Redis
from sqlalchemy import Table, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.database import async_session
from src.app.core.worker.db import get_db_session


@asynccontextmanager
async def optimized_transaction_pattern() -> AsyncGenerator[AsyncSession, None]:
    """
    Context manager for an optimized transaction pattern.

    This pattern is useful for long-running operations where you want to:
    1. Query data and release locks early
    2. Process data without holding locks
    3. Open a new transaction only when ready to write

    Usage:
        async with optimized_transaction_pattern() as session:
            # Step 1: Query data with a short transaction
            async with session.begin():
                data = await session.get(Model, id)
                # Commit happens here, releasing locks

            # Step 2: Process data (without holding locks)
            result = process_data(data)

            # Step 3: Update database with a new transaction
            async with session.begin():
                data = await session.get(Model, id)  # Refresh to get latest state
                data.status = "processed"
                data.result = result
    """
    session = async_session()
    try:
        yield session
    except Exception as e:
        # Check if this is a Retry exception from ARQ - more robust detection
        if (
            hasattr(e, "defer")
            or (hasattr(e, "__class__") and e.__class__.__name__ == "Retry")
            or "Retry" in str(type(e))
        ):
            # Just log as warning (not error) and re-raise Retry exceptions
            defer_value = getattr(e, "defer", "unknown")
            logger.warning(
                f"Retry exception in optimized transaction with defer={defer_value}. Allowing ARQ to handle retry."
            )
            raise
        else:
            # Regular exceptions get logged
            logger.error(f"Error in optimized transaction: {str(e)}")
            raise
    finally:
        await session.close()


class DatabaseLock:
    """
    Distributed lock using the database.

    This class provides a way to acquire a lock on a resource using the database.
    It uses PostgreSQL advisory locks to ensure that only one process can access
    the resource at a time.

    Example:
    ```python
    async with DatabaseLock("brief_processing", brief_id) as acquired:
        if acquired:
            # Process the brief
            pass
        else:
            # Lock not acquired, handle accordingly
            pass
    ```
    """

    _locks: dict[str, asyncio.Lock] = {}
    _lock_creation_lock = asyncio.Lock()

    def __init__(self, lock_name: str, resource_id: Optional[str] = None):
        """
        Initialize a new DatabaseLock.

        Args:
            lock_name: Name of the lock
            resource_id: Optional resource ID to make the lock specific to a resource
        """
        self.lock_name = lock_name
        self.resource_id = resource_id
        self.full_lock_name = f"{lock_name}:{resource_id}" if resource_id else lock_name
        self._acquired = False

    async def __aenter__(self) -> bool:
        """
        Acquire the lock.

        Returns:
            bool: True if the lock was acquired, False otherwise
        """
        # Get or create the in-process lock
        async with DatabaseLock._lock_creation_lock:
            if self.full_lock_name not in DatabaseLock._locks:
                DatabaseLock._locks[self.full_lock_name] = asyncio.Lock()

        # Acquire the in-process lock
        in_process_lock = DatabaseLock._locks[self.full_lock_name]
        await in_process_lock.acquire()

        try:
            # Try to acquire the database lock
            async with get_db_session() as session:
                async with session.begin():
                    # Use advisory locks in PostgreSQL
                    result = await session.execute(
                        text("SELECT pg_try_advisory_xact_lock(hashtext(:lock_name))"),
                        {"lock_name": self.full_lock_name},
                    )
                    self._acquired = result.scalar_one()
                    return self._acquired
        except Exception:
            # If anything goes wrong, release the in-process lock
            in_process_lock.release()
            raise

    async def __aexit__(
        self, exc_type: Optional[type[BaseException]], exc_val: Optional[BaseException], exc_tb: Optional[TracebackType]
    ) -> None:
        """Release the lock."""
        # The database lock is automatically released when the transaction ends
        # We just need to release the in-process lock
        in_process_lock = DatabaseLock._locks[self.full_lock_name]
        in_process_lock.release()


class TaskNode:
    """
    Represents a task node in the dependency graph.

    A task node represents a single task in the graph. It has a name, a function
    to execute, and dependencies on other tasks.
    """

    def __init__(self, name: str, func: Callable, *args: Any, **kwargs: Any):
        """
        Initialize a new TaskNode.

        Args:
            name: Name of the task
            func: Function to execute
            *args: Arguments to pass to the function
            **kwargs: Keyword arguments to pass to the function
        """
        self.id = str(uuid.uuid4())
        self.name = name
        self.func = func
        self.args = args
        self.kwargs = kwargs
        self.dependencies: set[str] = set()
        self.dependents: set[str] = set()
        self.result: Any = None
        self.error: Optional[Exception] = None
        self.status = "pending"  # pending, running, completed, failed
        self.start_time: Optional[float] = None
        self.end_time: Optional[float] = None

    async def execute(self) -> Any:
        """
        Execute the task function.

        Returns:
            Any: Result of the function
        """
        self.status = "running"
        self.start_time = time.time()

        try:
            self.result = await self.func(*self.args, **self.kwargs)
            self.status = "completed"
            return self.result
        except Exception as e:
            self.error = e
            self.status = "failed"
            raise
        finally:
            self.end_time = time.time()


class TaskGraph:
    """
    Manages a graph of tasks with dependencies.

    The TaskGraph class is used to define and execute tasks with dependencies.
    It ensures that tasks are executed in the correct order, with dependencies
    being executed before the tasks that depend on them.

    Example:
    ```python
    # Create a task graph
    graph = TaskGraph("brief_123")

    # Add tasks
    graph.add_task("serp_search", fetch_serp_results, brief_id, "example keyword")
    graph.add_task("competitor_analysis", analyze_competitors, brief_id, serp_results)
    graph.add_task("keyword_extraction", extract_keywords, brief_id, content)
    graph.add_task("content_analysis", analyze_content, brief_id, content, keywords)
    graph.add_task("final_report", generate_brief_report, brief_id, competitor_results, content_results)

    # Add dependencies
    graph.add_dependency("competitor_analysis", "serp_search")
    graph.add_dependency("content_analysis", "keyword_extraction")
    graph.add_dependency("final_report", "competitor_analysis")
    graph.add_dependency("final_report", "content_analysis")

    # Execute the graph
    results = await graph.execute(redis)
    ```
    """

    def __init__(self, context_id: str):
        """
        Initialize a new TaskGraph.

        Args:
            context_id: ID of the context (e.g., brief_id)
        """
        self.context_id = context_id
        self.tasks: dict[str, TaskNode] = {}
        self.results: dict[str, Any] = {}
        self._lock = asyncio.Lock()

    def add_task(self, name: str, func: Callable, *args: Any, **kwargs: Any) -> None:
        """
        Add a task to the graph.

        Args:
            name: Name of the task
            func: Function to execute
            *args: Arguments to pass to the function
            **kwargs: Keyword arguments to pass to the function
        """
        self.tasks[name] = TaskNode(name, func, *args, **kwargs)

    def add_dependency(self, task_name: str, dependency_name: str) -> None:
        """
        Add a dependency between tasks.

        Args:
            task_name: Name of the task that depends on another task
            dependency_name: Name of the task that is a dependency
        """
        if task_name not in self.tasks:
            raise ValueError(f"Task {task_name} does not exist")
        if dependency_name not in self.tasks:
            raise ValueError(f"Dependency {dependency_name} does not exist")

        self.tasks[task_name].dependencies.add(dependency_name)
        self.tasks[dependency_name].dependents.add(task_name)

    def get_ready_tasks(self) -> list[str]:
        """
        Get a list of tasks that are ready to execute.

        A task is ready to execute if it is in the pending state and all of its
        dependencies have been completed.

        Returns:
            list[str]: Names of tasks that are ready to execute
        """
        ready_tasks = []

        for name, task in self.tasks.items():
            if task.status != "pending":
                continue

            dependencies_met = True
            for dep_name in task.dependencies:
                dep_task = self.tasks[dep_name]
                if dep_task.status != "completed":
                    dependencies_met = False
                    break

            if dependencies_met:
                ready_tasks.append(name)

        return ready_tasks

    async def execute(self, redis: Redis, max_concurrency: int = 5) -> dict[str, Any]:
        """
        Execute all tasks in the graph in dependency order.

        Args:
            redis: Redis client
            max_concurrency: Maximum number of tasks to execute concurrently

        Returns:
            dict[str, Any]: Results for each task
        """
        semaphore = asyncio.Semaphore(max_concurrency)
        pending_tasks = set(self.tasks.keys())
        running_tasks: dict[str, asyncio.Task] = {}

        # Store graph metadata in Redis
        graph_key = f"task_graph:{self.context_id}"
        await cast(
            Awaitable[int],
            redis.hset(
                graph_key,
                mapping={
                    "context_id": self.context_id,
                    "status": "running",
                    "start_time": str(time.time()),
                    "task_count": str(len(self.tasks)),
                },
            ),
        )
        await redis.expire(graph_key, 86400)  # 24 hours TTL

        # Create a set to track ready tasks
        ready_tasks_key = f"{graph_key}:ready_tasks"

        try:
            while pending_tasks or running_tasks:
                # Start ready tasks
                ready_tasks = self.get_ready_tasks()

                # Update ready tasks in Redis
                if ready_tasks:
                    await redis.delete(ready_tasks_key)
                    if ready_tasks:
                        await cast(Awaitable[int], redis.sadd(ready_tasks_key, *ready_tasks))

                for task_name in ready_tasks:
                    if task_name in pending_tasks:
                        pending_tasks.remove(task_name)

                        # Update task status in Redis
                        task_key = f"task:{self.context_id}:{task_name}"
                        await cast(
                            Awaitable[int],
                            redis.hset(
                                task_key,
                                mapping={
                                    "name": task_name,
                                    "status": "running",
                                    "start_time": str(time.time()),
                                },
                            ),
                        )
                        await redis.expire(task_key, 86400)  # 24 hours TTL

                        # Start task execution
                        running_tasks[task_name] = asyncio.create_task(self._execute_task(task_name, semaphore, redis))

                if not running_tasks:
                    if pending_tasks:
                        # We have pending tasks but none are ready - circular dependency
                        raise ValueError(f"Circular dependency detected in task graph. Pending tasks: {pending_tasks}")
                    break

                # Wait for any task to complete
                done, _ = await asyncio.wait(running_tasks.values(), return_when=asyncio.FIRST_COMPLETED)

                # Process completed tasks
                for task in done:
                    for task_name, running_task in running_tasks.items():
                        if running_task == task:
                            del running_tasks[task_name]
                            break

            # All tasks completed successfully
            await cast(
                Awaitable[int],
                redis.hset(
                    graph_key,
                    mapping={
                        "status": "completed",
                        "end_time": str(time.time()),
                    },
                ),
            )

            return self.results

        except Exception as e:
            # Update graph status in Redis
            await cast(
                Awaitable[int],
                redis.hset(
                    graph_key,
                    mapping={
                        "status": "failed",
                        "error": str(e),
                        "end_time": str(time.time()),
                    },
                ),
            )

            logger.error(f"Task graph execution failed: {str(e)}")
            raise

    async def _execute_task(self, task_name: str, semaphore: asyncio.Semaphore, redis: Redis) -> None:
        """
        Execute a task with a semaphore to limit concurrency.

        Args:
            task_name: Name of the task to execute
            semaphore: Semaphore to limit concurrency
            redis: Redis client
        """
        task = self.tasks[task_name]
        task_key = f"task:{self.context_id}:{task_name}"

        async with semaphore:
            try:
                # Execute the task
                result = await task.execute()
                self.results[task_name] = result

                task_duration = 0.0
                if task.start_time and task.end_time:
                    task_duration = task.end_time - task.start_time

                # Update task status in Redis
                await cast(
                    Awaitable[int],
                    redis.hset(
                        task_key,
                        mapping={
                            "status": "completed",
                            "end_time": str(time.time()),
                            "duration": str(task_duration),
                        },
                    ),
                )

                logger.info(f"Task {task_name} completed successfully")
            except Exception as e:
                self.results[task_name] = e

                task_duration = 0.0
                if task.start_time and task.end_time:
                    task_duration = task.end_time - task.start_time

                # Update task status in Redis
                await cast(
                    Awaitable[int],
                    redis.hset(
                        task_key,
                        mapping={
                            "status": "failed",
                            "error": str(e),
                            "end_time": str(time.time()),
                            "duration": str(task_duration),
                        },
                    ),
                )

                logger.error(f"Task {task_name} failed: {str(e)}")


async def bulk_insert_with_conflict_handling(
    session: AsyncSession,
    table: Table,
    values: list[dict[str, Any]],
    unique_constraint: str,
    update_fields: Optional[list[str]] = None,
    return_ids: bool = False,
) -> list[int]:
    """
    Inserts multiple rows into a table with proper handling for unique constraint violations.

    Args:
        session: SQLAlchemy async session
        table: SQLAlchemy Table object
        values: List of dictionaries with column values
        unique_constraint: Name of the unique constraint to handle
        update_fields: List of field names to update on conflict (if None, do nothing)
        return_ids: Whether to return the IDs of inserted/updated rows

    Returns:
        list of IDs if return_ids is True, otherwise empty list
    """
    if not values:
        return []

    try:
        # Create the insert statement
        stmt = pg_insert(table).values(values)

        # Handle conflicts
        if update_fields:
            # Update specified fields on conflict
            set_dict = {key: getattr(stmt.excluded, key) for key in update_fields}
            # Always update updated_at if it exists
            if hasattr(table.c, "updated_at"):
                set_dict["updated_at"] = datetime.now(UTC)

            stmt = stmt.on_conflict_do_update(constraint=unique_constraint, set_=set_dict)
        else:
            # Do nothing on conflict
            stmt = stmt.on_conflict_do_nothing(constraint=unique_constraint)

        # Return IDs if requested
        if return_ids and hasattr(table.c, "id"):
            stmt_r = stmt.returning(table.c.id)
            result = await session.execute(stmt_r)
            return [row[0] for row in result]
        else:
            await session.execute(stmt)
            return []

    except Exception as e:
        error_type = type(e).__name__
        logger.error(f"Error in bulk insert: {error_type}: {str(e)}")

        # If it's a database error, log more details
        if hasattr(e, "__cause__") and e.__cause__:
            logger.error(f"Caused by: {str(e.__cause__)}")

        # Try to extract constraint violation details
        if "UniqueViolation" in error_type or "unique constraint" in str(e).lower():
            import re

            match = re.search(r"Key \((.*?)\)=\((.*?)\)", str(e))
            if match:
                conflict_cols, conflict_vals = match.groups()
                logger.error(f"Unique constraint violation for {conflict_cols}={conflict_vals}")

        # Re-raise the exception
        raise
