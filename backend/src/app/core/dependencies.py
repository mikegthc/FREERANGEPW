from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from .config import settings
from .db.database import get_db
from .exceptions.http_exceptions import ForbiddenException, RateLimitException
from .logger import logging
from .security import TokenType, verify_token
from .utils.rate_limit import rate_limiter
from ..crud import crud_rate_limits, crud_tiers, crud_users
from ..models.user import User
from ..schemas.rate_limit import sanitize_path
from ..schemas.user import UserRead

logger = logging.getLogger(__name__)

DEFAULT_LIMIT = settings.DEFAULT_RATE_LIMIT_LIMIT
DEFAULT_PERIOD = settings.DEFAULT_RATE_LIMIT_PERIOD

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/login/access-token")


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

        user = await crud_users.get(db=db, id=int(token_data.user_id))
        if not user:
            logger.error(f"User not found for token_data.user_id: {token_data.user_id}")
            raise credentials_exception

        if not hasattr(user, 'is_active'):
            logger.error(f"User {user.id} missing is_active attribute")
            raise credentials_exception

        if not user.is_active:
            logger.error(f"User {user.id} is inactive")
            raise HTTPException(status_code=400, detail="Inactive user")

        return user
    except ValueError as e:
        logger.error(f"Value error in get_current_user: {str(e)}")
        raise credentials_exception
    except Exception as e:
        logger.error(f"Unexpected error in get_current_user: {str(e)}")
        raise credentials_exception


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


async def rate_limiter_dependency(
    request: Request, db: Annotated[AsyncSession, Depends(get_db)], user: User | None = Depends(get_optional_user)
) -> None:
    """Rate limiter dependency."""
    if hasattr(request.app.state, "initialization_complete"):
        await request.app.state.initialization_complete.wait()

    path = sanitize_path(request.url.path)
    if user:
        user_id = user.id
        tier = await crud_tiers.get(db, id=user.tier_id)
        if tier:
            rate_limit = await crud_rate_limits.get(db=db, tier_id=tier["id"], path=path)
            if rate_limit:
                limit, period = rate_limit["limit"], rate_limit["period"]
            else:
                logger.warning(
                    f"User {user_id} with tier '{tier['name']}' has no specific rate limit for path '{path}'. \
                        Applying default rate limit."
                )
                limit, period = DEFAULT_LIMIT, DEFAULT_PERIOD
        else:
            logger.warning(f"User {user_id} has no assigned tier. Applying default rate limit.")
            limit, period = DEFAULT_LIMIT, DEFAULT_PERIOD
    else:
        user_id = request.client.host
        limit, period = DEFAULT_LIMIT, DEFAULT_PERIOD

    is_limited = await rate_limiter.is_rate_limited(db=db, user_id=user_id, path=path, limit=limit, period=period)
    if is_limited:
        raise RateLimitException("Rate limit exceeded.")


async def get_rate_limit_key(
    request: Request, db: Annotated[AsyncSession, Depends(get_db)], user: User | None = Depends(get_optional_user)
) -> str:
    """Get rate limit key based on user tier or IP."""
    if user:
        return f"user:{user.id}"
    return f"ip:{request.client.host}" 