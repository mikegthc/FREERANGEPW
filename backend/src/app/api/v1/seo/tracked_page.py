from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.database import get_db
from src.app.crud import crud_tracked_pages
from src.app.schemas.tracked_page import TrackedPageCreate, TrackedPageOut, TrackedPageUpdate, PageSnapshotCreate, PageSnapshotOut

router = APIRouter()

@router.get("/", response_model=List[TrackedPageOut])
async def get_tracked_pages(
    tenant_id: int,
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db)
):
    """Get all tracked pages for a tenant."""
    pages = await crud_tracked_pages.get_by_tenant(
        db=db,
        tenant_id=tenant_id,
        skip=skip,
        limit=limit
    )
    return pages

import logging

logger = logging.getLogger(__name__)

@router.post("/", response_model=TrackedPageOut, status_code=status.HTTP_201_CREATED)
async def create_tracked_page(page: TrackedPageCreate, db: AsyncSession = Depends(get_db)):
    """Create a new tracked page."""
    try:
        new_page = await crud_tracked_pages.create(db=db, obj_in=page)
        return new_page
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@router.get("/{page_id}", response_model=TrackedPageOut)
async def get_tracked_page(page_id: int, tenant_id: int, db: AsyncSession = Depends(get_db)):
    """Get a specific tracked page."""
    page = await crud_tracked_pages.get_by_tenant_and_id(
        db=db,
        tenant_id=tenant_id,
        id=page_id
    )
    if not page:
        raise HTTPException(status_code=404, detail="Tracked page not found")
    return page

@router.put("/{page_id}", response_model=TrackedPageOut)
async def update_tracked_page(
    page_id: int,
    tenant_id: int,
    page: TrackedPageUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a tracked page."""
    db_page = await crud_tracked_pages.get_by_tenant_and_id(
        db=db,
        tenant_id=tenant_id,
        id=page_id
    )
    if not db_page:
        raise HTTPException(status_code=404, detail="Tracked page not found")

    try:
        updated_page = await crud_tracked_pages.update(
            db=db,
            db_obj=db_page,
            obj_in=page
        )
        return updated_page
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@router.delete("/{page_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tracked_page(page_id: int, tenant_id: int, db: AsyncSession = Depends(get_db)):
    """Soft delete a tracked page."""
    db_page = await crud_tracked_pages.get_by_tenant_and_id(
        db=db,
        tenant_id=tenant_id,
        id=page_id
    )
    if not db_page:
        raise HTTPException(status_code=404, detail="Tracked page not found")
    
    await crud_tracked_pages.delete(db=db, id=page_id)
    return

@router.post("/tracked_pages/{page_id}/snapshots", response_model=PageSnapshotOut, status_code=status.HTTP_201_CREATED)
def create_page_snapshot(page_id: int, snapshot: PageSnapshotCreate, db: AsyncSession = Depends(get_db)):
    # This endpoint is not provided in the original file or the new code block
    # It's assumed to exist as it's called in the original file
    pass
