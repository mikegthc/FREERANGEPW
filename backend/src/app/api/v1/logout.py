from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Request, Response, HTTPException, status, Header, Cookie
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import settings
from ...core.db.database import get_db
from ...core.security import oauth2_scheme, verify_token, TokenType, blacklist_token
from ...core.utils.cache import get_redis_client

router = APIRouter(tags=["auth"])


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    token: Annotated[str, Depends(oauth2_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, str]:
    """Logout user by blacklisting tokens and clearing cookies."""
    try:
        # Verify the access token
        token_data = await verify_token(token, TokenType.ACCESS, db)
        if not token_data:
            return {"message": "Already logged out"}

        # Get Redis client for token blacklisting
        redis = await get_redis_client()
        
        # Blacklist the access token
        await redis.setex(
            f"blacklist:access:{token}",
            settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,  # Convert to seconds
            "true"
        )
        
        # Clear the refresh token cookie
        response.delete_cookie(
            key="refresh_token",
            path="/api/v1/login",
            secure=True,
            httponly=True,
        )

        return {"message": "Successfully logged out"}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )

@router.post("/", status_code=200)
async def logout(
    response: Response,
    authorization: Optional[str] = Header(None),
    refresh_token: Optional[str] = Cookie(None),
) -> dict:
    """Logout endpoint that blacklists tokens and clears cookies."""
    # Blacklist access token if provided
    if authorization and authorization.startswith("Bearer "):
        access_token = authorization.split(" ")[1]
        await blacklist_token(access_token, TokenType.ACCESS)
    
    # Blacklist refresh token if provided
    if refresh_token:
        await blacklist_token(refresh_token, TokenType.REFRESH)
    
    # Delete the refresh token cookie
    response.delete_cookie(
        key="refresh_token",
        path="/",  # Must match the path we set in login.py
    )
    
    return {"message": "Successfully logged out"}
