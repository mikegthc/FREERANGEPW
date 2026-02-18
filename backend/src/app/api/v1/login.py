from datetime import timedelta

from fastapi import APIRouter, Body, Cookie, Depends, HTTPException, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from fastapi_limiter.depends import RateLimiter
from loguru import logger
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import settings
from ...core.db.database import get_db
from ...core.security import TokenType, create_access_token, create_refresh_token, verify_token
from ...crud import crud_users
from ...schemas.token import Token
from ...schemas.user import UserBase


class LoginRequest(BaseModel):
    """Login request body."""

    email: str
    password: str


router = APIRouter()


@router.post(
    "",
    response_model=Token,
    dependencies=[Depends(RateLimiter(times=15, seconds=60))],
)
async def login(
    response: Response,
    db: AsyncSession = Depends(get_db),
    login_data: LoginRequest = Body(...),
) -> Token:
    """Login endpoint that accepts JSON data."""
    # Check if environment is production and disable direct login
    if settings.ENVIRONMENT.lower() == "production":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Direct login is disabled in production. Please use OAuth login.",
        )

    try:
        user = await crud_users.authenticate(db, email=login_data.email, password=login_data.password)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect email or password",
            )

        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Account is inactive",
            )

        access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        refresh_token_expires = timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

        # Create tokens
        access_token = create_access_token(user.id, expires_delta=access_token_expires)
        refresh_token = create_refresh_token(user.id, expires_delta=refresh_token_expires)

        # Set refresh token in HTTP-only cookie
        response.set_cookie(
            key="refresh_token",
            value=refresh_token,
            httponly=True,
            secure=True,  # Only send over HTTPS
            samesite="lax",  # Protects against CSRF
            max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,  # in seconds
            path="/",  # Allow cookie to be sent to all endpoints
        )

        # Create user info for response
        user_response = UserBase(
            email=user.email,
            username=user.username,
            name=user.name,
            is_active=user.is_active,
            is_superuser=user.is_superuser,
        )

        return Token(
            access_token=access_token,
            token_type="bearer",
            refresh_token=refresh_token,
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,  # Convert to seconds
            user=user_response,
        )
    except HTTPException as e:
        logger.info(f"Error logging in user: {e.detail}")
        raise e
    except Exception as e:
        logger.error(f"Unexpected error logging in user: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@router.post(
    "/access-token",
    response_model=Token,
    dependencies=[Depends(RateLimiter(times=15, seconds=60))],
)
async def login_access_token(
    response: Response,
    db: AsyncSession = Depends(get_db),
    form_data: OAuth2PasswordRequestForm = Depends(),
) -> Token:
    """OAuth2 compatible token login, get an access token for future requests."""
    # Check if environment is production and disable direct login
    if settings.ENVIRONMENT.lower() == "production":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Direct login is disabled in production. Please use SSO login.",
        )

    try:
        user = await crud_users.authenticate(db, email=form_data.username, password=form_data.password)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect email or password",
            )

        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Account is inactive",
            )

        access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        refresh_token_expires = timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

        # Create tokens
        access_token = create_access_token(user.id, expires_delta=access_token_expires)
        refresh_token = create_refresh_token(user.id, expires_delta=refresh_token_expires)

        # Set refresh token in HTTP-only cookie
        response.set_cookie(
            key="refresh_token",
            value=refresh_token,
            httponly=True,
            secure=True,
            samesite="lax",
            max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
            path="/",
        )

        # Create user info for response
        user_response = UserBase(
            email=user.email,
            username=user.username,
            name=user.name,
            is_active=user.is_active,
            is_superuser=user.is_superuser,
        )

        return Token(
            access_token=access_token,
            token_type="bearer",
            refresh_token=refresh_token,
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            user=user_response,
        )
    except Exception as e:
        logger.error(f"Error logging with access token: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@router.post("/refresh-token", response_model=Token)
async def refresh_token(
    response: Response,
    db: AsyncSession = Depends(get_db),
    refresh_token: str | None = Cookie(None, alias="refresh_token"),
) -> Token:
    """Use refresh token to get a new access token."""
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No refresh token provided",
        )

    try:
        # Verify the refresh token
        token_data = await verify_token(refresh_token, TokenType.REFRESH, db)
        if not token_data:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired refresh token",
            )

        # Get user from database
        user = await crud_users.get(db=db, id=int(token_data.user_id))
        if not user or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or inactive",
            )

        # Create new tokens
        access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        refresh_token_expires = timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

        access_token = create_access_token(user.id, expires_delta=access_token_expires)
        new_refresh_token = create_refresh_token(user.id, expires_delta=refresh_token_expires)

        # Set new refresh token cookie
        response.set_cookie(
            key="refresh_token",
            value=new_refresh_token,
            httponly=True,
            secure=True,
            samesite="lax",
            max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
            path="/",
        )

        # Create user info for response
        user_response = UserBase(
            email=user.email,
            username=user.username,
            name=user.name,
            is_active=user.is_active,
            is_superuser=user.is_superuser,
        )

        return Token(
            access_token=access_token,
            refresh_token=new_refresh_token,
            token_type="bearer",
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            user=user_response,
        )
    except Exception as e:
        logger.error(f"Error refreshing login token: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
