from enum import Enum
from datetime import UTC, datetime, timedelta
from typing import Any, Optional
import logging

from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.ext.asyncio import AsyncSession

from .config import settings
from .schemas import TokenBlacklistCreate, TokenData
from ..crud import crud_token_blacklist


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
    expire = datetime.now(UTC) + expires_delta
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
        is_blacklisted = await crud_token_blacklist.is_blacklisted(db=db, token=token)
        if is_blacklisted:
            logging.warning("Token is blacklisted")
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
            
        return TokenData(user_id=user_id)
    except JWTError as e:
        logging.error(f"JWT verification failed: {str(e)}")
        return None
    except Exception as e:
        logging.error(f"Unexpected error during token verification: {str(e)}")
        return None


async def blacklist_token(token: str, db: AsyncSession) -> None:
    """Blacklist a token by adding it to the blacklist database."""
    try:
        # Decode token to get expiration
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        expires_at = datetime.fromtimestamp(payload["exp"], UTC)
        
        # Add token to blacklist
        await crud_token_blacklist.create(
            db=db,
            token=token,
            expires_at=expires_at
        )
    except JWTError:
        # If token is invalid, we don't need to blacklist it
        pass
