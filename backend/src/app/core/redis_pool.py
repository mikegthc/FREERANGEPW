"""Redis connection pool manager for efficient connection handling."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import cast

from arq.connections import ArqRedis, RedisSettings, create_pool
from loguru import logger
from redis.asyncio import ConnectionPool, Redis

from src.app.core.config import settings as app_settings

# Global connection pool
_pool: ConnectionPool | None = None
_arq_redis: ArqRedis | None = None
_pool_lock = asyncio.Lock()
_connection_semaphore = asyncio.Semaphore(20)  # Limit concurrent connections


async def get_redis_pool(settings: RedisSettings) -> ConnectionPool:
    """Get or create a Redis connection pool with error handling.

    Args:
        settings: Redis connection settings

    Returns:
        Redis connection pool
    """
    global _pool

    if _pool is None:
        async with _pool_lock:
            if _pool is None:
                try:
                    logger.info("Creating new Redis connection pool")
                    _pool = ConnectionPool(
                        host=settings.host,
                        port=settings.port,
                        db=settings.database,
                        password=settings.password,
                        max_connections=settings.max_connections,
                        socket_timeout=settings.conn_timeout,
                        retry_on_timeout=settings.retry_on_timeout,
                        health_check_interval=10,  # More frequent health checks
                        decode_responses=False,  # ARQ needs binary responses
                    )

                    # Start health monitoring
                    await monitor_redis_health()

                except Exception as e:
                    logger.error(f"Failed to create Redis connection pool: {str(e)}")
                    # Return a minimal functional pool
                    _pool = ConnectionPool(
                        host=settings.host,
                        port=settings.port,
                        max_connections=10,  # Minimal connections
                        socket_timeout=5,  # Default timeout
                    )
    _pool = cast(ConnectionPool, _pool)

    return _pool


async def get_redis_client(settings: RedisSettings) -> Redis:
    """Get a Redis client from the connection pool.

    Args:
        settings: Redis connection settings

    Returns:
        Redis client
    """
    pool = await get_redis_pool(settings)
    return Redis(connection_pool=pool)


async def get_arq_redis(settings: RedisSettings | None) -> ArqRedis:
    """Get or create an ARQ Redis client.

    Args:
        settings: Redis connection settings

    Returns:
        ARQ Redis client
    """
    global _arq_redis

    if _arq_redis is None:
        async with _pool_lock:
            if _arq_redis is None:
                if settings is None:
                    raise ValueError(
                        "Redis settings must be provided to create ARQ Redis client"
                    )
                logger.info("Creating new ARQ Redis client")
                _arq_redis = await create_pool(settings)
                logger.info("ARQ Redis client created")
    _arq_redis = cast(ArqRedis, _arq_redis)
    return _arq_redis


@asynccontextmanager
async def redis_operation() -> AsyncGenerator[None]:
    """Context manager for Redis operations with connection limiting.

    Usage:
        async with redis_operation():
            # Do Redis operations here
    """
    async with _connection_semaphore:
        try:
            yield
        except Exception as e:
            logger.error(f"Redis operation error: {str(e)}")
            raise


async def monitor_redis_health() -> None:
    """Start Redis health monitoring."""
    asyncio.create_task(_monitor_loop())


async def _monitor_loop() -> None:
    """Continuous monitoring loop for Redis health."""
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

                # Emergency reset if pool is nearly exhausted (increased threshold to 98%)
                if usage_pct > 98:
                    logger.error("Redis connection pool nearly exhausted! Attempting emergency reset")
                    await _reset_pool()

        except Exception as e:
            logger.error(f"Error in Redis health monitoring: {str(e)}")

        # Check every 10 seconds
        await asyncio.sleep(10)


async def _reset_pool() -> None:
    """Reset the Redis connection pool in emergency situations."""
    global _pool, _pool_lock

    async with _pool_lock:
        if _pool:
            try:
                # Create a new pool before disconnecting the old one
                old_pool = _pool
                _pool = ConnectionPool(**old_pool.connection_kwargs)
                logger.info("Created new Redis connection pool")

                # Disconnect the old pool
                await old_pool.disconnect()
                logger.info("Disconnected old Redis connection pool")
            except Exception as e:
                logger.error(f"Failed to reset Redis connection pool: {str(e)}")


async def close_redis_connections() -> None:
    """Close all Redis connections."""
    global _pool, _arq_redis

    if _arq_redis is not None:
        logger.info("Closing ARQ Redis client")
        await _arq_redis.close()
        _arq_redis = None

    if _pool is not None:
        logger.info("Closing Redis connection pool")
        await _pool.disconnect()
        _pool = None


async def get_redis_client_from_config() -> Redis:
    """Get a Redis client using settings from app config.

    This is a convenience wrapper around get_redis_client that uses
    settings from app_settings.

    Returns:
        Redis client
    """
    redis_settings = RedisSettings(
        host=app_settings.REDIS_QUEUE_HOST,
        port=app_settings.REDIS_QUEUE_PORT,
        username=app_settings.REDIS_QUEUE_USERNAME
        if hasattr(app_settings, "REDIS_QUEUE_USERNAME") and app_settings.REDIS_QUEUE_USERNAME
        else None,
        password=app_settings.REDIS_QUEUE_PASSWORD
        if hasattr(app_settings, "REDIS_QUEUE_PASSWORD") and app_settings.REDIS_QUEUE_PASSWORD
        else None,
        ssl=app_settings.REDIS_QUEUE_SSL_ENABLED
        if hasattr(app_settings, "REDIS_QUEUE_SSL_ENABLED") and app_settings.REDIS_QUEUE_SSL_ENABLED
        else False,
        database=app_settings.REDIS_DB,
        max_connections=500,  # Increased from 200 to 500
        conn_timeout=5,  # Same as worker settings
        conn_retries=10,  # Same as worker settings
        retry_on_timeout=True,  # Same as worker settings
    )
    return await get_redis_client(redis_settings)
