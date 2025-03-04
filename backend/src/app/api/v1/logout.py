from typing import Optional

from fastapi import APIRouter, Response, Header, Cookie

from ...core.security import TokenType, blacklist_token

router = APIRouter(tags=["auth"])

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
