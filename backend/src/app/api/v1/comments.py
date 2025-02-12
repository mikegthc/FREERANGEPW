from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.dependencies import get_db, get_current_user
from src.app.crud.comment import comment
from src.app.models.user import User
from src.app.schemas.comment import (
    CommentCreate,
    CommentUpdate,
    CommentResponse,
    CommentListResponse,
    CommentTargetType,
)

router = APIRouter()


@router.post("/comments/", response_model=CommentResponse)
async def create_comment(
    *,
    db: AsyncSession = Depends(get_db),
    comment_in: CommentCreate,
    current_user: User = Depends(get_current_user),
) -> Any:
    """Create new comment."""
    comment_obj = await comment.create_with_owner(
        db=db, obj_in=comment_in, owner_id=current_user.id
    )
    return comment_obj


@router.get("/comments/", response_model=CommentListResponse)
async def list_comments(
    db: AsyncSession = Depends(get_db),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    target_type: CommentTargetType = Query(None),
    target_id: int = Query(None),
    current_user: User = Depends(get_current_user),
) -> Any:
    """Retrieve comments."""
    if target_type and target_id:
        comments = await comment.get_by_target(
            db=db,
            target_type=target_type,
            target_id=target_id,
            skip=skip,
            limit=limit,
        )
    else:
        comments = await comment.get_multi_by_owner(
            db=db, owner_id=current_user.id, skip=skip, limit=limit
        )

    total = await comment.count(db=db)
    return {
        "items": comments,
        "total": total,
        "page": skip // limit + 1,
        "size": limit,
        "pages": (total + limit - 1) // limit,
    }


@router.get("/comments/{comment_id}", response_model=CommentResponse)
async def get_comment(
    *,
    db: AsyncSession = Depends(get_db),
    comment_id: int,
    current_user: User = Depends(get_current_user),
) -> Any:
    """Get comment by ID."""
    comment_obj = await comment.get(db=db, id=comment_id)
    if not comment_obj:
        raise HTTPException(status_code=404, detail="Comment not found")
    return comment_obj


@router.put("/comments/{comment_id}", response_model=CommentResponse)
async def update_comment(
    *,
    db: AsyncSession = Depends(get_db),
    comment_id: int,
    comment_in: CommentUpdate,
    current_user: User = Depends(get_current_user),
) -> Any:
    """Update comment."""
    comment_obj = await comment.get(db=db, id=comment_id)
    if not comment_obj:
        raise HTTPException(status_code=404, detail="Comment not found")
    if comment_obj.created_by_id != current_user.id and not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    comment_obj = await comment.update(
        db=db,
        db_obj=comment_obj,
        obj_in=comment_in,
        updated_by_id=current_user.id,
    )
    return comment_obj


@router.delete("/comments/{comment_id}")
async def delete_comment(
    *,
    db: AsyncSession = Depends(get_db),
    comment_id: int,
    current_user: User = Depends(get_current_user),
) -> Any:
    """Delete comment."""
    comment_obj = await comment.get(db=db, id=comment_id)
    if not comment_obj:
        raise HTTPException(status_code=404, detail="Comment not found")
    if comment_obj.created_by_id != current_user.id and not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    await comment.delete(db=db, id=comment_id)
    return {"status": "success"} 