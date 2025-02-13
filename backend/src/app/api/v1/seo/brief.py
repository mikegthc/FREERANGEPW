"""Brief API endpoints."""
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ....core.dependencies import get_current_superuser, get_current_user, get_db
from ....crud import crud_briefs, crud_tracked_pages
from ....models.user import User
from ....schemas.brief import BriefCreate, BriefRead, BriefUpdate

router = APIRouter(prefix="/briefs", tags=["briefs"])


@router.post("/", response_model=BriefRead)
async def create_brief(
    *,
    db: AsyncSession = Depends(get_db),
    brief_in: BriefCreate,
    current_user: User = Depends(get_current_user)
) -> BriefRead:
    """Create new brief."""
    # Only superusers or users explicitly associated with the tenant can create briefs
    if not current_user.is_superuser:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")

    # Create brief
    db_obj = await crud_briefs.create(
        db=db,
        obj_in=brief_in
    )
    return BriefRead.model_validate(db_obj)


@router.get("/", response_model=List[BriefRead])
async def read_briefs(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    skip: int = 0,
    limit: int = 100
) -> List[BriefRead]:
    """Get list of briefs."""
    # Only superusers or users explicitly associated with the tenant can list briefs
    if not current_user.is_superuser:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")

    briefs = await crud_briefs.get_multi(db=db, skip=skip, limit=limit)
    return [BriefRead.model_validate(brief) for brief in briefs]


@router.get("/{brief_id}", response_model=BriefRead)
async def read_brief(
    brief_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
) -> BriefRead:
    """Get brief by ID."""
    # Only superusers or users explicitly associated with the tenant can view briefs
    if not current_user.is_superuser:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")

    brief = await crud_briefs.get(db=db, id=brief_id)
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    return BriefRead.model_validate(brief)


@router.put("/{brief_id}", response_model=BriefRead)
async def update_brief(
    *,
    db: AsyncSession = Depends(get_db),
    brief_id: int,
    brief_in: BriefUpdate,
    current_user: User = Depends(get_current_user)
) -> BriefRead:
    """Update brief."""
    # Only superusers or users explicitly associated with the tenant can update briefs
    if not current_user.is_superuser:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")

    brief = await crud_briefs.get(db=db, id=brief_id)
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")

    updated_brief = await crud_briefs.update(
        db=db,
        db_obj=brief,
        obj_in=brief_in
    )
    return BriefRead.model_validate(updated_brief)


@router.delete("/{brief_id}", response_model=BriefRead)
async def delete_brief(
    *,
    db: AsyncSession = Depends(get_db),
    brief_id: int,
    current_user: User = Depends(get_current_user)
) -> BriefRead:
    """Delete brief."""
    # Only superusers or users explicitly associated with the tenant can delete briefs
    if not current_user.is_superuser:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")

    brief = await crud_briefs.get(db=db, id=brief_id)
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")

    # Check if brief has associated tracked page
    tracked_page = await crud_tracked_pages.get_by_brief(db=db, brief_id=brief_id)
    if tracked_page:
        raise HTTPException(
            status_code=400,
            detail="Cannot delete brief with associated tracked page"
        )

    deleted_brief = await crud_briefs.delete(db=db, id=brief_id)
    return BriefRead.model_validate(deleted_brief)