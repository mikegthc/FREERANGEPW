from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.dependencies import get_db
from src.app.core.security import oauth2_scheme

router = APIRouter(tags=["auth"])


@router.post("/logout")
async def logout(
    request: Request,
    token: Annotated[str, Depends(oauth2_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, str]:
    """Logout user."""
    return {"message": "Successfully logged out"}
