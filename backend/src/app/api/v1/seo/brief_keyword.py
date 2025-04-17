from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.database import get_db
from src.app.api.dependencies import get_current_user
from src.app.crud.keyword import brief_keyword
from src.app.models.user import User
from src.app.models.seo import BriefKeyword
from src.app.schemas.keyword import (
    BriefKeywordCreate,
    BriefKeywordUpdate,
    BatchBriefKeywordUpdate,
    BriefKeywordResponse,
    BriefKeywordListResponse,
)

router = APIRouter()


@router.post("/", response_model=BriefKeywordResponse)
async def create_brief_keyword(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    brief_keyword_in: BriefKeywordCreate,
) -> Any:
    """Create new brief keyword."""
    brief_keyword_obj = await brief_keyword.create(
        db=db,
        obj_in=brief_keyword_in
    )
    return brief_keyword_obj


@router.get("/", response_model=BriefKeywordListResponse)
async def list_brief_keywords(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    brief_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
) -> Any:
    """List all keywords for a brief."""
    keywords = await brief_keyword.get_by_brief(
        db=db,
        brief_id=brief_id,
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


@router.get("/{brief_keyword_id}", response_model=BriefKeywordResponse)
async def get_brief_keyword(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    brief_keyword_id: int,
) -> Any:
    """Get brief keyword by ID."""
    brief_keyword_obj = await brief_keyword.get(db=db, id=brief_keyword_id)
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
) -> Any:
    """Update brief keyword."""
    brief_keyword_obj = await brief_keyword.get(db=db, id=brief_keyword_id)
    if not brief_keyword_obj:
        raise HTTPException(status_code=404, detail="Brief keyword not found")
    
    brief_keyword_obj = await brief_keyword.update(
        db=db,
        db_obj=brief_keyword_obj,
        obj_in=brief_keyword_in
    )
    # print(brief_keyword_obj)
    brief_keyword_dict = brief_keyword_obj.__dict__
    brief_keyword_dict["values"] = brief_keyword_dict["competitor_usage"]["competitor_usage"] + [brief_keyword_dict["competitor_usage"]["domestic_usage"]]
    return brief_keyword_dict

@router.put("/{brief_id}/batch")
async def batch_update_brief_keywords(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    brief_id: int,
    batch_keyword_in: BatchBriefKeywordUpdate,
) -> Any:
    """Update brief keywords."""
    try:
        for keyword_id in batch_keyword_in.keyword_ids:
            brief_keyword_obj = await brief_keyword.get(db=db, id=keyword_id)
            if not brief_keyword_obj:
                raise HTTPException(status_code=404, detail="Brief keyword not found")
        
            await brief_keyword.update(
                db=db,
                db_obj=brief_keyword_obj,
                obj_in=batch_keyword_in.brief_keyword_data
            )
        return {"status": "success"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/{brief_keyword_id}")
async def delete_brief_keyword(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    brief_keyword_id: int,
) -> Any:
    """Delete brief keyword."""
    brief_keyword_obj = await brief_keyword.get(db=db, id=brief_keyword_id)
    if not brief_keyword_obj:
        raise HTTPException(status_code=404, detail="Brief keyword not found")
    
    await brief_keyword.delete(db=db, id=brief_keyword_id)
    return {"status": "success"} 