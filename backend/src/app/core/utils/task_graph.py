"""
Task Graph implementation for managing complex task dependencies.

This module provides a TaskGraph class that can be used to define and execute
tasks with dependencies, ensuring that tasks are executed in the correct order
and only when their dependencies have completed successfully.

Usage:
    graph = TaskGraph(brief_id)
    graph.add_task("serp_search", run_serp_search, brief_id)
    graph.add_task("competitor_analysis", analyze_competitors, brief_id)
    graph.add_dependency("competitor_analysis", "serp_search")
    await graph.execute(redis)
"""

import asyncio
import time
import uuid
from typing import Any, Callable, Dict, List, Optional, Set, Tuple, Union
from loguru import logger
from redis.asyncio import Redis

from src.app.core.redis_pool import redis_operation


class TaskNode:
    """
    Represents a task node in the dependency graph.
    
    Attributes:
        id: Unique identifier for the task
        name: Human-readable name for the task
        func: The async function to execute
        args: Positional arguments for the function
        kwargs: Keyword arguments for the function
        dependencies: Set of task names this task depends on
        dependents: Set of task names that depend on this task
        result: Result of the task execution
        error: Error that occurred during task execution
        status: Current status of the task
    """
    
    def __init__(
        self,
        name: str,
        func: Callable,
        *args: Any,
        **kwargs: Any
    ):
        """
        Initialize a new TaskNode.
        
        Args:
            name: Human-readable name for the task
            func: The async function to execute
            *args: Positional arguments for the function
            **kwargs: Keyword arguments for the function
        """
        self.id = str(uuid.uuid4())
        self.name = name
        self.func = func
        self.args = args
        self.kwargs = kwargs
        self.dependencies: Set[str] = set()
        self.dependents: Set[str] = set()
        self.result: Any = None
        self.error: Optional[Exception] = None
        self.status = "pending"  # pending, running, completed, failed
        self.start_time: Optional[float] = None
        self.end_time: Optional[float] = None
    
    async def execute(self) -> Any:
        """
        Execute the task function.
        
        Returns:
            The result of the function call
            
        Raises:
            Exception: If the function call fails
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
    
    Attributes:
        context_id: Identifier for the context (e.g., brief_id)
        tasks: Dictionary of task nodes by name
        results: Dictionary of task results by name
    """
    
    def __init__(self, context_id: str):
        """
        Initialize a new TaskGraph.
        
        Args:
            context_id: Identifier for the context (e.g., brief_id)
        """
        self.context_id = context_id
        self.tasks: Dict[str, TaskNode] = {}
        self.results: Dict[str, Any] = {}
        self._lock = asyncio.Lock()
    
    def add_task(
        self,
        name: str,
        func: Callable,
        *args: Any,
        **kwargs: Any
    ) -> None:
        """
        Add a task to the graph.
        
        Args:
            name: Human-readable name for the task
            func: The async function to execute
            *args: Positional arguments for the function
            **kwargs: Keyword arguments for the function
        """
        self.tasks[name] = TaskNode(name, func, *args, **kwargs)
    
    def add_dependency(self, task_name: str, dependency_name: str) -> None:
        """
        Add a dependency between tasks.
        
        Args:
            task_name: Name of the dependent task
            dependency_name: Name of the task that must complete first
            
        Raises:
            ValueError: If either task does not exist
        """
        if task_name not in self.tasks:
            raise ValueError(f"Task {task_name} does not exist")
        if dependency_name not in self.tasks:
            raise ValueError(f"Dependency {dependency_name} does not exist")
        
        self.tasks[task_name].dependencies.add(dependency_name)
        self.tasks[dependency_name].dependents.add(task_name)
    
    def get_ready_tasks(self) -> List[str]:
        """
        Get a list of tasks that are ready to execute.
        
        A task is ready if it is pending and all its dependencies have completed.
        
        Returns:
            List of task names that are ready to execute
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
    
    async def execute(self, redis: Redis, max_concurrency: int = 5) -> Dict[str, Any]:
        """
        Execute all tasks in the graph in dependency order.
        
        Args:
            redis: Redis client for storing results
            max_concurrency: Maximum number of tasks to execute concurrently
            
        Returns:
            Dictionary of task results by name
        """
        semaphore = asyncio.Semaphore(max_concurrency)
        pending_tasks = set(self.tasks.keys())
        running_tasks: Dict[str, asyncio.Task] = {}
        
        # Store graph metadata in Redis
        graph_key = f"task_graph:{self.context_id}"
        async with redis_operation():
            await redis.hset(
                graph_key,
                mapping={
                    "context_id": self.context_id,
                    "status": "running",
                    "start_time": str(time.time()),
                    "task_count": str(len(self.tasks)),
                }
            )
            await redis.expire(graph_key, 86400)  # 24 hours TTL
        
        try:
            while pending_tasks or running_tasks:
                # Start ready tasks
                ready_tasks = self.get_ready_tasks()
                for task_name in ready_tasks:
                    if task_name in pending_tasks:
                        pending_tasks.remove(task_name)
                        task = self.tasks[task_name]
                        
                        # Update task status in Redis
                        task_key = f"task:{self.context_id}:{task_name}"
                        async with redis_operation():
                            await redis.hset(
                                task_key,
                                mapping={
                                    "name": task_name,
                                    "status": "running",
                                    "start_time": str(time.time()),
                                }
                            )
                            await redis.expire(task_key, 86400)  # 24 hours TTL
                        
                        # Start task execution
                        running_tasks[task_name] = asyncio.create_task(
                            self._execute_task(task_name, semaphore, redis)
                        )
                
                if not running_tasks:
                    if pending_tasks:
                        # We have pending tasks but none are ready - circular dependency
                        raise ValueError(
                            f"Circular dependency detected in task graph. "
                            f"Pending tasks: {pending_tasks}"
                        )
                    break
                
                # Wait for any task to complete
                done, _ = await asyncio.wait(
                    running_tasks.values(),
                    return_when=asyncio.FIRST_COMPLETED
                )
                
                # Process completed tasks
                for task in done:
                    for task_name, running_task in running_tasks.items():
                        if running_task == task:
                            del running_tasks[task_name]
                            break
            
            # All tasks completed successfully
            async with redis_operation():
                await redis.hset(
                    graph_key,
                    mapping={
                        "status": "completed",
                        "end_time": str(time.time()),
                    }
                )
            
            return self.results
            
        except Exception as e:
            # Update graph status in Redis
            async with redis_operation():
                await redis.hset(
                    graph_key,
                    mapping={
                        "status": "failed",
                        "error": str(e),
                        "end_time": str(time.time()),
                    }
                )
            
            logger.error(f"Task graph execution failed: {str(e)}")
            raise
    
    async def _execute_task(
        self,
        task_name: str,
        semaphore: asyncio.Semaphore,
        redis: Redis
    ) -> Any:
        """
        Execute a single task with the semaphore.
        
        Args:
            task_name: Name of the task to execute
            semaphore: Semaphore for limiting concurrency
            redis: Redis client for storing results
            
        Returns:
            The result of the task
        """
        task = self.tasks[task_name]
        task_key = f"task:{self.context_id}:{task_name}"
        
        async with semaphore:
            try:
                result = await task.execute()
                self.results[task_name] = result
                
                # Update task status in Redis
                async with redis_operation():
                    await redis.hset(
                        task_key,
                        mapping={
                            "status": "completed",
                            "end_time": str(time.time()),
                        }
                    )
                    
                    # Store result if it's serializable
                    try:
                        if isinstance(result, (str, int, float, bool)):
                            await redis.hset(task_key, "result", str(result))
                    except Exception:
                        pass  # Ignore serialization errors
                
                return result
                
            except Exception as e:
                # Update task status in Redis
                async with redis_operation():
                    await redis.hset(
                        task_key,
                        mapping={
                            "status": "failed",
                            "error": str(e),
                            "end_time": str(time.time()),
                        }
                    )
                
                logger.error(f"Task {task_name} failed: {str(e)}")
                raise
    
    async def get_status(self, redis: Redis) -> Dict[str, Any]:
        """
        Get the current status of the task graph.
        
        Args:
            redis: Redis client for retrieving status
            
        Returns:
            Dictionary with graph status information
        """
        graph_key = f"task_graph:{self.context_id}"
        task_keys = [f"task:{self.context_id}:{name}" for name in self.tasks.keys()]
        
        async with redis_operation():
            # Get graph metadata
            graph_data = await redis.hgetall(graph_key)
            
            # Get task statuses
            task_statuses = {}
            for task_name in self.tasks.keys():
                task_key = f"task:{self.context_id}:{task_name}"
                task_data = await redis.hgetall(task_key)
                if task_data:
                    task_statuses[task_name] = task_data
        
        return {
            "graph": graph_data,
            "tasks": task_statuses,
        }