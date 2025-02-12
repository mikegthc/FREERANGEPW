from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ....api.dependencies import get_current_user
from ....core.db.database import get_db
from ....crud import tracked_page, project
from ....models import User
from ....schemas.seo import TrackedPageCreate, TrackedPageInDB, TrackedPageUpdate, TrackedPageWithBriefs

router = APIRouter()


@router.post("/", response_model=TrackedPageInDB)
async def create_tracked_page(
    *,
    db: AsyncSession = Depends(get_db),
    page_in: TrackedPageCreate,
    current_user: dict = Depends(get_current_user)
) -> TrackedPageInDB:
    """
    Create new tracked page.
    """
    # Verify project exists and user has access
    db_project = await project.get(db, id=page_in.project_id)
    if not db_project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # Only superusers or users explicitly associated with the tenant can create pages
    if not current_user["is_superuser"]:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    # Check if URL is already being tracked in this project
    existing_page = await tracked_page.get_by_url(db, url=str(page_in.main_url))
    if existing_page and existing_page.project_id == page_in.project_id:
        raise HTTPException(
            status_code=400,
            detail="This URL is already being tracked in this project"
        )
    
    return await tracked_page.create(
        db,
        obj_in=page_in,
        user_id=current_user["id"]
    )


@router.get("/project/{project_id}", response_model=List[TrackedPageInDB])
async def read_project_pages(
    project_id: int,
    db: AsyncSession = Depends(get_db),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    current_user: dict = Depends(get_current_user)
) -> List[TrackedPageInDB]:
    """
    Retrieve tracked pages for a specific project.
    """
    # Verify project exists
    db_project = await project.get(db, id=project_id)
    if not db_project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # Only superusers or users explicitly associated with the tenant can view pages
    if not current_user["is_superuser"]:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    return await tracked_page.get_by_project(db, project_id=project_id, skip=skip, limit=limit)


@router.get("/{page_id}", response_model=TrackedPageWithBriefs)
async def read_tracked_page(
    page_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
) -> TrackedPageWithBriefs:
    """
    Get tracked page by ID.
    """
    db_page = await tracked_page.get(db, id=page_id)
    if not db_page:
        raise HTTPException(status_code=404, detail="Tracked page not found")
    
    # Only superusers or users explicitly associated with the tenant can view pages
    if not current_user["is_superuser"]:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    return db_page


@router.put("/{page_id}", response_model=TrackedPageInDB)
async def update_tracked_page(
    *,
    db: AsyncSession = Depends(get_db),
    page_id: int,
    page_in: TrackedPageUpdate,
    current_user: dict = Depends(get_current_user)
) -> TrackedPageInDB:
    """
    Update a tracked page.
    """
    db_page = await tracked_page.get(db, id=page_id)
    if not db_page:
        raise HTTPException(status_code=404, detail="Tracked page not found")
    
    # Only superusers or users explicitly associated with the tenant can update pages
    if not current_user["is_superuser"]:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    # If URL is being updated, check it's not already tracked
    if page_in.main_url and page_in.main_url != db_page.main_url:
        existing_page = await tracked_page.get_by_url(db, url=str(page_in.main_url))
        if existing_page and existing_page.project_id == db_page.project_id:
            raise HTTPException(
                status_code=400,
                detail="This URL is already being tracked in this project"
            )
    
    return await tracked_page.update(
        db,
        db_obj=db_page,
        obj_in=page_in,
        user_id=current_user["id"]
    )


@router.delete("/{page_id}", response_model=TrackedPageInDB)
async def delete_tracked_page(
    *,
    db: AsyncSession = Depends(get_db),
    page_id: int,
    current_user: dict = Depends(get_current_user)
) -> TrackedPageInDB:
    """
    Delete a tracked page.
    """
    db_page = await tracked_page.get(db, id=page_id)
    if not db_page:
        raise HTTPException(status_code=404, detail="Tracked page not found")
    
    # Only superusers or users explicitly associated with the tenant can delete pages
    if not current_user["is_superuser"]:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    return await tracked_page.delete(db, id=page_id, user_id=current_user["id"]) 