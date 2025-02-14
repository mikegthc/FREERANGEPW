from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from src.app.core.db.database import get_db
from src.app.api.dependencies import get_current_user
from src.app.crud.keyword import brief_keyword
from src.app.models.user import User
from src.app.models.seo import Brief, Keyword
from src.app.schemas.keyword import (
    BriefKeywordCreate,
    BriefKeywordResponse,
)

router = APIRouter()

@router.post("/", response_model=BriefKeywordResponse)
async def create_brief_keyword(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    brief_keyword_in: BriefKeywordCreate,
) -> Any:
    """Create new brief keyword association."""
    # Check if brief exists
    brief_stmt = select(Brief).where(Brief.id == brief_keyword_in.brief_id)
    brief_result = await db.execute(brief_stmt)
    brief = brief_result.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")

    # Check if keyword exists
    keyword_stmt = select(Keyword).where(Keyword.id == brief_keyword_in.keyword_id)
    keyword_result = await db.execute(keyword_stmt)
    keyword = keyword_result.scalar_one_or_none()
    if not keyword:
        raise HTTPException(status_code=404, detail="Keyword not found")

    # Check for duplicate keyword in the same brief
    existing = await brief_keyword.get_by_brief_and_keyword(
        db, brief_id=brief_keyword_in.brief_id, keyword_id=brief_keyword_in.keyword_id
    )
    if existing:
        raise HTTPException(
            status_code=400,
            detail="Keyword already associated with this brief",
        )

    # Create the association
    brief_keyword_obj = await brief_keyword.create(
        db=db,
        obj_in=brief_keyword_in
    )
    return brief_keyword_obj 