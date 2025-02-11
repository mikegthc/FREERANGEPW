from typing import List, Optional, Dict, Any, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import deps
from app.crud.keyword import keyword, brief_keyword
from app.models.user import User
from app.schemas.keyword import (
    KeywordCreate,
    KeywordUpdate,
    KeywordResponse,
    KeywordListResponse,
    BriefKeywordCreate,
    BriefKeywordUpdate,
    BriefKeywordResponse,
    BriefKeywordListResponse,
)

router = APIRouter()


@router.post("/keywords", response_model=KeywordResponse)
async def create_keyword(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    keyword_in: KeywordCreate,
) -> Any:
    """Create new keyword."""
    keyword_obj = await keyword.create_with_owner(
        db=db, obj_in=keyword_in, owner_id=current_user.id
    )
    return keyword_obj


@router.get("/keywords", response_model=KeywordListResponse)
async def list_keywords(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
) -> Any:
    """List keywords for current tenant."""
    keywords = await keyword.get_multi_by_tenant(
        db=db,
        tenant_id=current_user.tenant_id,
        skip=skip,
        limit=limit,
    )
    total = await keyword.count(
        db=db,
        filters=[keyword.model.tenant_id == current_user.tenant_id],
    )
    return {
        "total": total,
        "items": keywords,
        "page": skip // limit + 1,
        "size": limit,
        "pages": (total + limit - 1) // limit,
    }


@router.get("/keywords/{keyword_id}", response_model=KeywordResponse)
async def get_keyword(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    keyword_id: int,
) -> Any:
    """Get keyword by ID."""
    keyword_obj = await keyword.get(db=db, id=keyword_id)
    if not keyword_obj:
        raise HTTPException(status_code=404, detail="Keyword not found")
    if keyword_obj.tenant_id != current_user.tenant_id:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    return keyword_obj


@router.get("/keywords/{keyword_id}/metrics", response_model=Dict[str, Any])
async def get_keyword_metrics(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    keyword_id: int,
) -> Any:
    """Get keyword metrics."""
    keyword_obj, metrics = await keyword.get_with_metrics(db=db, keyword_id=keyword_id)
    if keyword_obj.tenant_id != current_user.tenant_id:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    return metrics


@router.put("/keywords/{keyword_id}", response_model=KeywordResponse)
async def update_keyword(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    keyword_id: int,
    keyword_in: KeywordUpdate,
) -> Any:
    """Update keyword."""
    keyword_obj = await keyword.get(db=db, id=keyword_id)
    if not keyword_obj:
        raise HTTPException(status_code=404, detail="Keyword not found")
    if keyword_obj.tenant_id != current_user.tenant_id:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    keyword_obj = await keyword.update(
        db=db,
        db_obj=keyword_obj,
        obj_in=keyword_in,
        updated_by_id=current_user.id,
    )
    return keyword_obj


@router.delete("/keywords/{keyword_id}")
async def delete_keyword(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    keyword_id: int,
) -> Any:
    """Delete keyword."""
    keyword_obj = await keyword.get(db=db, id=keyword_id)
    if not keyword_obj:
        raise HTTPException(status_code=404, detail="Keyword not found")
    if keyword_obj.tenant_id != current_user.tenant_id:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    await keyword.delete(db=db, id=keyword_id)
    return {"status": "success"}


# Brief Keyword endpoints
@router.post("/brief-keywords", response_model=BriefKeywordResponse)
async def create_brief_keyword(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    brief_keyword_in: BriefKeywordCreate,
) -> Any:
    """Create new brief keyword association."""
    brief_keyword_obj = await brief_keyword.create_with_owner(
        db=db, obj_in=brief_keyword_in, owner_id=current_user.id
    )
    return brief_keyword_obj


@router.get("/briefs/{brief_id}/keywords", response_model=BriefKeywordListResponse)
async def list_brief_keywords(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    brief_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
) -> Any:
    """List keywords for a brief."""
    brief_keywords = await brief_keyword.get_by_brief(
        db=db,
        brief_id=brief_id,
        skip=skip,
        limit=limit,
    )
    total = await brief_keyword.count(
        db=db,
        filters=[brief_keyword.model.brief_id == brief_id],
    )
    return {
        "total": total,
        "items": brief_keywords,
        "page": skip // limit + 1,
        "size": limit,
        "pages": (total + limit - 1) // limit,
    }


@router.get("/brief-keywords/{brief_keyword_id}", response_model=BriefKeywordResponse)
async def get_brief_keyword(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    brief_keyword_id: int,
) -> Any:
    """Get brief keyword by ID."""
    brief_keyword_obj = await brief_keyword.get(db=db, id=brief_keyword_id)
    if not brief_keyword_obj:
        raise HTTPException(status_code=404, detail="Brief keyword not found")
    return brief_keyword_obj


@router.put("/brief-keywords/{brief_keyword_id}", response_model=BriefKeywordResponse)
async def update_brief_keyword(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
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
        obj_in=brief_keyword_in,
        updated_by_id=current_user.id,
    )
    return brief_keyword_obj


@router.delete("/brief-keywords/{brief_keyword_id}")
async def delete_brief_keyword(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    brief_keyword_id: int,
) -> Any:
    """Delete brief keyword."""
    brief_keyword_obj = await brief_keyword.get(db=db, id=brief_keyword_id)
    if not brief_keyword_obj:
        raise HTTPException(status_code=404, detail="Brief keyword not found")
    await brief_keyword.delete(db=db, id=brief_keyword_id)
    return {"status": "success"} 