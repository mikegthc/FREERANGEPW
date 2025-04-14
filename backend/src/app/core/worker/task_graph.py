from typing import Dict, List, Optional, Any, Set
from datetime import datetime, UTC
import asyncio
import json
from loguru import logger


class TaskNode:
    """Represents a single task with dependencies"""
    
    def __init__(self, name, func, *args, timeout=300, **kwargs):
        self.name = name
        self.func = func
        self.args = args
        self.kwargs = kwargs
        self.timeout = timeout
        self.dependencies = set()  # Tasks this task depends on
        self.dependents = set()    # Tasks that depend on this task
    
    def add_dependency(self, task):
        """Add a dependency - this task depends on the given task"""
        self.dependencies.add(task)
        task.dependents.add(self)
    
    def remove_dependency(self, task):
        """Remove a dependency"""
        if task in self.dependencies:
            self.dependencies.remove(task)
            task.dependents.remove(self)
    
    async def execute(self, redis, dependency_results=None):
        """Execute this task"""
        logger.info(f"Executing task {self.name}")
        
        start_time = datetime.now(UTC)
        
        # Include dependency results in kwargs if needed
        kwargs = {**self.kwargs}
        if dependency_results:
            kwargs["dependency_results"] = dependency_results
        
        # Execute the task function
        result = await self.func(redis, *self.args, **kwargs)
        
        end_time = datetime.now(UTC)
        duration = (end_time - start_time).total_seconds()
        
        logger.info(f"Task {self.name} completed in {duration:.2f}s")
        
        return result


class TaskGraph:
    """Represents a directed acyclic graph of tasks with dependencies"""
    
    def __init__(self, brief_id):
        self.brief_id = brief_id
        self.tasks = {}  # task_name -> TaskNode
    
    def add_task(self, name, func, *args, **kwargs):
        """Add a task to the graph"""
        if name not in self.tasks:
            self.tasks[name] = TaskNode(name, func, *args, **kwargs)
        return self.tasks[name]
    
    def add_dependency(self, task_name, depends_on_name):
        """Add a dependency between tasks"""
        if task_name not in self.tasks or depends_on_name not in self.tasks:
            raise ValueError(f"Tasks {task_name} or {depends_on_name} not found")
        
        # Add task1 as a dependency of task2
        self.tasks[task_name].add_dependency(self.tasks[depends_on_name])
        
        # Check for cycles
        if self._has_cycle():
            # Remove the dependency we just added
            self.tasks[task_name].remove_dependency(self.tasks[depends_on_name])
            raise ValueError(f"Adding dependency from {task_name} to {depends_on_name} would create a cycle")
    
    def _has_cycle(self):
        """Check if the task graph has cycles using DFS"""
        visited = {name: False for name in self.tasks}
        rec_stack = {name: False for name in self.tasks}
        
        def _dfs_cycle(node_name):
            visited[node_name] = True
            rec_stack[node_name] = True
            
            for dep in self.tasks[node_name].dependencies:
                if not visited[dep.name]:
                    if _dfs_cycle(dep.name):
                        return True
                elif rec_stack[dep.name]:
                    return True
            
            rec_stack[node_name] = False
            return False
        
        for name in self.tasks:
            if not visited[name]:
                if _dfs_cycle(name):
                    return True
        
        return False
    
    async def execute(self, redis):
        """Execute the task graph in topological order"""
        # Find tasks with no dependencies (roots)
        roots = [task for task in self.tasks.values() if not task.dependencies]
        
        if not roots:
            raise ValueError("No root tasks found. Graph might have cycles.")
        
        # Execute roots first, then their dependents
        results = {}
        pending = asyncio.Queue()
        
        # Add roots to pending queue
        for root in roots:
            await pending.put(root)
        
        while not pending.empty():
            task = await pending.get()
            
            # Check if all dependencies are complete
            deps_complete = all(dep.name in results for dep in task.dependencies)
            if not deps_complete:
                # Put back in queue and try later
                await pending.put(task)
                continue
            
            # All dependencies complete, execute this task
            try:
                # Execute with timeout to prevent hanging
                task_result = await asyncio.wait_for(
                    task.execute(redis, {dep.name: results[dep.name] for dep in task.dependencies}),
                    timeout=task.timeout
                )
                results[task.name] = task_result
                
                # Enqueue dependent tasks
                for dependent in task.dependents:
                    await pending.put(dependent)
            
            except asyncio.TimeoutError:
                logger.error(f"Task {task.name} timed out after {task.timeout}s")
                results[task.name] = {"error": f"Task timed out after {task.timeout}s"}
            
            except Exception as e:
                logger.error(f"Task {task.name} failed: {str(e)}")
                results[task.name] = {"error": str(e)}
        
        return results 