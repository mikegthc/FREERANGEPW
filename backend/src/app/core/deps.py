"""Core dependencies for API endpoints."""

from typing import Annotated

from arq.connections import ArqRedis, RedisSettings
from fastapi import Depends, HTTPException, status
from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.tenant import Tenant
from ..models.user import User
from .config import settings
from .db.database import get_db
from .redis_pool import get_arq_redis
from .security import TokenType, oauth2_scheme, verify_token

# Re-export dependencies from other modules
get_db = get_db


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)], db: Annotated[AsyncSession, Depends(get_db)]
) -> User:
    """Get current user from token."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        token_data = await verify_token(token, TokenType.ACCESS, db)
        if not token_data:
            logger.error("Token verification failed")
            raise credentials_exception

        # Get user by ID and ensure it's not deleted
        stmt = select(User).where(User.id == int(token_data.user_id), User.is_deleted.is_(False))
        result = await db.execute(stmt)
        user = result.scalar_one_or_none()

        if user is None:
            logger.error(f"User not found for ID: {token_data.user_id}")
            raise credentials_exception
        return user
    except Exception as e:
        logger.error(f"Error in get_current_user: {str(e)}")
        raise credentials_exception


async def get_arq_pool() -> ArqRedis:
    """Get ARQ Redis pool for background tasks."""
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
    )
    return await get_arq_redis(redis_settings)
