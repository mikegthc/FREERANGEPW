from datetime import datetime, UTC

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db.database import get_db
from ...crud import crud_token_blacklist

router = APIRouter(tags=["logout"])


@router.post("/logout")
async def logout(
    request: Request,
    db: AsyncSession = Depends(get_db)
) -> dict[str, str]:
    """Logout user by blacklisting their tokens."""
    # Extract token from Authorization header
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header.replace("Bearer ", "")
        await crud_token_blacklist.create(
            db=db,
            token=token,
            expires_at=datetime.now(UTC)
        )
    return {"message": "Successfully logged out"}
