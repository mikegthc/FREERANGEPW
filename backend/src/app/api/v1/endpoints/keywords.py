from typing import List, Optional, Dict, Any, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.database import get_db
from src.app.api.dependencies import get_current_user
from src.app.crud.keyword import keyword, brief_keyword
from src.app.models.user import User
from src.app.models.seo import Brief, Keyword, BriefKeyword
from src.app.schemas.keyword import (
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
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    keyword_in: KeywordCreate,
) -> Any:
    """Create new keyword."""
    # Only superusers can create keywords
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    keyword_obj = await keyword.create_with_owner(
        db=db, obj_in=keyword_in, owner_id=current_user.id
    )
    return keyword_obj


@router.get("/keywords", response_model=KeywordListResponse)
async def list_keywords(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
) -> Any:
    """List all keywords."""
    keywords = await keyword.get_multi(
        db=db,
        skip=skip,
        limit=limit,
    )
    total = await keyword.count(db=db)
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
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    keyword_id: int,
) -> Any:
    """Get keyword by ID."""
    keyword_obj = await keyword.get(db=db, id=keyword_id)
    if not keyword_obj:
        raise HTTPException(status_code=404, detail="Keyword not found")
    return keyword_obj


@router.get("/keywords/{keyword_id}/metrics", response_model=Dict[str, Any])
async def get_keyword_metrics(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    keyword_id: int,
) -> Any:
    """Get keyword metrics."""
    keyword_obj, metrics = await keyword.get_with_metrics(db=db, keyword_id=keyword_id)
    return metrics


@router.put("/keywords/{keyword_id}", response_model=KeywordResponse)
async def update_keyword(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    keyword_id: int,
    keyword_in: KeywordUpdate,
) -> Any:
    """Update keyword."""
    # Only superusers can update keywords
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    keyword_obj = await keyword.get(db=db, id=keyword_id)
    if not keyword_obj:
        raise HTTPException(status_code=404, detail="Keyword not found")
    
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
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    keyword_id: int,
) -> Any:
    """Delete keyword."""
    # Only superusers can delete keywords
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    keyword_obj = await keyword.get(db=db, id=keyword_id)
    if not keyword_obj:
        raise HTTPException(status_code=404, detail="Keyword not found")
    
    await keyword.delete(db=db, id=keyword_id)
    return {"status": "success"}


# Brief Keyword endpoints
@router.post("/brief-keywords", response_model=BriefKeywordResponse)
async def create_brief_keyword(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    brief_keyword_in: BriefKeywordCreate,
) -> Any:
    """Create new brief keyword association."""
    # Only superusers or users explicitly associated with the tenant can create brief keywords
    if not current_user.is_superuser:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    # Check if brief exists
    brief = await db.get(Brief, brief_keyword_in.brief_id)
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")

    # Check if keyword exists
    keyword = await db.get(Keyword, brief_keyword_in.keyword_id)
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

    obj_in_data = brief_keyword_in.model_dump()
    db_obj = BriefKeyword(**obj_in_data)
    
    # Since we removed user tracking, set these to None explicitly for the response model
    db_obj.created_by_id = None
    db_obj.updated_by_id = None
    
    # Add and commit to get the ID
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    
    # Manually set the keyword relationship since we already have it
    db_obj.keyword = keyword
    
    return db_obj


@router.get("/briefs/{brief_id}/keywords", response_model=BriefKeywordListResponse)
async def list_brief_keywords(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    brief_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
) -> Any:
    """List keywords for a brief."""
    # Only superusers or users explicitly associated with the tenant can list brief keywords
    if not current_user.is_superuser:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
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
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    brief_keyword_id: int,
) -> Any:
    """Get brief keyword by ID."""
    brief_keyword_obj = await brief_keyword.get(db=db, id=brief_keyword_id)
    if not brief_keyword_obj:
        raise HTTPException(status_code=404, detail="Brief keyword not found")
    
    # Only superusers or users explicitly associated with the tenant can view brief keywords
    if not current_user.is_superuser:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    return brief_keyword_obj


@router.put("/brief-keywords/{brief_keyword_id}", response_model=BriefKeywordResponse)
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
    
    # Only superusers or users explicitly associated with the tenant can update brief keywords
    if not current_user.is_superuser:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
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
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    brief_keyword_id: int,
) -> Any:
    """Delete brief keyword."""
    brief_keyword_obj = await brief_keyword.get(db=db, id=brief_keyword_id)
    if not brief_keyword_obj:
        raise HTTPException(status_code=404, detail="Brief keyword not found")
    
    # Only superusers or users explicitly associated with the tenant can delete brief keywords
    if not current_user.is_superuser:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    await brief_keyword.delete(db=db, id=brief_keyword_id)
    return {"status": "success"}