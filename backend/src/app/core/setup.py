import logging
from collections.abc import AsyncGenerator, Callable
from contextlib import _AsyncGeneratorContextManager, asynccontextmanager
from typing import Any, AsyncGenerator, Callable
from typing import TypeVar, _SpecialGenericAlias

import anyio
import fastapi
import redis.asyncio as redis
from arq import create_pool
from arq.connections import RedisSettings
from fastapi import APIRouter, Depends, FastAPI
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.openapi.utils import get_openapi
from fastapi.middleware.cors import CORSMiddleware

from ..api.dependencies import get_current_superuser
from ..middleware.client_cache_middleware import ClientCacheMiddleware
from ..models import *
from .config import (
    AppSettings,
    ClientSideCacheSettings,
    DatabaseSettings,
    EnvironmentOption,
    EnvironmentSettings,
    RedisCacheSettings,
    RedisQueueSettings,
    RedisRateLimiterSettings,
    settings,
)
from .db.database import Base
from .db.database import async_engine as engine
from .utils import cache, queue

logger = logging.getLogger(__name__)


# -------------- database --------------
async def create_tables() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


# -------------- cache --------------
async def create_redis_cache_pool() -> None:
    """Create Redis cache pool."""
    await cache.initialize(settings.REDIS_CACHE_URL)


async def close_redis_cache_pool() -> None:
    """Close Redis cache pool."""
    await cache.client.aclose()


# -------------- queue --------------
async def create_redis_queue_pool() -> None:
    """Create Redis queue pool."""
    await queue.initialize(settings.REDIS_QUEUE_HOST, settings.REDIS_QUEUE_PORT)


async def close_redis_queue_pool() -> None:
    """Close Redis queue pool."""
    await queue.pool.aclose()


# -------------- application --------------
async def set_threadpool_tokens(number_of_tokens: int = 100) -> None:
    limiter = anyio.to_thread.current_default_thread_limiter()
    limiter.total_tokens = number_of_tokens


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Handle startup and shutdown events.
    """
    try:
        # Create Redis pools
        await create_redis_cache_pool()
        await create_redis_queue_pool()

        # Set initialization flag
        app.state.initialization_complete = True

        yield

    finally:
        # Close Redis pools
        await close_redis_cache_pool()
        await close_redis_queue_pool()

        # Close SQLAlchemy engine
        await engine.dispose()


def create_app() -> FastAPI:
    """Create FastAPI application."""
    app = FastAPI(
        title=settings.APP_NAME,
        description=settings.APP_DESCRIPTION,
        version=settings.APP_VERSION,
        lifespan=lifespan,
    )

    # Set CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.BACKEND_CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Import and include routers
    from ..api import router
    app.include_router(router, prefix="/api")

    return app
