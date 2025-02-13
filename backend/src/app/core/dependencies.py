from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from .config import settings
from .db.database import get_db
from .exceptions.http_exceptions import ForbiddenException
from .logger import logging
from .security import TokenType, verify_token
from ..crud import crud_users
from ..models.user import User
from ..schemas.user import UserRead

logger = logging.getLogger(__name__)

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

        # Get user by ID and ensure it's not deleted
        stmt = select(User).where(
            User.id == int(token_data.user_id),
            User.is_deleted.is_(False)
        )
        result = await db.execute(stmt)
        user = result.scalar_one_or_none()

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