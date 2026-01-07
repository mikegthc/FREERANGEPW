from collections.abc import Sequence
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.database import get_db
from src.app.core.security import get_current_user
from src.app.crud import crud_tracked_pages
from src.app.models.seo import PageSnapshot
from src.app.models.tracked_page import TrackedPage
from src.app.schemas.snapshot import PageSnapshotCreate
from src.app.schemas.tracked_page import (
    PageSnapshotCreate as TrackedPageSnapshotCreate,
)
from src.app.schemas.tracked_page import (
    PageSnapshotOut,
    TrackedPageCreate,
    TrackedPageOut,
    TrackedPageUpdate,
)
from src.app.schemas.user import UserRead as User

router = APIRouter(tags=["tracked-pages"])

# TODO: Maybe use adapter functions, or return response models directly.
# Giving the responsibility to pydantic models to convert from db models to response models is not the best idea.


@router.get("/", response_model=list[TrackedPageOut])
async def get_tracked_pages(
    tenant_id: int, skip: int = 0, limit: int = 100, db: AsyncSession = Depends(get_db)
) -> Sequence[TrackedPage]:
    """Get all tracked pages for a tenant."""
    pages = await crud_tracked_pages.get_by_tenant(db=db, tenant_id=tenant_id, skip=skip, limit=limit)
    return pages


@router.post("/", response_model=TrackedPageOut, status_code=status.HTTP_201_CREATED)
async def create_tracked_page(page: TrackedPageCreate, db: AsyncSession = Depends(get_db)) -> TrackedPage:
    """Create a new tracked page."""
    try:
        new_page = await crud_tracked_pages.create(db=db, obj_in=page)
        return new_page
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating tracked page: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


@router.get("/{page_id}", response_model=TrackedPageOut)
async def get_tracked_page(page_id: int, tenant_id: int, db: AsyncSession = Depends(get_db)) -> TrackedPage:
    """Get a specific tracked page."""
    page = await crud_tracked_pages.get_by_tenant_and_id(db=db, tenant_id=tenant_id, id=page_id)
    if not page:
        raise HTTPException(status_code=404, detail="Tracked page not found")
    return page


@router.put("/{page_id}", response_model=TrackedPageOut)
async def update_tracked_page(
    page_id: int, tenant_id: int, page: TrackedPageUpdate, db: AsyncSession = Depends(get_db)
) -> TrackedPage:
    """Update a tracked page."""
    db_page = await crud_tracked_pages.get_by_tenant_and_id(db=db, tenant_id=tenant_id, id=page_id)
    if not db_page:
        raise HTTPException(status_code=404, detail="Tracked page not found")

    try:
        updated_page = await crud_tracked_pages.update(db=db, db_obj=db_page, obj_in=page)
        return updated_page
    except Exception as e:
        logger.error(f"Error updating tracked page {page_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


@router.delete("/{page_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tracked_page(page_id: int, tenant_id: int, db: AsyncSession = Depends(get_db)) -> None:
    """Soft delete a tracked page."""
    db_page = await crud_tracked_pages.get_by_tenant_and_id(db=db, tenant_id=tenant_id, id=page_id)
    if not db_page:
        raise HTTPException(status_code=404, detail="Tracked page not found")

    await crud_tracked_pages.delete(db=db, id=page_id)
    return


@router.post("/tracked_pages/{page_id}/snapshots", response_model=PageSnapshotOut, status_code=status.HTTP_201_CREATED)
async def create_page_snapshot(
    page_id: int,
    snapshot: TrackedPageSnapshotCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PageSnapshot:
    """Create a new page snapshot."""
    # Verify tracked page exists
    page = await crud_tracked_pages.get(db=db, id=page_id)
    if not page:
        raise HTTPException(status_code=404, detail="Tracked page not found")

    # Create snapshot with tracked page ID
    snapshot_data = snapshot.model_dump()
    snapshot_data["tracked_page_id"] = page_id
    snapshot_data["url"] = page.main_url

    # Create snapshot using CRUD operations
    from src.app.crud.snapshot import crud_snapshots

    new_snapshot: PageSnapshot = await crud_snapshots.create_with_owner(
        db=db, obj_in=PageSnapshotCreate(**snapshot_data), owner_id=current_user.id
    )
    return new_snapshot


@router.put("/{page_id}/ai_insights", response_model=TrackedPageOut)
async def update_tracked_page_ai_insights(
    page_id: int, tenant_id: int, ai_insights: dict[str, Any], db: AsyncSession = Depends(get_db)
) -> TrackedPage:
    """Update AI insights for a tracked page."""
    db_page = await crud_tracked_pages.get_by_tenant_and_id(db=db, tenant_id=tenant_id, id=page_id)
    if not db_page:
        raise HTTPException(status_code=404, detail="Tracked page not found")

    try:
        # Update only the ai_insights field
        db_page.ai_insights = ai_insights
        await db.commit()
        await db.refresh(db_page)
        return db_page
    except Exception as e:
        logger.error(f"Error updating AI insights for page {page_id}: {e}")
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


@router.get("/{page_id}/ai_insights", response_model=dict[str, Any])
async def get_tracked_page_ai_insights(
    page_id: int, tenant_id: int, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Get AI insights for a tracked page."""
    db_page = await crud_tracked_pages.get_by_tenant_and_id(db=db, tenant_id=tenant_id, id=page_id)
    if not db_page:
        raise HTTPException(status_code=404, detail="Tracked page not found")

    # Return the AI insights or an empty dict if none exist
    return db_page.ai_insights or {}
