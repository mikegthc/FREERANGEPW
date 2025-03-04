from enum import Enum
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
import logging

from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Depends, HTTPException, status
from sqlalchemy import select

from .config import settings
from .schemas import TokenData
from .utils.cache import get_redis_client
from .db.database import get_db
from ..models.user import User


SECRET_KEY = settings.SECRET_KEY
ALGORITHM = settings.ALGORITHM
ACCESS_TOKEN_EXPIRE_MINUTES = settings.ACCESS_TOKEN_EXPIRE_MINUTES
REFRESH_TOKEN_EXPIRE_DAYS = settings.REFRESH_TOKEN_EXPIRE_DAYS

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/login/access-token")


class TokenType(str, Enum):
    ACCESS = "access"
    REFRESH = "refresh"


def create_token(subject: Any, expires_delta: timedelta, token_type: TokenType) -> str:
    """Create a JWT token."""
    expire = datetime.now(timezone.utc) + expires_delta
    to_encode = {
        "exp": expire,
        "sub": str(subject),
        "type": token_type.value
    }
    encoded_jwt = jwt.encode(
        to_encode,
        SECRET_KEY,
        algorithm=ALGORITHM
    )
    return encoded_jwt


def create_access_token(subject: Any, expires_delta: timedelta | None = None) -> str:
    """Create an access token."""
    if expires_delta is None:
        expires_delta = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    return create_token(subject, expires_delta, TokenType.ACCESS)


def create_refresh_token(subject: Any, expires_delta: timedelta | None = None) -> str:
    """Create a refresh token."""
    if expires_delta is None:
        expires_delta = timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    return create_token(subject, expires_delta, TokenType.REFRESH)


async def verify_token(token: str, token_type: TokenType, db: AsyncSession) -> Optional[TokenData]:
    """Verify a JWT token."""
    try:
        # Check if token is blacklisted
        redis = await get_redis_client()
        is_blacklisted = await redis.get(f"blacklist:{token_type.value}:{token}")
        if is_blacklisted:
            logging.warning(f"Token is blacklisted: {token}")
            return None
            
        # Decode and verify token
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        
        # Verify token type
        if payload.get("type") != token_type.value:
            logging.warning(f"Invalid token type: {payload.get('type')} != {token_type.value}")
            return None
            
        # Extract user ID from subject
        user_id: str = payload.get("sub")
        if user_id is None:
            logging.warning("Token missing user_id in subject")
            return None
            
        # Validate user_id format
        try:
            int(user_id)  # Ensure user_id is a valid integer
        except ValueError:
            logging.warning(f"Invalid user_id format: {user_id}")
            return None
            
        # Create and return TokenData object
        return TokenData(user_id=user_id)
    except JWTError as e:
        logging.error(f"JWT verification failed: {str(e)}")
        return None
    except Exception as e:
        logging.error(f"Unexpected error during token verification: {str(e)}")
        return None


async def blacklist_token(token: str, token_type: TokenType) -> None:
    """Add a token to the blacklist."""
    try:
        # Decode token to get expiration time
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        exp = payload.get("exp")
        if not exp:
            logging.warning("Token has no expiration time")
            return
            
        # Calculate TTL for Redis (how long until token expires)
        now = datetime.now(timezone.utc)
        exp_dt = datetime.fromtimestamp(exp, timezone.utc)
        ttl = int((exp_dt - now).total_seconds())
        
        if ttl > 0:
            # Add token to blacklist with TTL
            redis = await get_redis_client()
            await redis.setex(
                f"blacklist:{token_type.value}:{token}",
                ttl,
                "1"
            )
    except JWTError as e:
        logging.error(f"Failed to blacklist token: {str(e)}")
    except Exception as e:
        logging.error(f"Unexpected error while blacklisting token: {str(e)}")


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db)
) -> User:
    """Get the current authenticated user.
    
    Args:
        token: JWT token from request
        db: Database session
        
    Returns:
        User: Current authenticated user
        
    Raises:
        HTTPException: If token is invalid or user not found
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    # Verify token
    token_data = await verify_token(token, TokenType.ACCESS, db)
    if not token_data:
        raise credentials_exception
        
    # Get user from database
    stmt = select(User).where(
        User.id == int(token_data.user_id),
        User.is_active == True,
        User.is_deleted == False
    )
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()
    
    if not user:
        raise credentials_exception
        
    return user
