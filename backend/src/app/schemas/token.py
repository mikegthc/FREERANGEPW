from pydantic import BaseModel

from .user import UserBase


class Token(BaseModel):
    """Token schema with additional fields for frontend compatibility."""

    access_token: str
    refresh_token: str | None = None  # Optional since we'll use HTTP-only cookie
    token_type: str
    expires_in: int  # Seconds until token expires
    user: UserBase  # Include basic user info in response


class TokenPayload(BaseModel):
    """Schema for JWT token payload."""

    sub: int  # User ID
    exp: int | None = None  # Expiration time
    type: str | None = None  # Token type (access/refresh)
