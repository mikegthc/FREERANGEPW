"""API dependencies."""
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError
from pydantic import ValidationError

from ..core.config import settings
from ..core.db.database import get_db
from ..core.exceptions.http_exceptions import ForbiddenException
from ..core.logger import logging
from ..core.security import TokenType, verify_token, oauth2_scheme, ALGORITHM, SECRET_KEY
from ..crud import crud_users
from ..models.user import User
from ..models.tenant import Tenant
from ..models.tenant_user import TenantUser
from arq.connections import Redis
from arq.connections import RedisSettings

logger = logging.getLogger(__name__)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_STR}/login/access-token")


async def get_current_user(
    db: AsyncSession = Depends(get_db),
    token: str = Depends(oauth2_scheme)
) -> User:
    """
    Get the current user from the token.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[ALGORITHM]
        )
        user_id: str = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    
    # Get user from database
    result = await db.execute(select(User).where(User.id == int(user_id)))
    user = result.scalar_one_or_none()
    
    if user is None:
        raise credentials_exception
    
    return user


async def get_optional_user(request: Request, db: AsyncSession = Depends(get_db)) -> User | None:
    """Get current user from token if available."""
    try:
        token = request.headers.get("Authorization", "").replace("Bearer ", "")
        if not token:
            return None

        token_data = await verify_token(token, TokenType.ACCESS, db)
        if not token_data:
            return None

        user = await crud_users.get(db=db, id=int(token_data.user_id))
        if not user or not user.is_active:
            return None

        return user
    except Exception:
        return None


async def get_current_superuser(current_user: Annotated[User, Depends(get_current_user)]) -> User:
    """Get current superuser."""
    if not current_user.is_superuser:
        raise ForbiddenException("You do not have enough privileges.")
    return current_user


async def get_default_tenant(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
) -> Tenant:
    """
    Get the default tenant for the current user.
    """
    # Get tenant_user relationship
    stmt = select(TenantUser).where(
        TenantUser.user_id == current_user.id,
        TenantUser.is_deleted == False
    ).limit(1)
    result = await db.execute(stmt)
    tenant_user = result.scalar_one_or_none()
    
    if not tenant_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User is not associated with any tenant"
        )
    
    # Get tenant
    stmt = select(Tenant).where(Tenant.id == tenant_user.tenant_id)
    result = await db.execute(stmt)
    tenant = result.scalar_one_or_none()
    
    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tenant not found"
        )
    
    return tenant


async def get_arq_redis_connection() -> Redis:
    """
    Get the ARQ Redis connection.
    This is a dependency that can be used in FastAPI endpoints.
    """
    from ..core.redis_pool import get_arq_redis
    
    # Create Redis settings
    redis_settings = RedisSettings(
        host=settings.REDIS_QUEUE_HOST,
        port=settings.REDIS_QUEUE_PORT,
        password=settings.REDIS_PASSWORD,
        database=settings.REDIS_DB
    )
    
    # Get the ARQ Redis connection
    redis = await get_arq_redis(redis_settings)
    
    try:
        yield redis
    finally:
        # We don't close the connection here because it's managed by the pool
        pass 