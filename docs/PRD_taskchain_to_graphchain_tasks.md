# Technical PRD: Progress Tracking and Task Graph Migration

## Overview

This document outlines the technical requirements and implementation plan for migrating our task tracking system from the legacy TaskChain approach to the new Graph-based orchestration model. We've encountered several issues related to Redis key type conflicts and inconsistent parameter naming in our asynchronous task execution pipeline. This PRD addresses these challenges and provides a structured approach for the migration.

## Problem Statement

1. **Redis Type Conflicts**: We're experiencing `WRONGTYPE Operation against a key holding the wrong kind of value` errors when updating task status.
2. **Inconsistent Parameter Naming**: Calls to `update_task_status` use inconsistent parameter names (`progress_value` vs `progress`, `additional_data` vs `metadata`).
3. **Mixed Approaches**: Some modules use the new Graph-based orchestration while others use the legacy TaskChain approach.
4. **Code Duplication**: Error handling and Redis operations are duplicated across task files.

## Solution Requirements

1. Standardize on the new Graph-based orchestration model
2. Implement robust Redis key type checking and error recovery
3. Centralize common Redis operations in helper functions
4. Provide backward compatibility during migration
5. Document clear migration path for remaining task files

## Implementation Details

### 1. Redis Helper Functions

We've implemented centralized helper functions in `redis_helpers.py` for robust Redis operations:

```python
# Key functions:
async def safe_hmset(redis, key, mapping, expire_seconds=3600)
async def safe_hgetall(redis, key, default={})
async def ensure_hash_key(redis, key, expire_seconds=3600)
async def update_task_status(
    redis, task_key, status, progress=None, task_name=None, 
    error=None, result=None, metadata=None
)

# New type checking utilities:
async def check_key_type(
    redis, key, expected_type, delete_if_wrong_type=False,
    return_default_if_wrong_type=True, default_value=None
)
async def is_valid_key_type(redis, key, expected_type)
```

The new type checking utilities provide robust handling for Redis key type conflicts:

* `check_key_type` - Comprehensive utility that:
  * Checks if a key exists and is of the expected type
  * Optionally deletes keys of the wrong type
  * Returns the appropriate value based on the key type
  * Handles byte to string conversion automatically

* `is_valid_key_type` - Simplified version for quick type validation:
  * Returns a boolean indicating if the key is the correct type
  * Doesn't modify the key or return its value
  * Useful for defensive checking before operations

These functions handle common Redis issues like byte string conversion, non-existent keys, and wrong type errors, providing a consistent approach across the codebase.

### 2. Task Execution Pattern

We've implemented standardized task execution patterns in `task_helpers.py`:

```python
async def execute_task_with_progress(
    redis, brief_id, task_name, task_func, task_args=None, 
    timeout=WAIT_TIMEOUT, progress_update_interval=5
)

async def execute_arq_job_with_progress(
    redis, brief_id, task_name, job_func_name, job_args=None, 
    timeout=WAIT_TIMEOUT, progress_update_interval=5
)

async def update_brief_metadata(brief_id, metadata)
```

### 3. TaskGraph Enhancements

We've enhanced `TaskGraph` class to use our new Redis helpers:

```python
async def update_task_status(
    self, redis, task_name, completed=True, error=None, 
    result=None, progress=None
)

async def get_status(self, redis)
```

### 4. Backward Compatibility

We've provided a temporary backward-compatibility function in `keyword_tasks.py`:

```python
async def update_progress(
    redis, task_key, progress_value, task_name="task", 
    additional_data=None
)
```

## Migration Guide

### Phase 1: Update Existing Tasks

For each task module (`competitor_tasks.py`, `insights_tasks.py`, etc.):

1. Import the new Redis helpers:
   ```python
   from src.app.core.utils.redis_helpers import update_task_status, safe_hmset, safe_hgetall, check_key_type
   ```

2. Replace all `update_progress` calls with `update_task_status`:
   ```python
   # OLD:
   await update_progress(
       redis=redis,
       task_key=task_key,
       progress_value=progress,
       task_name="task_name",
       additional_data={"status": "running"}
   )
   
   # NEW:
   await update_task_status(
       redis=redis,
       task_key=task_key,
       status="running",
       progress=progress,
       task_name="task_name"
   )
   ```

3. Replace direct Redis operations with safe helpers:
   ```python
   # OLD:
   await redis.hmset(task_key, {"status": "completed", "progress": "100"})
   
   # NEW:
   await safe_hmset(redis, task_key, {"status": "completed", "progress": "100"})
   ```

4. Add type checking before critical Redis operations:
   ```python
   # Defensive check before operation
   if await is_valid_key_type(redis, task_key, "hash"):
       # Proceed with operation
       await redis.hset(task_key, "field", "value")
   else:
       # Handle wrong type
       logger.warning(f"Key {task_key} is not a hash, recreating")
       await redis.delete(task_key)
       await redis.hset(task_key, "field", "value")
   ```

### Phase 2: Implement New Task Pattern

For each task function:

1. Refactor to use the standardized execution pattern:
   ```python
   async def process_something_for_graph(redis, brief_id):
       return await execute_task_with_progress(
           redis=redis,
           brief_id=brief_id,
           task_name="something",
           task_func=actual_task_implementation
       )

   async def actual_task_implementation(brief_id):
       # Business logic here
       return "Task completed"
   ```

2. Update task signature to match the new pattern:
   ```python
   # OLD:
   async def process_task(ctx: Worker, brief_id: int)
   
   # NEW:
   async def process_task_for_graph(redis: Redis, brief_id: int)
   ```

### Phase 3: Update Orchestrator Integration

1. Ensure all tasks are properly added to the TaskGraph:
   ```python
   # In graph_orchestrator.py:
   task_graph.add_task("task_name", process_task_for_graph, redis, brief_id)
   ```

2. Define proper dependencies between tasks:
   ```python
   task_graph.add_dependency("dependent_task", "dependency_task")
   ```

## Implementation Checklist

| Task File | Status | Notes |
|-----------|--------|-------|
| keyword_tasks.py | ✅ Updated | Added backward compatibility |
| competitor_tasks.py | ✅ Updated | All calls use new pattern |
| graph_orchestrator.py | ✅ Updated | All calls use new pattern |
| insights_tasks.py | ❌ Pending | Needs update |
| serp_tasks.py | ❌ Pending | Needs update |
| tracked_page_tasks.py | ❌ Pending | Needs update |
| page_analysis_tasks.py | ❌ Pending | Needs update |

## Testing Strategy

1. **Unit Tests**: Add unit tests for Redis helpers to verify robust error handling
2. **Integration Tests**: Test each refactored task with real Redis instance
3. **Stress Tests**: Run multiple tasks concurrently to verify no Redis conflicts
4. **Backward Compatibility**: Ensure the backward compatibility wrapper functions correctly

## Migration Timeline

1. **Phase 1**: Update existing task files to use new Redis helpers
2. **Phase 2**: Implement standardized task execution pattern in each module
3. **Phase 3**: Update orchestrator integration
4. **Phase 4**: Testing and validation
5. **Phase 5**: Remove backward compatibility wrappers

## Expected Outcomes

1. Elimination of Redis WRONGTYPE errors
2. Consistent and reliable task status tracking
3. Reduced code duplication and improved error handling
4. Simplified task implementation with standardized patterns
5. Improved modularity and maintainability

## Monitoring and Rollback

1. **Monitoring**: Add detailed logging of Redis operations and exception handling
2. **Circuit Breakers**: Implement circuit breakers for Redis operations
3. **Graceful Degradation**: Ensure system continues to function even if Redis tracking fails
4. **Rollback Plan**: Maintain compatibility with both approaches during migration

## References

1. TaskGraph implementation: `src/app/core/utils/task_graph.py`
2. Redis Helpers: `src/app/core/utils/redis_helpers.py`
3. Task Helpers: `src/app/core/worker/tasks/task_helpers.py`
4. Graph Orchestrator: `src/app/core/worker/tasks/graph_orchestrator.py`

## Future Improvements

1. Add metrics collection for task execution time and error rates
2. Implement distributed tracing across task execution chain
3. Add more sophisticated progress calculation based on task complexity
4. Provide a web-based dashboard for monitoring task execution