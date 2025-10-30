"""Main application module."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from arq.connections import RedisSettings
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi_limiter import FastAPILimiter
from fastapi_limiter.depends import RateLimiter
from starlette.middleware.sessions import SessionMiddleware

import src.app.events  # noqa: F401 to register SQLAlchemy event listeners
from src.app.api.dependencies import ratelimit_identifier
from src.app.api.v1 import router as api_v1_router
from src.app.api.v1.metrics import PrometheusMiddleware
from src.app.core.admin import setup_admin
from src.app.core.config import settings
from src.app.core.logging import setup_logging


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Lifespan context manager for FastAPI application."""
    # Startup code
    # Import the Redis pool manager
    from src.app.core.redis_pool import get_arq_redis

    # Initialize Redis connection for ARQ
    redis_settings = RedisSettings(
        host=settings.REDIS_QUEUE_HOST,
        port=settings.REDIS_QUEUE_PORT,
        username=settings.REDIS_QUEUE_USERNAME
        if hasattr(settings, "REDIS_QUEUE_USERNAME") and settings.REDIS_QUEUE_USERNAME
        else None,
        password=settings.REDIS_QUEUE_PASSWORD
        if hasattr(settings, "REDIS_QUEUE_PASSWORD") and settings.REDIS_QUEUE_PASSWORD
        else None,
        ssl=settings.REDIS_QUEUE_SSL_ENABLED
        if hasattr(settings, "REDIS_QUEUE_SSL_ENABLED") and settings.REDIS_QUEUE_SSL_ENABLED
        else False,
        database=settings.REDIS_DB,
        max_connections=500,  # Increased max connections to match our connection pool size
        conn_timeout=5,
        conn_retries=10,
        retry_on_timeout=True,
    )

    # Get ARQ Redis client from our pool manager
    app.state.arq_redis = await get_arq_redis(redis_settings)

    # Initialize FastAPI rate limiter with Redis connection
    await FastAPILimiter.init(redis=app.state.arq_redis, identifier=ratelimit_identifier)

    # Other startup code...

    yield  # This is where the application runs

    # Shutdown code
    # Import the Redis pool manager
    from src.app.core.redis_pool import close_redis_connections

    # Close ARQ Redis connection
    if hasattr(app.state, "arq_redis") and app.state.arq_redis is not None:
        await app.state.arq_redis.close()

    # Close all Redis connections in our pool
    await close_redis_connections()

    # Other shutdown code...


# Set up logging
setup_logging()

# Set up Langfuse
from langfuse import Langfuse

langfuse = Langfuse(
    public_key=settings.LANGFUSE_PUBLIC_KEY,
    secret_key=settings.LANGFUSE_SECRET_KEY,
    host=settings.LANGFUSE_HOST,
)

# Create FastAPI instance
app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    version=settings.VERSION,
    description=settings.DESCRIPTION,
    lifespan=lifespan,
    dependencies=[Depends(RateLimiter(times=5000, minutes=1))],
)

# Set up CORS
if settings.BACKEND_CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[str(origin) for origin in settings.BACKEND_CORS_ORIGINS],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# Add Prometheus middleware for metrics collection
app.add_middleware(PrometheusMiddleware)

# Add session middleware for OAuth state management
app.add_middleware(SessionMiddleware, secret_key=settings.SECRET_KEY)

# Set up admin interface
admin = setup_admin(app)


# Health check endpoint
@app.get(f"{settings.API_V1_STR}/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


# Include API router
app.include_router(api_v1_router, prefix=settings.API_V1_STR)
