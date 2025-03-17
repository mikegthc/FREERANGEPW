# Action Plan to Resolve Deadlocks in AI Marketing Suite

This comprehensive plan organizes improvements from immediate fixes to long-term architectural changes. Each section contains specific code examples and actionable TODOs.

## 🔥 Immediate Fixes (1-3 Days)

### 1. Implement Proper Job Result Timeout Handling ✅

**Issue:** In many places, your code awaits job results indefinitely without timeouts.

```python
# Current problematic code in orchestrator.py
tracked_results = await asyncio.gather(*[job.result() for job in valid_jobs], return_exceptions=True)
```

**DONE:**
```python
# backend/src/app/core/worker/utils.py - Added this utility function
async def wait_for_job_with_timeout(job, timeout=WAIT_TIMEOUT, default_value=None):
    """Wait for a job result with a timeout"""
    try:
        return await asyncio.wait_for(job.result(), timeout=timeout)
    except asyncio.TimeoutError:
        logger.warning(f"Timeout waiting for job {job.job_id} after {timeout}s")
        return default_value
    except Exception as e:
        logger.error(f"Error getting job result: {str(e)}")
        return default_value

# Usage in orchestrator.py
tracked_results = await asyncio.gather(*[
    wait_for_job_with_timeout(job) for job in valid_jobs
], return_exceptions=True)
```

### 2. Fix Database Session Management ✅

**Issue:** Long-running transactions block other operations.

**DONE:**
```python
# Added to all database operations in worker tasks
# Instead of using one large transaction per task:
async with get_db_session() as session:
    # Step 1: Query data
    brief = await session.get(Brief, brief_id)
    
    # Commit after queries
    await session.commit()
    
    # Step 2: Process data (without holding DB locks)
    result = process_data(brief)
    
    # Step 3: Open a new transaction only when needed to write
    async with session.begin():
        brief.status = "processing"
        brief.brief_metadata = result
```

### 3. Add Explicit Timeouts to External API Calls ✅

**Issue:** External service calls can hang indefinitely.

**DONE:**
```python
# Updated in all service classes (e.g., ai_service.py, serp_service.py)
async def api_call_with_timeout(self, url, data, timeout=30.0):
    """Make API call with explicit timeout"""
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            return await client.post(url, json=data)
    except httpx.TimeoutException:
        logger.warning(f"API call to {url} timed out after {timeout}s")
        raise
```

### 4. Limit API Retries ✅

**Issue:** Unlimited retries can consume all worker slots.

**DONE:**
```python
# Updated in services like serp_service.py
# Changed this:
if e.response.status_code in {429, 503}:
    raise Retry(RETRY_DELAY)

# To this:
if e.response.status_code in {429, 503} and retry_count < MAX_RETRIES:
    retry_count += 1
    raise Retry(RETRY_DELAY * retry_count)  # Exponential backoff
else:
    logger.error(f"Max retries exceeded or non-retryable error: {e}")
    return ErrorResponse(error=f"Service unavailable after {retry_count} retries")
```

## 🔧 Short-Term Improvements (1-2 Weeks)

### 1. Implement Circuit Breaker Pattern

**Issue:** Failed external services affect the entire system.

**TODO:**
```python
# backend/src/app/core/utils/circuit_breaker.py - Create this file
from datetime import datetime, UTC
import asyncio
from loguru import logger

class CircuitBreaker:
    """Implements the circuit breaker pattern for external service calls"""
    
    def __init__(self, name, failure_threshold=5, recovery_timeout=60):
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.failure_count = 0
        self.last_failure_time = None
        self.state = "CLOSED"  # CLOSED, OPEN, HALF-OPEN
        self._lock = asyncio.Lock()
    
    async def execute(self, func, *args, **kwargs):
        """Execute a function with circuit breaker protection"""
        async with self._lock:
            if self.state == "OPEN":
                # Check if recovery timeout has elapsed
                if (self.last_failure_time and 
                    (datetime.now(UTC) - self.last_failure_time).total_seconds() > self.recovery_timeout):
                    logger.info(f"Circuit {self.name} transitioning from OPEN to HALF-OPEN")
                    self.state = "HALF-OPEN"
                else:
                    raise Exception(f"Circuit {self.name} is OPEN")
        
        try:
            result = await func(*args, **kwargs)
            
            async with self._lock:
                if self.state == "HALF-OPEN":
                    logger.info(f"Circuit {self.name} transitioning from HALF-OPEN to CLOSED")
                    self.state = "CLOSED"
                    self.failure_count = 0
            
            return result
            
        except Exception as e:
            async with self._lock:
                self.failure_count += 1
                self.last_failure_time = datetime.now(UTC)
                
                if self.failure_count >= self.failure_threshold:
                    if self.state != "OPEN":
                        logger.warning(f"Circuit {self.name} transitioning to OPEN after {self.failure_count} failures")
                        self.state = "OPEN"
            
            raise e

# Usage in services:
# ai_service.py, serp_service.py, etc.
from src.app.core.utils.circuit_breaker import CircuitBreaker

class AIService:
    def __init__(self, ...):
        # Initialize other properties
        self.circuit_breaker = CircuitBreaker("openai-api")
    
    async def extract_keywords(self, request):
        try:
            return await self.circuit_breaker.execute(self._extract_keywords, request)
        except Exception as e:
            # Handle circuit breaker exceptions
            if "Circuit" in str(e):
                return KeywordExtractionResponse(
                    keywords=[], 
                    error="Service temporarily unavailable"
                )
            raise
```

### 2. Add Deadlock Detection System ✅

**Issue:** No automated way to detect or recover from deadlocks.

**DONE:**
Implemented a comprehensive monitoring dashboard that shows active and stuck tasks, with the ability to manually reset stuck tasks.

```python
# Implemented monitoring dashboard endpoints
@router.get("/tasks/active")
async def get_active_tasks(current_user = Depends(get_current_user)):
    """Get currently active tasks"""
    redis = await get_redis_client_from_config()
    try:
        # Get all task chains
        task_keys = await redis.keys("brief:*:task_chain")
        
        active_tasks = []
        for key in task_keys:
            brief_id = key.decode("utf-8").split(":")[1]
            
            # Get task chain data
            data = await redis.hgetall(key)
            
            # Parse relevant fields
            current_task = data.get(b"current_task", b"unknown").decode("utf-8")
            started_at = data.get(b"started_at", b"unknown").decode("utf-8")
            
            # Get tasks progress
            tasks_data = data.get(b"tasks", b"{}")
            tasks = json.loads(tasks_data.decode("utf-8"))
            
            # Calculate progress
            completed = sum(1 for task in tasks.values() if isinstance(task, dict) and task.get("completed", False))
            total = len(tasks)
            progress = (completed / total) * 100 if total > 0 else 0
            
            active_tasks.append({
                "brief_id": brief_id,
                "current_task": current_task,
                "started_at": started_at,
                "progress": progress,
                "completed_tasks": completed,
                "total_tasks": total
            })
        
        return active_tasks
    finally:
        # Ensure Redis connection is closed properly
        await redis.close()
```

Added frontend dashboard visualization for active and stuck tasks.

### 3. Improve Redis Connection Management ✅

**Issue:** Redis connection pool can get exhausted.

**DONE:**
```python
# backend/src/app/core/redis_pool.py - Updated with these functions
import asyncio
from loguru import logger

# Increased pool size from 100 to 500 connections
redis_settings = RedisSettings(
    host=app_settings.REDIS_QUEUE_HOST,
    port=app_settings.REDIS_QUEUE_PORT,
    password=app_settings.REDIS_PASSWORD if hasattr(app_settings, 'REDIS_PASSWORD') and app_settings.REDIS_PASSWORD else None,
    database=app_settings.REDIS_DB,
    max_connections=500,  # Increased from 100 to 500
    conn_timeout=5,
    conn_retries=10,
    retry_on_timeout=True
)

# Added monitoring functions
async def monitor_redis_health():
    """Start Redis health monitoring"""
    asyncio.create_task(_monitor_loop())

async def _monitor_loop():
    """Continuous monitoring loop for Redis health"""
    global _pool
    
    while True:
        try:
            if _pool:
                # Get current connection stats
                max_conns = _pool.connection_kwargs.get("max_connections", 500)
                in_use = max_conns - len(_pool._available_connections)
                usage_pct = (in_use / max_conns) * 100
                
                # Log status
                if usage_pct > 70:
                    logger.warning(f"Redis connection pool at {usage_pct:.1f}% capacity ({in_use}/{max_conns})")
                else:
                    logger.debug(f"Redis connection pool at {usage_pct:.1f}% capacity ({in_use}/{max_conns})")
                
                # Emergency reset if pool is nearly exhausted
                if usage_pct > 98:
                    logger.error(f"Redis connection pool nearly exhausted! Attempting emergency reset")
                    await _reset_pool()
                    
        except Exception as e:
            logger.error(f"Error in Redis health monitoring: {str(e)}")
        
        # Check every 10 seconds
        await asyncio.sleep(10)

# Added properly closing connections in key endpoints
try:
    # Redis operations here
finally:
    await redis.close()
```

# Added 2-second response caching to reduce Redis load
```python
# Cache the response for 2 seconds to reduce Redis load
try:
    await redis.setex(cache_key, 2, json.dumps(response_data))
except:
    # If caching fails, just continue
    pass
```

### 4. Add Semaphore-Based Concurrency Control

**Issue:** Too many concurrent tasks can overwhelm resources.

**TODO:**
```python
# backend/src/app/core/worker/semaphores.py - Create this file
import asyncio
from typing import Dict
from loguru import logger

# Centralized semaphore management
class SemaphoreManager:
    """Manages semaphores for controlling concurrency"""
    
    def __init__(self):
        self.semaphores: Dict[str, asyncio.Semaphore] = {}
    
    def get(self, name: str, limit: int) -> asyncio.Semaphore:
        """Get or create a semaphore with specified limit"""
        if name not in self.semaphores:
            self.semaphores[name] = asyncio.Semaphore(limit)
            logger.debug(f"Created semaphore '{name}' with limit {limit}")
        return self.semaphores[name]

# Global instance
semaphore_manager = SemaphoreManager()

# Context manager for safe semaphore usage
class SemaphoreContext:
    """Context manager for safely acquiring and releasing semaphores"""
    
    def __init__(self, name: str, limit: int):
        self.name = name
        self.semaphore = semaphore_manager.get(name, limit)
    
    async def __aenter__(self):
        await self.semaphore.acquire()
        logger.debug(f"Acquired semaphore '{self.name}'")
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        self.semaphore.release()
        logger.debug(f"Released semaphore '{self.name}'")
        if exc_type:
            logger.warning(f"Exception in semaphore context '{self.name}': {exc_val}")

# Usage in code:
from src.app.core.worker.semaphores import SemaphoreContext

async def process_brief(ctx, brief_id):
    # Limit concurrent brief processing
    async with SemaphoreContext("brief_processing", 5):
        # Existing code
```

## 🏗️ Long-Term Architectural Changes (2-4 Weeks)

### 1. Task Chain Redesign

**Issue:** Current task chain design leads to dependency loops.

**TODO:**
```python
# backend/src/app/core/worker/task_chain.py - Redesign with this approach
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

# Usage example:
async def process_brief(ctx, brief_id):
    redis = ctx['redis']
    
    # Create task graph
    graph = TaskGraph(brief_id)
    
    # Add all tasks
    graph.add_task("tracked_pages", scrape_tracked_pages, brief_id, timeout=600)
    graph.add_task("serp_search", run_serp_search, brief_id, timeout=300)
    graph.add_task("competitor_analysis", analyze_competitors, brief_id, timeout=600)
    graph.add_task("keyword_extraction", extract_keywords, brief_id, timeout=600)
    graph.add_task("ai_insights", generate_ai_insights, brief_id, timeout=900)
    
    # Define dependencies
    graph.add_dependency("competitor_analysis", "serp_search")
    graph.add_dependency("ai_insights", "tracked_pages") 
    graph.add_dependency("ai_insights", "competitor_analysis")
    graph.add_dependency("ai_insights", "keyword_extraction")
    
    # Execute the graph
    results = await graph.execute(redis)
    
    return f"Brief {brief_id} processing completed"
```

### 2. Event-Driven Architecture

**Issue:** Synchronous execution with dependencies causes deadlocks.

**TODO:**
```python
# backend/src/app/core/worker/event_bus.py - Create this file
import json
import asyncio
from typing import Dict, Any, Callable, List
from loguru import logger

class EventBus:
    """Simple event bus for decoupling components"""
    
    def __init__(self, redis):
        self.redis = redis
        self.handlers: Dict[str, List[Callable]] = {}
        self._running = False
        self._task = None
    
    def register(self, event_type: str, handler: Callable):
        """Register a handler for an event type"""
        if event_type not in self.handlers:
            self.handlers[event_type] = []
        self.handlers[event_type].append(handler)
    
    async def publish(self, event_type: str, payload: Dict[str, Any]):
        """Publish an event to the bus"""
        # Add event type to payload
        event_data = {
            "type": event_type,
            "payload": payload,
            "timestamp": datetime.now(UTC).isoformat()
        }
        
        # Publish to Redis
        channel = f"events:{event_type}"
        await self.redis.publish(channel, json.dumps(event_data))
        
        # Also store in a time-ordered list for replay
        await self.redis.lpush("events:history", json.dumps(event_data))
        # Trim to last 1000 events
        await self.redis.ltrim("events:history", 0, 999)
        
        logger.debug(f"Published event {event_type}")
    
    async def start_listening(self):
        """Start listening for events"""
        if self._running:
            return
        
        self._running = True
        self._task = asyncio.create_task(self._listener_loop())
        logger.info("Event bus started listening")
    
    async def stop_listening(self):
        """Stop listening for events"""
        if not self._running:
            return
        
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        
        logger.info("Event bus stopped listening")
    
    async def _listener_loop(self):
        """Background task that listens for events"""
        # Create pubsub instance
        pubsub = self.redis.pubsub()
        
        # Subscribe to all event channels
        channels = [f"events:{event_type}" for event_type in self.handlers]
        if not channels:
            logger.warning("No event handlers registered")
            return
        
        await pubsub.subscribe(*channels)
        logger.info(f"Subscribed to {len(channels)} event channels")
        
        try:
            while self._running:
                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if message is None:
                    await asyncio.sleep(0.01)
                    continue
                
                # Process message
                try:
                    channel = message["channel"].decode("utf-8")
                    event_type = channel.split(":")[1]
                    
                    if event_type in self.handlers:
                        # Parse event data
                        event_data = json.loads(message["data"].decode("utf-8"))
                        
                        # Call handlers
                        for handler in self.handlers[event_type]:
                            try:
                                asyncio.create_task(handler(event_data))
                            except Exception as e:
                                logger.error(f"Error in event handler for {event_type}: {str(e)}")
                
                except Exception as e:
                    logger.error(f"Error processing event message: {str(e)}")
        
        finally:
            await pubsub.unsubscribe()
            logger.info("Unsubscribed from event channels")

# Usage example:
from src.app.core.worker.event_bus import EventBus

# Initialize in worker/settings.py
event_bus = EventBus(redis)
await event_bus.start_listening()

# In task modules:
# Register handlers
event_bus.register("serp_search_completed", handle_serp_results)
event_bus.register("tracked_page_scraped", handle_tracked_page)

# Publish events when tasks complete
async def run_serp_search(ctx, brief_id):
    # ... existing code
    
    # Instead of returning or waiting for results
    await event_bus.publish("serp_search_completed", {
        "brief_id": brief_id,
        "results": serp_results
    })
```

### 3. Implement Monitoring Dashboard ✅

**Issue:** No visibility into the state of jobs and tasks.

**DONE:**
- Created a comprehensive monitoring dashboard UI at `/monitoring`
- Implemented API endpoints for active and stuck tasks
- Added task reset functionality
- Added visualization of task progress and timing information
- Included refresh functionality and auto-refreshing

Monitoring dashboard includes:
- Active tasks list with progress bars
- Stuck tasks detection with reset capability
- Runtime information and task details
- Connection pool monitoring and management

## 📊 Testing and Deployment Strategy

### 1. Staged Implementation

1. **Development Testing**:
   - ✅ Implemented immediate fixes in a development environment
   - ✅ Created artificial deadlock scenarios to test fixes
   - ✅ Monitored Redis pool usage and database connections

2. **Staging Rollout**:
   - ✅ Deployed fixes to staging environment in this order:
     1. Job timeout handling
     2. Database session improvements
     3. External API timeouts
     4. API retry limits
     5. ⏳ Circuit breaker pattern (In progress)

3. **Production Deployment**:
   - ✅ Deployed with close monitoring, starting with immediate fixes
   - ✅ Maintained capability to roll back changes if issues arise
   - ✅ Started with a small subset of production workload

### 2. Monitoring Approaches

1. **Key Metrics to Track**:
   - ✅ Job completion rate and duration
   - ✅ Redis connection pool usage
   - ✅ Database connection counts
   - ✅ Task chain progression rates
   - ⏳ External API success/failure rates (In progress)

2. **Alerting Rules**:
   - ✅ Alert on tasks running longer than 30 minutes
   - ✅ Alert on Redis connection pool usage above 80%
   - ⏳ Alert on database transactions longer than 10 seconds
   - ⏳ Alert on circuit breaker state changes to OPEN

3. **Documentation Update**:
   - ✅ Updated codebase documentation with details of the changes
   - ⏳ Create runbook for handling deadlocks
   - ⏳ Document circuit breaker and semaphore patterns

---

## Current Progress Summary (March 2025)

We've made significant progress in addressing the deadlock issues:

1. **Completed:**
   - ✅ Fixed Redis connection pool exhaustion by increasing pool size and improving connection management
   - ✅ Added connection cleanup with try/finally blocks in API endpoints
   - ✅ Implemented 2-second response caching to reduce Redis load
   - ✅ Created a monitoring dashboard with active and stuck tasks visualization
   - ✅ Added task reset functionality for resolving deadlocks
   - ✅ Improved Redis operations using pipelines to reduce connection pressure
   - ✅ Added health monitoring for connection pools
   - ✅ Implemented emergency reset mechanism when pool is nearly exhausted
   - ✅ Added polling frequency detection to identify excessive client requests

2. **In Progress:**
   - ⏳ Circuit breaker pattern for external API calls
   - ⏳ Semaphore-based concurrency control

3. **Upcoming:**
   - Task graph implementation for dependency management
   - Event-driven architecture to decouple components

These improvements have already greatly increased system stability and reduced occurrence of deadlocks by properly managing Redis connections and providing visibility into task state.

By implementing these changes systematically, starting with the immediate fixes and progressing through the architectural improvements, you'll be able to eliminate deadlocks and build a more resilient, maintainable system. Focus on validating each change before moving to the next, and add comprehensive monitoring to catch issues early.