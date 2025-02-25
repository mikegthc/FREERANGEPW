"""Main application module."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from arq import create_pool
from arq.connections import RedisSettings
import os

from src.app.core.config import settings
from src.app.api.v1 import router as api_v1_router
from src.app.core.admin import setup_admin

# Create FastAPI instance
app = FastAPI(
    title=settings.APP_NAME,
    description=settings.APP_DESCRIPTION,
    version=settings.APP_VERSION,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    trailing_slash=True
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

# Set up admin interface
admin = setup_admin(app)

# Health check endpoint
@app.get(f"{settings.API_V1_STR}/health")
async def health_check():
    return {"status": "ok"}

# Include API router
app.include_router(api_v1_router, prefix=settings.API_V1_STR)

# Startup event
@app.on_event("startup")
async def startup_event():
    """Initialize application resources on startup."""
    # Import the Redis pool manager
    from src.app.core.redis_pool import get_arq_redis
    
    # Initialize Redis connection for ARQ
    redis_settings = RedisSettings(
        host=settings.REDIS_QUEUE_HOST,
        port=settings.REDIS_QUEUE_PORT,
        password=settings.REDIS_PASSWORD if hasattr(settings, 'REDIS_PASSWORD') and settings.REDIS_PASSWORD else None,
        database=settings.REDIS_DB,
        max_connections=100,  # Increased max connections
        conn_timeout=5,
        conn_retries=10,
        retry_on_timeout=True
    )
    
    # Get ARQ Redis client from our pool manager
    app.state.arq_redis = await get_arq_redis(redis_settings)
    
    # Other startup code...

# Shutdown event
@app.on_event("shutdown")
async def shutdown_event():
    """Clean up application resources on shutdown."""
    # Import the Redis pool manager
    from src.app.core.redis_pool import close_redis_connections
    
    # Close ARQ Redis connection
    if hasattr(app.state, 'arq_redis') and app.state.arq_redis is not None:
        await app.state.arq_redis.close()
    
    # Close all Redis connections in our pool
    await close_redis_connections()
    
    # Other shutdown code...
