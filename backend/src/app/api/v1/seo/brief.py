from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ....api.dependencies import get_current_user
from ....core.db.database import get_db
from ....crud import brief, tracked_page
from ....models import User
from ....schemas.seo import BriefCreate, BriefInDB, BriefUpdate, BriefWithPage

router = APIRouter()


@router.post("/", response_model=BriefInDB)
async def create_brief(
    *,
    db: AsyncSession = Depends(get_db),
    brief_in: BriefCreate,
    current_user: dict = Depends(get_current_user)
) -> BriefInDB:
    """
    Create new SEO brief.
    """
    # Verify tracked page exists and user has access
    db_page = await tracked_page.get(db, id=brief_in.tracked_page_id)
    if not db_page:
        raise HTTPException(status_code=404, detail="Tracked page not found")
    
    # Only superusers or users explicitly associated with the tenant can create briefs
    if not current_user["is_superuser"]:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    return await brief.create(
        db,
        obj_in=brief_in,
        created_by_id=current_user["id"]
    )


@router.get("/page/{tracked_page_id}", response_model=List[BriefInDB])
async def read_page_briefs(
    tracked_page_id: int,
    db: AsyncSession = Depends(get_db),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    current_user: dict = Depends(get_current_user)
) -> List[BriefInDB]:
    """
    Retrieve briefs for a specific tracked page.
    """
    # Verify tracked page exists
    db_page = await tracked_page.get(db, id=tracked_page_id)
    if not db_page:
        raise HTTPException(status_code=404, detail="Tracked page not found")
    
    # Only superusers or users explicitly associated with the tenant can view briefs
    if not current_user["is_superuser"]:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    return await brief.get_by_tracked_page(db, tracked_page_id=tracked_page_id, skip=skip, limit=limit)


@router.get("/{brief_id}", response_model=BriefWithPage)
async def read_brief(
    brief_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
) -> BriefWithPage:
    """
    Get brief by ID.
    """
    db_brief = await brief.get(db, id=brief_id)
    if not db_brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    
    # Only superusers or users explicitly associated with the tenant can view briefs
    if not current_user["is_superuser"]:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    return db_brief


@router.put("/{brief_id}", response_model=BriefInDB)
async def update_brief(
    *,
    db: AsyncSession = Depends(get_db),
    brief_id: int,
    brief_in: BriefUpdate,
    current_user: dict = Depends(get_current_user)
) -> BriefInDB:
    """
    Update a brief.
    """
    db_brief = await brief.get(db, id=brief_id)
    if not db_brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    
    # Only superusers or users explicitly associated with the tenant can update briefs
    if not current_user["is_superuser"]:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    return await brief.update(
        db,
        db_obj=db_brief,
        obj_in=brief_in,
        updated_by_id=current_user["id"]
    )


@router.delete("/{brief_id}", response_model=BriefInDB)
async def delete_brief(
    *,
    db: AsyncSession = Depends(get_db),
    brief_id: int,
    current_user: dict = Depends(get_current_user)
) -> BriefInDB:
    """
    Delete a brief.
    """
    db_brief = await brief.get(db, id=brief_id)
    if not db_brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    
    # Only superusers or users explicitly associated with the tenant can delete briefs
    if not current_user["is_superuser"]:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    return await brief.delete(db, id=brief_id) 