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
from src.app.core.utils.redis_helpers import (
    safe_hset, safe_hmset, safe_hget, safe_hgetall, 
    update_task_status, ensure_hash_key
)


class TaskNode:
    """
    Represents a task node in the dependency graph.
    
    Attributes:
        id: Unique identifier for the task
        name: Name of the task
        func: Function to execute
        args: Arguments to pass to the function
        kwargs: Keyword arguments to pass to the function
        dependencies: Set of task names that this task depends on
        dependents: Set of task names that depend on this task
        result: Result of the task execution
        error: Error if task execution failed
        status: Current status of the task (pending, running, completed, failed)
        start_time: Time when the task started executing
        end_time: Time when the task finished executing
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
    """
    
    def __init__(self, context_id: str):
        """
        Initialize a new TaskGraph.
        
        Args:
            context_id: ID of the context (e.g., brief_id)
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
    
    def get_ready_tasks(self) -> List[str]:
        """
        Get a list of tasks that are ready to execute.
        
        A task is ready to execute if it is in the pending state and all of its
        dependencies have been completed.
        
        Returns:
            List[str]: Names of tasks that are ready to execute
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
    
    async def update_task_status(
        self, 
        redis: Redis, 
        task_name: str, 
        completed: bool = True, 
        error: Optional[str] = None,
        result: Optional[Any] = None,
        progress: Optional[int] = None
    ) -> bool:
        """
        Update the status of a task in Redis.
        
        Args:
            redis: Redis client
            task_name: Name of the task
            completed: Whether the task is completed
            error: Error message if task failed
            result: Result of the task execution
            progress: Progress of the task (0-100)
            
        Returns:
            bool: True if the update was successful, False otherwise
        """
        task_key = f"task:{self.context_id}:{task_name}"
        status = "completed" if completed else "running"
        
        if error:
            status = "failed"
        
        return await update_task_status(
            redis=redis,
            task_key=task_key,
            status=status,
            task_name=task_name,
            progress=100 if completed else (progress or 0),
            error=error,
            result=result,
            metadata={
                "context_id": self.context_id,
                "completed": str(completed).lower()
            }
        )
    
    async def execute(self, redis: Redis, max_concurrency: int = 5) -> Dict[str, Any]:
        """
        Execute all tasks in the graph in dependency order.
        
        Args:
            redis: Redis client
            max_concurrency: Maximum number of tasks to execute concurrently
            
        Returns:
            Dict[str, Any]: Results for each task
        """
        semaphore = asyncio.Semaphore(max_concurrency)
        pending_tasks = set(self.tasks.keys())
        running_tasks: Dict[str, asyncio.Task] = {}
        
        # Store graph metadata in Redis with robust error handling
        graph_key = f"task_graph:{self.context_id}"
        
        # Clear existing key to prevent type conflicts
        try:
            # Check if key exists before deleting
            exists = await redis.exists(graph_key)
            if exists:
                key_type = await redis.type(graph_key)
                key_type_str = key_type.decode('utf-8') if isinstance(key_type, bytes) else str(key_type)
                
                if key_type_str != 'hash':
                    # Delete and recreate if wrong type
                    logger.warning(f"Graph key {graph_key} has wrong type {key_type_str}, recreating")
                    await redis.delete(graph_key)
                    await asyncio.sleep(0.2)  # Small delay to ensure deletion propagates
        except Exception as e:
            logger.error(f"Error checking graph key type: {str(e)}")
        
        # Initialize graph metadata with robust error handling
        await safe_hmset(
            redis=redis,
            key=graph_key,
            mapping={
                "context_id": self.context_id,
                "status": "running",
                "start_time": str(time.time()),
                "task_count": str(len(self.tasks)),
            },
            expire_seconds=86400  # 24 hours TTL
        )
        
        # Create a set to track ready tasks
        ready_tasks_key = f"{graph_key}:ready_tasks"
        
        try:
            while pending_tasks or running_tasks:
                # Start ready tasks
                ready_tasks = self.get_ready_tasks()
                
                # Update ready tasks in Redis with robust error handling
                if ready_tasks:
                    try:
                        await redis.delete(ready_tasks_key)
                        if ready_tasks:
                            await redis.sadd(ready_tasks_key, *ready_tasks)
                            await redis.expire(ready_tasks_key, 86400)  # 24 hours TTL
                    except Exception as e:
                        logger.error(f"Error updating ready tasks in Redis: {str(e)}")
                
                for task_name in ready_tasks:
                    if task_name in pending_tasks:
                        pending_tasks.remove(task_name)
                        task = self.tasks[task_name]
                        
                        # Update task status in Redis with robust error handling
                        task_key = f"task:{self.context_id}:{task_name}"
                        await update_task_status(
                            redis=redis,
                            task_key=task_key,
                            status="running",
                            task_name=task_name,
                            progress=0,
                            metadata={
                                "context_id": self.context_id,
                            }
                        )
                        
                        # Start task execution
                        running_tasks[task_name] = asyncio.create_task(
                            self._execute_task(task_name, semaphore, redis)
                        )
                
                if not running_tasks:
                    if pending_tasks:
                        # We have pending tasks but none are ready - circular dependency
                        error_msg = f"Circular dependency detected in task graph. Pending tasks: {pending_tasks}"
                        logger.error(error_msg)
                        
                        # Update graph status with error
                        await safe_hmset(
                            redis=redis,
                            key=graph_key,
                            mapping={
                                "status": "failed",
                                "error": error_msg,
                                "end_time": str(time.time()),
                            }
                        )
                        
                        raise ValueError(error_msg)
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
            await safe_hmset(
                redis=redis,
                key=graph_key,
                mapping={
                    "status": "completed",
                    "end_time": str(time.time()),
                }
            )
            
            return self.results
            
        except Exception as e:
            # Update graph status in Redis with robust error handling
            await safe_hmset(
                redis=redis,
                key=graph_key,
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
    ) -> None:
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
                
                # Update task status in Redis with robust error handling
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="completed",
                    progress=100,
                    result=result,
                    metadata={
                        "end_time": str(time.time()),
                        "duration": str(task.end_time - task.start_time),
                        "context_id": self.context_id,
                    }
                )
                
                logger.info(f"Task {task_name} completed successfully")
            except Exception as e:
                self.results[task_name] = e
                
                # Update task status in Redis with robust error handling
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="failed",
                    error=str(e),
                    metadata={
                        "end_time": str(time.time()),
                        "duration": str(task.end_time - task.start_time),
                        "context_id": self.context_id,
                    }
                )
                
                logger.error(f"Task {task_name} failed: {str(e)}")
    
    async def get_status(self, redis: Redis) -> Dict[str, Any]:
        """
        Get the status of all tasks in the graph.
        
        Args:
            redis: Redis client
        
        Returns:
            Dict[str, Any]: Status information for all tasks
        """
        graph_key = f"task_graph:{self.context_id}"
        
        try:
            # Get graph metadata with robust error handling
            graph_data = await safe_hgetall(redis, graph_key, {})
            
            # Get task statuses
            tasks_data = {}
            for task_name in self.tasks.keys():
                task_key = f"task:{self.context_id}:{task_name}"
                task_data = await safe_hgetall(redis, task_key, {})
                
                if task_data:
                    # Convert progress to int if present
                    if "progress" in task_data:
                        try:
                            task_data["progress"] = int(task_data["progress"])
                        except (ValueError, TypeError):
                            task_data["progress"] = 0
                    
                    # Add completion status for backward compatibility
                    task_data["completed"] = task_data.get("status") == "completed"
                    
                    # Add to tasks dictionary
                    tasks_data[task_name] = task_data
                else:
                    # Default data if task not found in Redis
                    tasks_data[task_name] = {
                        "name": task_name,
                        "status": self.tasks[task_name].status,
                        "completed": self.tasks[task_name].status == "completed",
                        "progress": 100 if self.tasks[task_name].status == "completed" else 0
                    }
            
            # Calculate overall progress
            completed_tasks = sum(1 for task_data in tasks_data.values() 
                                if task_data.get("status") == "completed")
            total_tasks = len(tasks_data)
            overall_progress = int(completed_tasks / total_tasks * 100) if total_tasks > 0 else 0
            
            # Find current running task
            current_task = ""
            for task_name, task_data in tasks_data.items():
                if task_data.get("status") == "running":
                    current_task = task_name
                    break
            
            # Build response dictionary
            return {
                "context_id": self.context_id,
                "status": graph_data.get("status", "unknown"),
                "progress": overall_progress,
                "current_task": current_task,
                "tasks": tasks_data,
                "start_time": graph_data.get("start_time"),
                "end_time": graph_data.get("end_time"),
                "error": graph_data.get("error")
            }
        except Exception as e:
            logger.error(f"Error getting task graph status: {str(e)}")
            return {
                "context_id": self.context_id,
                "status": "error",
                "error": str(e),
                "tasks": {}
            }