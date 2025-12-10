from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.api.dependencies import get_current_user
from src.app.core.db.database import get_db
from src.app.crud.keyword import crud_brief_keyword
from src.app.models.seo import BriefKeyword
from src.app.models.user import User
from src.app.schemas.keyword import (
    BatchBriefKeywordUpdate,
    BriefKeywordListResponse,
    BriefKeywordResponse,
    BriefKeywordUpdate,
)

router = APIRouter()


@router.get("/", response_model=BriefKeywordListResponse)
async def list_brief_keywords(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    brief_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
) -> dict[str, Any]:
    """List all keywords for a brief."""
    keywords = await crud_brief_keyword.get_by_brief(
        db=db,
        document_id=brief_id,
        skip=skip,
        limit=limit,
    )
    total = len(keywords)  # For now, just use the length of results
    return {
        "total": total,
        "items": keywords,
        "page": skip // limit + 1,
        "size": limit,
        "pages": (total + limit - 1) // limit,
    }


@router.post("/statuses", response_model=dict[int, str])
async def get_brief_keyword_statuses(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    brief_keyword_ids: list[int],
) -> dict[int, str]:
    """Get statuses of brief keywords."""
    statuses = await crud_brief_keyword.get_statuses(
        db=db,
        brief_keyword_ids=brief_keyword_ids,
    )
    return statuses


@router.get("/{brief_keyword_id}", response_model=BriefKeywordResponse)
async def get_brief_keyword(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    brief_keyword_id: int,
) -> BriefKeyword:
    """Get brief keyword by ID."""
    brief_keyword_obj = await crud_brief_keyword.get(db=db, id=brief_keyword_id)
    if not brief_keyword_obj:
        raise HTTPException(status_code=404, detail="Brief keyword not found")
    return brief_keyword_obj


@router.put("/{brief_keyword_id}", response_model=BriefKeywordResponse)
async def update_brief_keyword(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    brief_keyword_id: int,
    brief_keyword_in: BriefKeywordUpdate,
) -> dict[str, Any]:
    """Update brief keyword."""
    brief_keyword_obj = await crud_brief_keyword.get(db=db, id=brief_keyword_id)
    if not brief_keyword_obj:
        raise HTTPException(status_code=404, detail="Brief keyword not found")

    brief_keyword_obj = await crud_brief_keyword.update(
        db=db, db_obj=brief_keyword_obj, obj_in=brief_keyword_in
    )
    brief_keyword_dict = brief_keyword_obj.__dict__
    brief_keyword_dict["values"] = brief_keyword_dict["competitor_usage"]["competitor_usage"] + [
        brief_keyword_dict["competitor_usage"]["domestic_usage"]
    ]
    return brief_keyword_dict


@router.put("/{brief_id}/batch")
async def batch_update_brief_keywords(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    brief_id: int,
    batch_keyword_in: BatchBriefKeywordUpdate,
) -> dict[str, str]:
    """Update brief keywords."""
    try:
        for keyword_id in batch_keyword_in.keyword_ids:
            brief_keyword_obj = await crud_brief_keyword.get(db=db, id=keyword_id)
            if not brief_keyword_obj:
                raise HTTPException(status_code=404, detail="Brief keyword not found")

            await crud_brief_keyword.update(
                db=db,
                db_obj=brief_keyword_obj,
                obj_in=batch_keyword_in.brief_keyword_data,
            )
        return {"status": "success"}
    except Exception as e:
        logger.error(f"Error updating brief keywords: {e}")
        raise HTTPException(status_code=500)


@router.delete("/{brief_keyword_id}")
async def delete_brief_keyword(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    brief_keyword_id: int,
) -> dict[str, str]:
    """Delete brief keyword."""
    brief_keyword_obj = await crud_brief_keyword.get(db=db, id=brief_keyword_id)
    if not brief_keyword_obj:
        raise HTTPException(status_code=404, detail="Brief keyword not found")

    await crud_brief_keyword.delete(db=db, id=brief_keyword_id)
    return {"status": "success"}
