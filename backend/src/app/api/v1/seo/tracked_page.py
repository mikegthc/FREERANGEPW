"""Tracked page API endpoints."""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ....core.dependencies import get_current_user, get_db
from ....crud import crud_tracked_pages, crud_briefs
from ....models.user import User
from ....models.seo import TrackedPage
from ....schemas.tracked_page import TrackedPageCreate, TrackedPageRead, TrackedPageUpdate

router = APIRouter(prefix="/tracked-pages", tags=["tracked-pages"])


@router.post("/", response_model=TrackedPageRead)
async def create_tracked_page(
    *,
    db: AsyncSession = Depends(get_db),
    page_in: TrackedPageCreate,
    current_user: User = Depends(get_current_user)
) -> TrackedPageRead:
    """
    Create new tracked page.
    """
    # Only superusers or users explicitly associated with the tenant can create pages
    if not current_user.is_superuser:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    # Check if URL is already being tracked
    existing_page = await crud_tracked_pages.get_by_url(db, url=page_in.main_url)
    if existing_page:
        raise HTTPException(
            status_code=400,
            detail=f"URL {page_in.main_url} is already being tracked"
        )

    # If brief_id is provided, check if it exists and if it already has a tracked page
    if page_in.brief_id:
        brief_db = await crud_briefs.get(db, id=page_in.brief_id)
        if not brief_db:
            raise HTTPException(
                status_code=404,
                detail=f"Brief with id {page_in.brief_id} not found"
            )
        existing_tracked_page = await crud_tracked_pages.get_by_brief(db, brief_id=page_in.brief_id)
        if existing_tracked_page:
            raise HTTPException(
                status_code=400,
                detail=f"Brief {page_in.brief_id} already has a tracked page"
            )

    # Create tracked page
    db_obj = await crud_tracked_pages.create(
        db=db,
        obj_in=page_in
    )
    return TrackedPageRead.model_validate(db_obj)


@router.get("/", response_model=List[TrackedPageRead])
async def read_pages(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000)
) -> List[TrackedPageRead]:
    """
    Get list of tracked pages.
    """
    # Only superusers or users explicitly associated with the tenant can list pages
    if not current_user.is_superuser:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")

    pages = await crud_tracked_pages.get_multi(
        db,
        skip=skip,
        limit=limit
    )
    return [TrackedPageRead.model_validate(page) for page in pages]


@router.get("/{page_id}", response_model=TrackedPageRead)
async def read_tracked_page(
    page_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
) -> TrackedPageRead:
    """
    Get tracked page by ID.
    """
    # Only superusers or users explicitly associated with the tenant can view pages
    if not current_user.is_superuser:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")

    db_page = await crud_tracked_pages.get(db, id=page_id)
    if not db_page:
        raise HTTPException(status_code=404, detail="Tracked page not found")
    return TrackedPageRead.model_validate(db_page)


@router.put("/{page_id}", response_model=TrackedPageRead)
async def update_tracked_page(
    *,
    db: AsyncSession = Depends(get_db),
    page_id: int,
    page_in: TrackedPageUpdate,
    current_user: User = Depends(get_current_user)
) -> TrackedPageRead:
    """
    Update a tracked page.
    """
    # Check if page exists
    db_page = await crud_tracked_pages.get(db, id=page_id)
    if not db_page:
        raise HTTPException(status_code=404, detail="Tracked page not found")
    
    # Only superusers or users explicitly associated with the tenant can update pages
    if not current_user.is_superuser:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    # Validate brief_id if being updated
    if page_in.brief_id is not None:
        brief_db = await crud_briefs.get(db, id=page_in.brief_id)
        if not brief_db:
            raise HTTPException(
                status_code=404,
                detail=f"Brief with id {page_in.brief_id} not found"
            )
        # Check if another page is already associated with this brief
        existing_tracked_page = await crud_tracked_pages.get_by_brief(db, brief_id=page_in.brief_id)
        if existing_tracked_page and existing_tracked_page.id != page_id:
            raise HTTPException(
                status_code=400,
                detail=f"Brief {page_in.brief_id} already has a tracked page"
            )
    
    # Update the page
    updated_page = await crud_tracked_pages.update(
        db=db,
        db_obj=db_page,
        obj_in=page_in
    )
    
    return TrackedPageRead.model_validate(updated_page)


@router.delete("/{page_id}", response_model=TrackedPageRead)
async def delete_tracked_page(
    *,
    db: AsyncSession = Depends(get_db),
    page_id: int,
    current_user: User = Depends(get_current_user)
) -> TrackedPageRead:
    """
    Delete a tracked page.
    """
    db_page = await crud_tracked_pages.get(db, id=page_id)
    if not db_page:
        raise HTTPException(status_code=404, detail="Tracked page not found")
    
    # Only superusers or users explicitly associated with the tenant can delete pages
    if not current_user.is_superuser:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    deleted_page = await crud_tracked_pages.delete(db=db, id=page_id)
    if not deleted_page:
        raise HTTPException(status_code=404, detail="Tracked page not found")
    
    return TrackedPageRead.model_validate(deleted_page)