"""Redis connection pool manager for efficient connection handling."""
import asyncio
from typing import Optional, Dict, Any
from loguru import logger
from redis.asyncio import Redis, ConnectionPool
from arq.connections import RedisSettings, create_pool
from contextlib import asynccontextmanager

# Global connection pool
_pool: Optional[ConnectionPool] = None
_arq_redis: Optional[Redis] = None
_pool_lock = asyncio.Lock()
_connection_semaphore = asyncio.Semaphore(20)  # Limit concurrent connections


async def get_redis_pool(settings: RedisSettings) -> ConnectionPool:
    """
    Get or create a Redis connection pool.
    
    Args:
        settings: Redis connection settings
        
    Returns:
        Redis connection pool
    """
    global _pool
    
    if _pool is None:
        async with _pool_lock:
            if _pool is None:
                logger.info("Creating new Redis connection pool")
                _pool = ConnectionPool(
                    host=settings.host,
                    port=settings.port,
                    db=settings.database,
                    password=settings.password,
                    max_connections=settings.max_connections,
                    timeout=settings.conn_timeout,
                    retry_on_timeout=settings.retry_on_timeout,
                    health_check_interval=30,  # Check connection health every 30 seconds
                    decode_responses=False,  # ARQ needs binary responses
                )
                logger.info(f"Redis connection pool created with max_connections={settings.max_connections}")
    
    return _pool


async def get_redis_client(settings: RedisSettings) -> Redis:
    """
    Get a Redis client from the connection pool.
    
    Args:
        settings: Redis connection settings
        
    Returns:
        Redis client
    """
    pool = await get_redis_pool(settings)
    return Redis(connection_pool=pool)


async def get_arq_redis(settings: RedisSettings) -> Redis:
    """
    Get or create an ARQ Redis client.
    
    Args:
        settings: Redis connection settings
        
    Returns:
        ARQ Redis client
    """
    global _arq_redis
    
    if _arq_redis is None:
        async with _pool_lock:
            if _arq_redis is None:
                logger.info("Creating new ARQ Redis client")
                _arq_redis = await create_pool(settings)
                logger.info("ARQ Redis client created")
    
    return _arq_redis


@asynccontextmanager
async def redis_operation():
    """
    Context manager for Redis operations with connection limiting.
    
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


async def close_redis_connections():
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