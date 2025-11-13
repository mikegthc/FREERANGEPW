from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.api.dependencies import get_current_user
from src.app.core.db.database import get_db
from src.app.crud.keyword import crud_keyword
from src.app.models.seo import Keyword
from src.app.models.user import User
from src.app.schemas.keyword import (
    KeywordCreate,
    KeywordListResponse,
    KeywordResponse,
    KeywordUpdate,
)

router = APIRouter()


@router.post("/", response_model=KeywordResponse)
async def create_keyword(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    keyword_in: KeywordCreate,
) -> Keyword:
    """Create new crud_keyword."""
    # Only superusers can create keywords
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    keyword_obj = await crud_keyword.create(db=db, obj_in=keyword_in)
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
    keywords = await crud_keyword.get_multi(
        db=db,
        skip=skip,
        limit=limit,
    )
    total = await crud_keyword.count(db=db)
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
    keyword_obj = await crud_keyword.get(db=db, id=keyword_id)
    if not keyword_obj:
        raise HTTPException(status_code=404, detail="Keyword not found")
    return keyword_obj


@router.get("/{keyword_id}/metrics", response_model=dict[str, Any])
async def get_keyword_metrics(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    keyword_id: int,
) -> Any:
    """Get keyword metrics."""
    keyword_obj, metrics = await crud_keyword.get_with_metrics(
        db=db, keyword_id=keyword_id
    )
    return metrics


@router.put("/{keyword_id}", response_model=KeywordResponse)
async def update_keyword(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    keyword_id: int,
    keyword_in: KeywordUpdate,
) -> Any:
    """Update crud_keyword."""
    # Only superusers can update keywords
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    keyword_obj = await crud_keyword.get(db=db, id=keyword_id)
    if not keyword_obj:
        raise HTTPException(status_code=404, detail="Keyword not found")

    keyword_obj = await crud_keyword.update(
        db=db, db_obj=keyword_obj, obj_in=keyword_in
    )
    return keyword_obj


@router.delete("/{keyword_id}")
async def delete_keyword(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    keyword_id: int,
) -> Any:
    """Delete crud_keyword."""
    # Only superusers can delete keywords
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    keyword_obj = await crud_keyword.get(db=db, id=keyword_id)
    if not keyword_obj:
        raise HTTPException(status_code=404, detail="Keyword not found")

    await crud_keyword.delete(db=db, id=keyword_id)
    return {"status": "success"}
