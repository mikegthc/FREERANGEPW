# Testing with ARQ Background Tasks

This guide explains how to test code that depends on ARQ background tasks and worker infrastructure.

## Available Fixtures

### 1. `worker_ctx` - Worker Context

Provides a fully initialized worker context with all services, mimicking the production worker environment.

**What it includes:**

- Circuit breakers for external APIs (OpenAI, SERP, Semrush)
- Initialized services (AIService, SerpService, SemrushService, FirecrawlService, GoogleAdsService)
- All services configured with `mock=True` for testing

**Usage:**

```python
@pytest.mark.asyncio
async def test_my_task(worker_ctx):
    from src.app.core.worker.tasks.keyword_extraction_tasks import KeywordAIService

    # Initialize service with worker context
    service = KeywordAIService(worker_ctx=worker_ctx)

    # Service now has access to all initialized dependencies
    result = await service.some_method()
```

### 2. `arq_redis` - ARQ Redis Connection

Provides a fake Redis connection using `fakeredis` for testing job enqueueing and result retrieval.

**Usage:**

```python
@pytest.mark.asyncio
async def test_job_enqueueing(arq_redis):
    # Enqueue a job
    job = await arq_redis.enqueue_job("my_task_function", arg1, arg2, _queue_name="my_queue")

    # Check job was enqueued
    assert job is not None

    # Get job result (if task was executed)
    result = await job.result(timeout=5)
```

### 3. `run_arq_task` - Synchronous Task Executor

Helper fixture to run ARQ tasks synchronously without enqueueing, useful for testing task logic directly.

**Usage:**

```python
@pytest.mark.asyncio
async def test_task_logic(run_arq_task):
    from src.app.core.worker.tasks import my_task_function

    # Execute task directly with worker context
    result = await run_arq_task(my_task_function, arg1, arg2, kwarg1=value1)

    # Assert on result
    assert result["status"] == "success"
```

## Common Testing Patterns

### Testing Task Logic

For testing the core logic of a task function:

```python
@pytest.mark.asyncio
async def test_keyword_extraction(run_arq_task, db_session):
    from src.app.core.worker.tasks import extract_keywords

    # Prepare test data
    brief_id = 123

    # Run task synchronously
    result = await run_arq_task(extract_keywords, brief_id)

    # Verify results
    assert result is not None
    assert "keywords" in result
```

### Testing Services that Depend on Worker Context

For testing services that need the worker context:

```python
@pytest.mark.asyncio
async def test_ai_service(worker_ctx):
    from src.app.core.worker.tasks.keyword_extraction_tasks import KeywordAIService
    from src.app.services.ai_service import KeywordExtractionRequest

    # Initialize with worker context
    service = KeywordAIService(worker_ctx=worker_ctx)

    # Test service methods
    request = KeywordExtractionRequest(content="test content", language="en")
    result = await service.extract_keywords(request)

    assert result.keywords is not None
```

### Testing API Endpoints that Trigger Background Tasks

For integration tests that involve API calls triggering background tasks:

```python
@pytest.mark.asyncio
async def test_process_brief_endpoint(authenticated_client, arq_redis):
    # Make API call that triggers background task
    response = authenticated_client.post(f"/api/v1/seo/briefs/{brief_id}/process")

    assert response.status_code == 200

    # Verify job was enqueued
    # Note: With fakeredis, jobs won't be executed unless you manually process them
```

## Important Notes

### Mock Services

All services in `worker_ctx` are initialized with `mock=True`, meaning:

- AIService won't make real OpenAI API calls
- SerpService won't make real SERP API calls
- SemrushService won't make real Semrush API calls

This ensures tests run quickly and don't depend on external services.

### FakeRedis Limitations

The `arq_redis` fixture uses `fakeredis`, which means:

- Jobs are enqueued but not automatically executed
- No background worker is running
- Use `run_arq_task` if you need to test task execution

### Real Worker Testing

If you need to test with a real ARQ worker (integration tests):

1. Start a test Redis instance
1. Start the ARQ worker with test configuration
1. Enqueue jobs and wait for results

This is more complex and should be reserved for full integration tests.

## Examples from Codebase

### Example 1: Testing KeywordAIService

```python
# tests/core/worker/tasks/test_keyword_extraction_tasks.py


@pytest.fixture
def keyword_ai_service(worker_ctx):
    """Create KeywordAIService with proper dependencies."""
    from src.app.services.ai_service import AIService

    # Ensure AIService is in worker context
    if "ai_service" not in worker_ctx:
        worker_ctx["ai_service"] = AIService(mock=True, worker_ctx=worker_ctx)

    return KeywordAIService(worker_ctx=worker_ctx)


@pytest.mark.asyncio
async def test_get_keyword_intents(keyword_ai_service):
    request = KeywordIntentRequest(keywords=["test keyword"], language="en")
    response = await keyword_ai_service.get_keyword_intents(request)
    assert response.intents is not None
```

### Example 2: Testing Task Function

```python
@pytest.mark.asyncio
async def test_extract_keywords_task(run_arq_task, db_session):
    from src.app.core.worker.tasks import extract_keywords

    # Setup test data in database
    brief = await create_test_brief(db_session)

    # Run task
    result = await run_arq_task(extract_keywords, brief.id)

    # Verify task completed
    assert result["status"] == "completed"

    # Verify side effects in database
    await db_session.refresh(brief)
    assert brief.keywords_count > 0
```

## Troubleshooting

### "AI service failed to initialize"

**Cause:** Service is being created without worker context.

**Solution:** Use the `worker_ctx` fixture:

```python
async def test_my_code(worker_ctx):
    service = MyService(worker_ctx=worker_ctx)
```

### "Task attached to a different loop"

**Cause:** Mixing async fixtures with different event loop scopes.

**Solution:** Ensure all async fixtures use compatible scopes (session or function).

### "Redis connection refused"

**Cause:** Test is trying to connect to real Redis instead of fakeredis.

**Solution:** Use the `arq_redis` fixture instead of creating connections manually.

## Best Practices

1. **Use `worker_ctx` for service tests** - Always pass worker_ctx when initializing services that depend on it.

1. **Use `run_arq_task` for task logic tests** - Test task functions directly without the overhead of enqueueing.

1. **Use `arq_redis` for integration tests** - When testing the full flow including job enqueueing.

1. **Keep tests fast** - Mock external APIs and use fakeredis to avoid network calls.

1. **Test task logic separately** - Unit test the task function logic independently from the ARQ infrastructure.

1. **Mark slow tests** - Use `@pytest.mark.slow` for tests that need real workers or external services.
