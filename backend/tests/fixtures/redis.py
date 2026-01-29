"""Redis and ARQ worker fixtures for testing.

This module provides fixtures for fake Redis connections and ARQ worker context, enabling testing of background tasks
without real Redis.
"""

from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import Any

import pytest
import pytest_asyncio
from arq import ArqRedis
from fakeredis import FakeServer
from fakeredis.aioredis import FakeRedis


@pytest_asyncio.fixture
async def fake_redis_server() -> AsyncGenerator[FakeServer]:
    """Create fake Redis server for testing.

    Provides an in-memory Redis server that can be shared across fixtures.
    """
    server = FakeServer()
    yield server


@pytest_asyncio.fixture
async def arq_redis(fake_redis_server: FakeServer) -> AsyncGenerator[ArqRedis]:
    """Create ARQ Redis connection using fakeredis for testing.

    This provides a Redis connection that background tasks can use for job enqueueing and result retrieval.
    """
    import fakeredis.aioredis

    # Create fakeredis connection
    redis = fakeredis.aioredis.FakeRedis(server=fake_redis_server)

    # Wrap it as ArqRedis for compatibility
    arq_redis = ArqRedis(pool_or_conn=redis.connection_pool)

    yield arq_redis

    # Cleanup
    await arq_redis.aclose()


@pytest_asyncio.fixture
async def redis_client(fake_redis_server: FakeServer) -> AsyncGenerator[FakeRedis]:
    """Create a simple fakeredis client for testing.

    Useful when you need direct Redis access without ARQ wrapper.
    """
    import fakeredis.aioredis

    redis = fakeredis.aioredis.FakeRedis(server=fake_redis_server)
    yield redis
    await redis.close()


@pytest_asyncio.fixture
async def worker_ctx() -> AsyncGenerator[dict[str, Any]]:
    """Create ARQ worker context with initialized services for testing.

    This fixture mimics the startup() function from run_graph_worker.py,
    initializing all services that background tasks depend on with mock=True.

    The context includes:
    - Circuit breakers for each external API
    - Mocked service instances (AIService, SerpService, etc.)
    """
    from src.app.core.utils.circuit_breaker import CircuitBreaker
    from src.app.core.worker.constants import HTTP_TIMEOUT
    from src.app.services.ai_service import AIService
    from src.app.services.firecrawl import FirecrawlService
    from src.app.services.google_ads_service import GoogleAdsService
    from src.app.services.semrush_service import SemrushService
    from src.app.services.serp_service import SerpService

    ctx: dict[str, Any] = {}

    # Initialize circuit breakers
    ctx["openai_circuit"] = CircuitBreaker(
        name="openai-api-test", failure_threshold=5, recovery_timeout=30, timeout=HTTP_TIMEOUT
    )
    ctx["serp_circuit"] = CircuitBreaker(
        name="serp-api-test", failure_threshold=5, recovery_timeout=30, timeout=HTTP_TIMEOUT
    )
    ctx["semrush_circuit"] = CircuitBreaker(
        name="semrush-api-test", failure_threshold=5, recovery_timeout=30, timeout=HTTP_TIMEOUT
    )

    # Initialize services with mock=True for testing
    ctx["ai_service"] = AIService(mock=True, worker_ctx=ctx)
    ctx["serp_service"] = SerpService(mock=True, worker_ctx=ctx)
    ctx["semrush_service"] = SemrushService(mock=True, worker_ctx=ctx)
    ctx["firecrawl_service"] = FirecrawlService(mock=True)
    ctx["google_ads_service"] = GoogleAdsService(worker_ctx=ctx)

    yield ctx

    # Cleanup
    if "serp_service" in ctx:
        await ctx["serp_service"].close()


@pytest.fixture
def run_arq_task(worker_ctx: dict[str, Any]) -> Callable[..., Awaitable[Any]]:
    """Helper fixture to run ARQ tasks synchronously in tests.

    This allows tests to execute task functions directly with the worker context,
    without needing to enqueue jobs and wait for a worker to process them.

    Usage:
        async def test_my_task(run_arq_task):
            result = await run_arq_task(my_task_function, arg1, arg2, kwarg1=value1)
    """

    async def _run_task(task_func: Callable[..., Awaitable[Any]], *args: Any, **kwargs: Any) -> Any:
        """Execute an ARQ task function directly with worker context.

        Args:
            task_func: The task function to execute
            *args: Positional arguments for the task
            **kwargs: Keyword arguments for the task

        Returns:
            The task result
        """
        # ARQ tasks receive ctx as first argument
        return await task_func(worker_ctx, *args, **kwargs)

    return _run_task


@pytest_asyncio.fixture
async def worker_ctx_with_redis(worker_ctx: dict[str, Any], fake_redis_server: FakeServer) -> AsyncGenerator[dict[str, Any]]:
    """Create ARQ worker context with Redis connection for testing.

    Extends worker_ctx with a fake Redis connection for tasks that need it.
    """
    import fakeredis.aioredis

    redis = fakeredis.aioredis.FakeRedis(server=fake_redis_server)
    worker_ctx["redis"] = redis

    yield worker_ctx

    await redis.close()
