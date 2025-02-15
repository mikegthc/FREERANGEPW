from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.database import get_db
from src.app.api.dependencies import get_current_user
from src.app.crud.keyword import keyword
from src.app.models.user import User
from src.app.models.seo import Keyword
from src.app.schemas.keyword import (
    KeywordCreate,
    KeywordUpdate,
    KeywordResponse,
    KeywordListResponse,
)

router = APIRouter()


@router.post("/", response_model=KeywordResponse)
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


@router.get("/", response_model=KeywordListResponse)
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


@router.get("/{keyword_id}", response_model=KeywordResponse)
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